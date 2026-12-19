import re

import pytest

from app.rag import ChromaRetriever, DocumentChunk, generate_embeddings, get_embedding_model, structure_aware_chunk


def test_structure_aware_chunk():
    def tokenize(text, add_special_tokens=True, return_offsets_mapping=False):
        words = list(re.finditer(r"\S+", text))
        return {"input_ids": [0] * (len(words) + 2 * add_special_tokens),
                "offset_mapping": [word.span() for word in words]}

    md = "# Header 1\nA short rule.\n## Header 2\n" + "word " * 40
    chunks = structure_aware_chunk(md, "test.md", max_tokens=20, tokenizer=tokenize)
    assert len(chunks) > 2
    assert chunks[0].section == "Header 1"
    assert all(chunk.content.startswith("Header 1 > Header 2\n\n") for chunk in chunks[1:])
    assert all(len(tokenize(chunk.content)["input_ids"]) <= 20 for chunk in chunks)


@pytest.mark.integration
def test_local_embeddings():
    emb = generate_embeddings(["hello", "world"])
    assert len(emb) == 2
    assert len(emb[0]) == 384


@pytest.mark.integration
def test_rule_and_exception_survive_long_paragraph(isolated_index):
    rule = "Remote access requires MFA. During supervised recovery, TOTP is permitted."
    doc = "# Authentication\n## Recovery\n" + "Background. " * 120 + rule + " Background." * 120
    chunks = structure_aware_chunk(doc, "access.md")
    tokenizer = get_embedding_model().tokenizer
    assert len(chunks) > 1
    assert all(len(tokenizer(chunk.content)["input_ids"]) <= 256 for chunk in chunks)
    retriever = ChromaRetriever()
    retriever.ingest(chunks)
    results, _ = retriever.rank("What MFA exception allows TOTP during supervised recovery?", "dense", 1)
    assert rule in results[0].content


def test_chroma_retriever(isolated_index, fake_embeddings):
    retriever = ChromaRetriever(collection_name="test_collection")
    chunks = [
        DocumentChunk(id="test_1", document_name="doc.md", section="Auth", content="MFA is required for access."),
        DocumentChunk(id="test_2", document_name="doc.md", section="Cloud", content="Use AWS for cloud storage.")
    ]
    retriever.ingest(chunks)
    for strategy in ("lexical", "dense", "hybrid"):
        results, _ = retriever.rank("MFA access", strategy, 2)
        assert results[0].id == "test_1"
