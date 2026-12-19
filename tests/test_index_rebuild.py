import pytest

from app.rag import ChromaRetriever, DocumentChunk, active_index
from scripts.ingest import rebuild


def test_rebuild_replaces_source_and_preserves_previous_build_on_failure(tmp_path, fake_embeddings, monkeypatch):
    original = [DocumentChunk("policy:v1:0", "policy.md", "MFA", "MFA required"),
                DocumentChunk("deleted:v1:0", "deleted.md", "Retired", "Retired policy")]

    def snapshot():
        stored = ChromaRetriever(index_path=active_index(tmp_path), create=False).collection.get()
        return dict(zip(stored["ids"], stored["documents"]))

    rebuild(tmp_path, original)
    first = snapshot()
    rebuild(tmp_path, original)
    assert snapshot() == first

    revised = [DocumentChunk("policy:v2:0", "policy.md", "MFA", "MFA required for remote access")]
    rebuild(tmp_path, revised)
    assert snapshot() == {revised[0].id: revised[0].content}
    previous = active_index(tmp_path)

    def interrupt(self, chunks):
        raise KeyboardInterrupt

    monkeypatch.setattr(ChromaRetriever, "ingest", interrupt)
    with pytest.raises(KeyboardInterrupt):
        rebuild(tmp_path, original)
    assert active_index(tmp_path) == previous
    assert snapshot() == {revised[0].id: revised[0].content}
