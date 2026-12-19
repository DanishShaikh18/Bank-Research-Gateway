"""Download the revision used by the default local policy lookup."""
from huggingface_hub import snapshot_download

from app.config import DEFAULT_EMBEDDING_MODEL, DEFAULT_EMBEDDING_REVISION


if __name__ == "__main__":
    snapshot_download(
        repo_id="BAAI/bge-small-en-v1.5",
        revision=DEFAULT_EMBEDDING_REVISION,
        local_dir=DEFAULT_EMBEDDING_MODEL,
        allow_patterns=["*.json", "vocab.txt", "model.safetensors"],
    )
