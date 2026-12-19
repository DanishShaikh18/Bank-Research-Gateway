"""Configuration settings for Bank Research Gateway."""
import os
from pathlib import Path
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()
PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_EMBEDDING_MODEL = PROJECT_ROOT / ".local/models/bge-small-en-v1.5"
DEFAULT_EMBEDDING_REVISION = "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a"


@dataclass(frozen=True)
class GatewayConfig:
    google_api_key: str = os.getenv("GOOGLE_API_KEY", "")
    gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    embedding_model: str = os.getenv("EMBEDDING_MODEL", str(DEFAULT_EMBEDDING_MODEL))
    tavily_api_key: str = os.getenv("TAVILY_API_KEY", "")
    chroma_persist_directory: str = os.getenv("CHROMA_PERSIST_DIRECTORY", str(PROJECT_ROOT / ".local/policy-index"))
    environment: str = os.getenv("ENVIRONMENT", "development")
    log_level: str = os.getenv("LOG_LEVEL", "INFO")


config = GatewayConfig()
