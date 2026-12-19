"""Simple FastAPI server exposing the BankResearchGateway as an HTTP API."""
import logging
from functools import lru_cache
from pathlib import Path
from typing import Literal
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from app.config import DEFAULT_EMBEDDING_MODEL, DEFAULT_EMBEDDING_REVISION, config
from app.research import ResearchResult, answer_policy, public_research
from app.telemetry import record, request_audit, stage

logging.basicConfig(level="INFO")
app = FastAPI(title="Bank Research Gateway")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["POST", "GET"],
    allow_headers=["*"],
)

class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    mode: Literal["internal", "public"] = "internal"


@lru_cache(maxsize=1)
def open_retriever(index_path):
    if not (index_path / "chroma.sqlite3").is_file():
        raise RuntimeError("Policy index missing. Run python -m scripts.ingest.")
    from app.rag import ChromaRetriever, get_embedding_model
    try:
        retriever = ChromaRetriever(create=False, index_path=index_path)
        count = retriever.collection.count()
    except Exception as exc:
        raise RuntimeError("Cannot open the policy index. Check CHROMA_PERSIST_DIRECTORY or ingest into a fresh directory.") from exc
    if not count:
        raise RuntimeError("Policy index is empty. Ingest the fixtures into a fresh directory.")
    get_embedding_model()
    return retriever


def local_retriever():
    from app.rag import active_index

    with stage("index_open"):
        path = active_index(config.chroma_persist_directory)
        model_path = Path(config.embedding_model)
        revision = DEFAULT_EMBEDDING_REVISION if model_path.resolve() == DEFAULT_EMBEDDING_MODEL else None
        record(index_generation=path.name, embedding_model=model_path.name, embedding_revision=revision)
        return open_retriever(path)


@app.get("/ready")
def ready():
    try:
        local_retriever()
    except RuntimeError as exc:
        return JSONResponse({"status": "unavailable", "detail": str(exc)}, status_code=503)
    return {"status": "ready"}


def policy_response(req, key):
    try:
        return answer_policy(req.message, lambda query: local_retriever().search(query, top_k=3),
                             key=key, model=config.gemini_model)
    except RuntimeError as exc:
        result = ResearchResult(mode="unavailable", response=str(exc), fallback_reason="policy_index_unavailable")
        return result


def run_research(req, route):
    mode = "internal" if route == "lookup" else req.mode
    with request_audit(route, mode) as audit:
        if mode == "public":
            result = public_research(req.message, key=config.tavily_api_key)
        else:
            key = config.google_api_key if route == "chat" else ""
            result = policy_response(req, key)
        status = 503 if result.fallback_reason == "policy_index_unavailable" else 200
        audit.update(outcome=result.mode, fallback_reason=result.fallback_reason, status=status)
        return JSONResponse(result.model_dump(), status_code=status,
                            headers={"X-Request-ID": audit["request_id"]})


@app.post("/lookup", response_model=ResearchResult)
def lookup(req: ChatRequest):
    return run_research(req, "lookup")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/chat", response_model=ResearchResult)
def chat(req: ChatRequest):
    return run_research(req, "chat")


# Serve the frontend
app.mount("/", StaticFiles(directory="frontend", html=True), name="frontend")
