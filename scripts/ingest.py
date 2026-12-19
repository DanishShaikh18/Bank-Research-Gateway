"""Build a fresh local policy index from a directory of Markdown files."""
import os
import argparse
from hashlib import sha256
from pathlib import Path
import sys
from uuid import uuid4

# Add parent directory to path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app.config import PROJECT_ROOT, config
from app.rag import ChromaRetriever, structure_aware_chunk

PII_DENSITY_QUARANTINE_THRESHOLD = 0.05

def should_quarantine(density: float) -> bool:
    return density >= PII_DENSITY_QUARANTINE_THRESHOLD

def rebuild(root, chunks):
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    generation = f"build-{uuid4().hex}"
    retriever = ChromaRetriever(index_path=root / generation)
    retriever.ingest(chunks)
    stored = retriever.collection.get()
    if dict(zip(stored["ids"], stored["documents"])) != {chunk.id: chunk.content for chunk in chunks}:
        raise RuntimeError("New index failed validation. The previous active index is still selected.")
    pointer = root / f"{generation}.pending"
    pointer.write_text(generation + "\n", encoding="utf-8")
    pointer.replace(root / "active")


def main():
    print("Bank Research Gateway RAG Ingestion Pipeline")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=PROJECT_ROOT / "fixtures/policies")
    docs_dir = parser.parse_args().source
    files = sorted(docs_dir.glob("*.md"))
    if not files:
        raise SystemExit(f"No Markdown policies found in {docs_dir}. Restore fixtures/policies or pass --source DIRECTORY.")
    from app.privacy import detect_sensitive_spans, pii_density
        
    all_chunks = []
    
    for filepath in files:
        filename = filepath.name
        with open(filepath, 'r', encoding='utf-8') as f:
            content = f.read()
        revision = sha256(content.encode("utf-8")).hexdigest()
            
        print(f"Processing {filename}...")
        
        # 1. Ingestion PII Inspection
        spans = detect_sensitive_spans(content)
        density = pii_density(content, spans)
        
        if should_quarantine(density):
            print(f"  -> REJECTED: Sensitive data density {density:.2f} exceeds threshold. Quarantined.")
            continue
            
        # Redact any found spans in-place before chunking
        if spans:
            for span in reversed(spans):
                replacement = f"[REDACTED_{span.type}]"
                content = content[:span.start] + replacement + content[span.end:]
            
        # 2. Structure-aware chunking
        chunks = structure_aware_chunk(content, filename, revision=revision)
        print(f"  -> Generated {len(chunks)} chunks.")
        
        all_chunks.extend(chunks)
        
    if not all_chunks:
        raise SystemExit("No eligible policy passages. Check the source documents and quarantine messages.")
    rebuild(config.chroma_persist_directory, all_chunks)
    print(f"Ingestion complete. {len(all_chunks)} total chunks indexed.")

if __name__ == "__main__":
    main()
