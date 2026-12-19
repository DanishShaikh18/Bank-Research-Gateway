from dataclasses import replace

import pytest


@pytest.fixture
def isolated_index(tmp_path, monkeypatch):
    from app import rag

    monkeypatch.setattr(rag, "config", replace(rag.config, chroma_persist_directory=str(tmp_path / "chroma")))


@pytest.fixture
def fake_embeddings(monkeypatch):
    from app import rag

    def encode(texts):
        return [[1.0, 0.0] if "mfa" in text.lower() else [0.0, 1.0] for text in texts]

    monkeypatch.setattr(rag, "generate_embeddings", encode)
