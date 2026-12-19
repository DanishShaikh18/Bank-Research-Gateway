"""Benchmark the HTTP research path and save content-free request traces."""
import argparse
from collections import Counter
from dataclasses import replace
from hashlib import sha256
from importlib.metadata import version
import json
import logging
import math
import os
from pathlib import Path
import platform
from time import perf_counter
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

import server
from app import research
from app.rag import CHUNK_TOKENS, DENSE_MIN_SIMILARITY


CASES = ("rag_025", "rag_033", "rag_040", "rag_044", "rag_045")
SUPPORTED = CASES[:3]
QUERIES_PATH = Path(__file__).with_name("rag_cases.jsonl")


class Capture(logging.Handler):
    def __init__(self):
        super().__init__()
        self.events = {}

    def emit(self, record):
        event = json.loads(record.getMessage())
        self.events[event["request_id"]] = event


def percentiles(values):
    values = sorted(values)
    if len(values) < 30:
        return None
    return {f"p{p}": round(values[math.ceil(p * len(values) / 100) - 1], 3) for p in (50, 95)}


def summary(samples):
    return {
        "requests": len(samples),
        "outcomes": dict(Counter(row["outcome"] for row in samples)),
        "http_ms": percentiles([row["http_ms"] for row in samples]),
        "stages_ms": {
            name: stat for name in sorted({key for row in samples for key in row["stage_ms"]})
            if (stat := percentiles([row["stage_ms"][name] for row in samples if name in row["stage_ms"]]))
        },
    }


def cpu_name():
    if platform.system() == "Windows":
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
            return winreg.QueryValueEx(key, "ProcessorNameString")[0].strip()
    return platform.processor() or platform.machine()


def benchmark(live_requests):
    queries = {row["id"]: row["question"] for row in map(
        json.loads, QUERIES_PATH.read_text(encoding="utf-8").splitlines()
    )}
    capture = Capture()
    logger = logging.getLogger("gateway.audit")
    logger.addHandler(capture)
    logger.propagate = False
    logger.setLevel(logging.INFO)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpx2").setLevel(logging.WARNING)

    def query(client, case_id, route="/lookup"):
        start = perf_counter()
        response = client.post(route, json={"message": queries[case_id]})
        elapsed = round((perf_counter() - start) * 1000, 3)
        event = capture.events.pop(response.headers["X-Request-ID"])
        return {"case_id": case_id, "http_ms": elapsed, **event}

    real_config = server.config
    with TestClient(server.app) as client:
        cold = query(client, CASES[0])
        local = [query(client, case_id) for _ in range(12) for case_id in CASES]
        for row in [cold, *local]:
            assert row["status"] == 200 and row["provider_calls"] == 0
            assert row["generation_usage"]["total_tokens"] == 0
        with patch.object(server, "config", replace(real_config, google_api_key="")):
            local_fallback = [query(client, case_id, "/chat") for case_id in SUPPORTED]
        assert all(row["outcome"] == "excerpts" and row["provider_calls"] == 0
                   and row["fallback_reason"] == "gemini_disabled" for row in local_fallback)

        scenario = "reported"
        attempts = 0

        def simulate(request):
            nonlocal attempts
            attempts += 1
            if scenario == "timeout":
                raise httpx.ReadTimeout("simulated", request=request)
            if scenario == "quota":
                return httpx.Response(429)
            selection = ["S99.1"] if scenario == "invalid_citations" else ["S1.1"]
            payload = {"candidates": [{"finishReason": "STOP", "content": {
                "parts": [{"text": json.dumps({"selection": selection})}]
            }}], "modelVersion": "mock-version"}
            if scenario == "reported":
                payload["usageMetadata"] = {"promptTokenCount": 300, "candidatesTokenCount": 12,
                                            "thoughtsTokenCount": 0, "totalTokenCount": 312}
            return httpx.Response(200, json=payload)

        mock_config = replace(real_config, google_api_key="mock-key", gemini_model="mock-gemini",
                              tavily_api_key="mock-key")
        with httpx.Client(transport=httpx.MockTransport(simulate)) as upstream, \
                patch.object(server, "config", mock_config), patch.object(research, "provider_client", lambda: upstream):
            simulated = [query(client, case_id, "/chat") for _ in range(10) for case_id in SUPPORTED]
            assert all(row["outcome"] == "cited_answer" and row["provider_calls"] == 1 for row in simulated)
            assert all(row["generation_usage"]["total_tokens"] == 312 for row in simulated)
            fallbacks = {}
            for scenario, expected in [("timeout", "provider_timeout"), ("quota", "provider_quota"),
                                       ("invalid_citations", "invalid_citations")]:
                row = query(client, SUPPORTED[0], "/chat")
                assert row["outcome"] == "excerpts" and row["fallback_reason"] == expected
                assert row["provider_calls"] == 1 and row["generation_usage"]["total_tokens"] is None
                fallbacks[scenario] = row
            scenario = "missing_usage"
            row = query(client, SUPPORTED[0], "/chat")
            assert row["outcome"] == "cited_answer" and row["generation_usage"]["source"] == "unknown"
            missing_usage = row
            before_block = attempts
            with patch.object(research, "MAX_REQUEST_BYTES", 100):
                blocked = query(client, SUPPORTED[0], "/chat")
            assert blocked["outbound_blocked"] and attempts == before_block and blocked["provider_calls"] == 0
            assert blocked["blocking_reason"] == "context_budget_exceeded"
            assert attempts == sum(row["provider_calls"] for row in [*simulated, *fallbacks.values(), missing_usage])
            assert all(row["generation_budget"]["request_bytes"] <= row["generation_budget"]["max_request_bytes"]
                       for row in [*simulated, *fallbacks.values(), missing_usage])

        live = []
        if live_requests and real_config.google_api_key:
            for i in range(live_requests):
                row = query(client, SUPPORTED[i % len(SUPPORTED)], "/chat")
                live.append(row)
                assert row["provider_calls"] <= 1
                if row["fallback_reason"] is not None:
                    break
            live_status = "attempted"
        else:
            live_status = "missing_key" if not real_config.google_api_key else "not_requested"

    from app.rag import ChromaRetriever

    stored = ChromaRetriever(create=False).collection.get()
    manifest = sorted(zip(stored["ids"], stored["documents"], stored["metadatas"]))
    index_sha256 = sha256(json.dumps(manifest, sort_keys=True).encode("utf-8")).hexdigest()
    return {
        "environment": {
            "platform": platform.platform(), "python": platform.python_version(), "cpu": cpu_name(),
            "logical_cpus": os.cpu_count(), "concurrency": 1,
            "versions": {name: version(name) for name in ("chromadb", "sentence-transformers", "httpx", "fastapi")},
            "index_generation": cold["index_generation"], "indexed_chunks": len(manifest),
            "index_sha256": index_sha256, "embedding_revision": cold["embedding_revision"],
            "embedding_model": cold["embedding_model"], "embedding_chunk_cap": CHUNK_TOKENS,
            "dense_top_k": 3, "dense_min_similarity": DENSE_MIN_SIMILARITY,
        },
        "cold_local": cold,
        "warm_local": {"summary": summary(local), "requests": local},
        "simulated_gemini": {"summary": summary(simulated), "requests": simulated},
        "live_gemini": {"configured_model": real_config.gemini_model, "status": live_status, "requests": live},
        "checks": {"key_free": local_fallback, "blocked": blocked, "missing_usage": missing_usage, **fallbacks},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path(".local/request-benchmark.json"))
    parser.add_argument("--live-requests", type=int, choices=range(11), default=0,
                        metavar="0-10", help="Opt in to at most this many real Gemini requests")
    args = parser.parse_args()
    result = benchmark(args.live_requests)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "output": str(args.output), "warm_local": result["warm_local"]["summary"],
        "simulated_gemini": result["simulated_gemini"]["summary"],
        "live_gemini": result["live_gemini"]["status"],
    }, indent=2))


if __name__ == "__main__":
    main()
