from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from functools import cached_property
from collections import Counter
from math import log
import re

import chromadb

from app.config import config
from app.telemetry import current_audit, record, stage

CHUNK_TOKENS = 256
CHUNK_OVERLAP = 32
DENSE_MIN_SIMILARITY = 0.68


@dataclass
class DocumentChunk:
    id: str
    document_name: str
    section: str
    content: str
    metadata: dict | None = None


def active_index(root):
    root = Path(root)
    pointer = root / "active"
    if pointer.is_file():
        generation = pointer.read_text(encoding="utf-8").strip()
        if not re.fullmatch(r"build-[a-f0-9]{32}", generation):
            raise RuntimeError("Invalid active policy index. Rebuild it with python -m scripts.ingest.")
        return root / generation
    return root


def structure_aware_chunk(markdown_text, document_name, max_tokens=CHUNK_TOKENS, *,
                          tokenizer=None, revision=None):
    if tokenizer is None:
        model = get_embedding_model()
        tokenizer = model.tokenizer
        max_tokens = min(max_tokens, model.max_seq_length)
    revision = revision or sha256(markdown_text.encode("utf-8")).hexdigest()
    chunks = []
    headings = []
    lines = []

    def add_section():
        body = "\n".join(lines).strip()
        if not body:
            return
        path = " > ".join(title for _, title in headings) or "General"
        section = headings[-1][1] if headings else "General"
        offsets = tokenizer(body, add_special_tokens=False, return_offsets_mapping=True)["offset_mapping"]
        prefix = path + "\n\n"
        budget = max_tokens - len(tokenizer(prefix)["input_ids"])
        if budget < 1:
            raise ValueError(f"Heading exceeds embedding budget in {document_name}: {path}")
        start = 0
        while start < len(offsets):
            end = min(start + budget, len(offsets))
            while end > start:
                text = prefix + body[offsets[start][0]:offsets[end - 1][1]]
                if len(tokenizer(text)["input_ids"]) <= max_tokens:
                    break
                end -= 1
            if end == start:
                raise ValueError(f"Cannot fit passage within embedding budget in {document_name}: {path}")
            chunk_id = f"{document_name}:{revision}:{len(chunks)}"
            chunks.append(DocumentChunk(chunk_id, document_name, section, text,
                                        {"heading_path": path, "revision": revision}))
            if end == len(offsets):
                break
            start = end - min(CHUNK_OVERLAP, (end - start) // 4)

    for line in markdown_text.splitlines():
        heading = re.match(r"^(#{1,6})\s+(.+)$", line)
        if heading:
            add_section()
            lines.clear()
            level, title = len(heading[1]), heading[2].strip()
            headings[:] = [(depth, name) for depth, name in headings if depth < level]
            headings.append((level, title))
        else:
            lines.append(line)
    add_section()
    return chunks


_embedding_model_instance = None


def get_embedding_model():
    global _embedding_model_instance
    if _embedding_model_instance is None:
        from sentence_transformers import SentenceTransformer
        try:
            _embedding_model_instance = SentenceTransformer(config.embedding_model, local_files_only=True, device="cpu")
        except (ValueError, OSError) as exc:
            raise RuntimeError("Local embedding model unavailable. Run python -m scripts.prepare_model or check EMBEDDING_MODEL.") from exc
    return _embedding_model_instance


def generate_embeddings(texts):
    if not texts:
        return []
    model = get_embedding_model()
    if current_audit.get() is not None:
        token_ids = model.tokenizer(texts, truncation=True, max_length=model.max_seq_length)["input_ids"]
        record(embedding_input_tokens=sum(map(len, token_ids)))
    return model.encode(texts, normalize_embeddings=True, show_progress_bar=False).tolist()


def lexical_terms(text):
    from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS

    return [word for word in re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", text.lower())
            if len(word) > 1 and word not in ENGLISH_STOP_WORDS]


class ChromaRetriever:
    def __init__(self, collection_name="internal_knowledge", *, create=True, index_path=None):
        path = index_path if index_path is not None else active_index(config.chroma_persist_directory)
        self.client = chromadb.PersistentClient(path=str(path))
        if create:
            self.collection = self.client.get_or_create_collection(
                name=collection_name, metadata={"hnsw:space": "cosine"}
            )
        else:
            self.collection = self.client.get_collection(name=collection_name)

    def ingest(self, chunks):
        if not chunks:
            return
        texts = [chunk.content for chunk in chunks]
        self.collection.add(
            ids=[chunk.id for chunk in chunks], documents=texts,
            embeddings=generate_embeddings(texts),
            metadatas=[{**(chunk.metadata or {}), "document_name": chunk.document_name,
                        "section": chunk.section} for chunk in chunks],
        )
        self.__dict__.pop("lexical_index", None)

    @staticmethod
    def as_chunk(chunk_id, document, metadata):
        return DocumentChunk(chunk_id, metadata["document_name"], metadata["section"], document, metadata)

    @cached_property
    def lexical_index(self):
        rows = self.collection.get()
        documents = []
        frequencies = Counter()
        for chunk_id, document, metadata in zip(rows["ids"], rows["documents"], rows["metadatas"]):
            terms = lexical_terms(document)
            counts = Counter(terms)
            frequencies.update(counts.keys())
            documents.append((self.as_chunk(chunk_id, document, metadata), counts, len(terms)))
        average = sum(length for _, _, length in documents) / max(len(documents), 1)
        return documents, frequencies, max(average, 1)

    def rank_lexical(self, query, depth):
        documents, frequencies, average = self.lexical_index
        weights = {term: log(1 + (len(documents) - frequencies[term] + 0.5) / (frequencies[term] + 0.5))
                   for term in sorted(set(lexical_terms(query))) if frequencies[term]}
        scored = []
        for chunk, counts, length in documents:
            norm = 1.2 * (0.25 + 0.75 * length / average)
            score = sum(weight * 2.2 * counts[term] / (counts[term] + norm) for term, weight in weights.items())
            if score > 0:
                scored.append((chunk, score))
        return sorted(scored, key=lambda hit: (-hit[1], hit[0].id))[:depth]

    def rank_dense(self, query, depth):
        with stage("query_embedding"):
            embeddings = generate_embeddings([query])
        with stage("retrieval"):
            results = self.collection.query(query_embeddings=embeddings, n_results=depth)
        return [(self.as_chunk(chunk_id, document, metadata), 1.0 - distance)
                for chunk_id, document, metadata, distance in zip(
                    results["ids"][0], results["documents"][0], results["metadatas"][0], results["distances"][0]
                )]

    def rank(self, query, strategy, depth):
        if strategy == "lexical":
            lexical = self.rank_lexical(query, depth)
            return [chunk for chunk, _ in lexical], lexical[0][1] if lexical else 0.0
        dense = self.rank_dense(query, depth)
        confidence = dense[0][1] if dense else 0.0
        if strategy == "dense":
            return [chunk for chunk, _ in dense], confidence
        if strategy == "policy":
            # Codes live in the introduction. Prefer the issuing document
            # over other policies that merely cross-reference the code.
            ranked = [chunk for chunk, _ in dense]
            codes = re.findall(r"\b[A-Z]+(?:-[A-Z]+)*-\d{3}\b", query.upper())
            if len(codes) == 1:
                matches = self.collection.get(where_document={"$contains": "policy " + codes[0] + "."})
                owners = {m["document_name"] for m in matches["metadatas"]}
                ranked.sort(key=lambda chunk: chunk.document_name not in owners or " > " not in chunk.content)
            return ranked, confidence
        if strategy != "hybrid":
            raise ValueError(f"Unknown retrieval strategy: {strategy}")
        # Fuse the independently selected candidate lists. Use dense score only for the query-level gate.
        scores = Counter()
        chunks = {}
        for ranking in (dense, self.rank_lexical(query, depth)):
            for position, (chunk, _) in enumerate(ranking, 1):
                chunks[chunk.id] = chunk
                scores[chunk.id] += 1 / (60 + position)
        return [chunks[key] for key in sorted(scores, key=lambda key: (-scores[key], key))], confidence

    def search(self, query, top_k=3):
        if not query.strip():
            return []
        ranked, similarity = self.rank(query, "policy", max(6, top_k))
        return ranked[:top_k] if similarity >= DENSE_MIN_SIMILARITY else []
