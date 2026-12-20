"""Measure section retrieval using the fictional policy corpus and a disposable index."""
import argparse
from dataclasses import replace
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "evals/rag_cases.jsonl"
POLICIES = ROOT / "fixtures/policies"
TOP_K = 3


def complete_evidence(case, passages):
    """Each required quotation must occur in an allowed source, even across chunks."""
    return all(any([p.document_name, p.section] in refs and quote in p.content for p in passages)
               for refs, quotes in zip(case["evidence"], case["quotes"], strict=True)
               for quote in quotes)


def score_case(case, sections, elapsed_ms):
    """Each evidence group contains interchangeable sections for one required fact group."""
    row = {"id": case["id"], "category": case["category"], "question": case["question"],
           "answerable": case["answerable"], "retrieved": sections, "latency_ms": elapsed_ms}
    if not case["answerable"]:
        return row
    evidence = [{tuple(section) for section in group} for group in case["evidence"]]
    ranks = [rank for rank, section in enumerate(sections, 1)
             if any(section in group for group in evidence)]
    return {**row, "expected": case["evidence"], "hit": bool(ranks),
            "reciprocal_rank": 1 / ranks[0] if ranks else 0.0,
            "required_groups": len(evidence),
            "found_groups": sum(bool(group.intersection(sections)) for group in evidence)}


def summarize(rows):
    supported = [row for row in rows if row["answerable"]]
    unsupported = [row for row in rows if not row["answerable"]]
    multi = [row for row in supported if row["required_groups"] > 1]
    return {
        "answerable": len(supported),
        "section_hits": sum(row["hit"] for row in supported),
        "complete_evidence": sum(row["complete"] for row in supported) if all(
            "complete" in row for row in supported) else None,
        "mrr_at_3": sum(row["reciprocal_rank"] for row in supported) / len(supported) if supported else None,
        "multi_source_questions": len(multi),
        "all_evidence_found": sum(row["found_groups"] == row["required_groups"] for row in multi),
        "evidence_groups_found": sum(row["found_groups"] for row in multi),
        "evidence_groups_required": sum(row["required_groups"] for row in multi),
        "unanswerable": len(unsupported),
        "unanswerable_with_results": sum(bool(row["retrieved"]) for row in unsupported),
    }


def load_cases(paths):
    cases = [json.loads(line) for line in CASES.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len({case["id"] for case in cases}) == len(cases), "Duplicate query IDs"
    sections = {
        (path.name, line.lstrip("# ").strip())
        for path in paths
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.startswith("#")
    }
    families = {}
    bodies = {}
    for path in paths:
        for part in path.read_text(encoding="utf-8").split("\n## ")[1:]:
            heading, _, body = part.partition("\n")
            bodies[path.name, heading] = body
    for case in cases:
        assert case["split"] in {"dev", "heldout"}, case["id"]
        assert families.setdefault(case["family"], case["split"]) == case["split"], case["id"]
        assert bool(case["required_facts"]) == bool(case["evidence"]) == case["answerable"], case["id"]
        assert all(group and all(tuple(ref) in sections for ref in group) for group in case["evidence"]), case["id"]
        for refs, quotes in zip(case["evidence"], case["quotes"], strict=True):
            assert quotes and all(q and any(q in bodies[tuple(ref)] for ref in refs) for q in quotes), case["id"]
    return cases


def measure(split, index_path, strategy, depth, threshold):
    import app.rag as rag

    rag.config = replace(rag.config, chroma_persist_directory=index_path)
    paths = sorted(POLICIES.glob("*.md"))
    cases = [case for case in load_cases(paths) if case["split"] == split]
    retriever = rag.ChromaRetriever(create=False)
    stored = retriever.collection.get()
    manifest = sorted(zip(stored["ids"], stored["documents"], stored["metadatas"]))
    retriever.rank("Warmup query", strategy, depth)
    rows = []
    for case in cases:
        start = perf_counter()
        results, confidence = retriever.rank(case["question"], strategy, depth)
        elapsed_ms = (perf_counter() - start) * 1000
        sections = [(result.document_name, result.section) for result in results[:TOP_K]]
        rows.append({**score_case(case, sections, elapsed_ms), "confidence": confidence,
                     "complete": case["answerable"] and complete_evidence(case, results[:TOP_K])})
    ungated = summarize(rows)
    if threshold is not None:
        rows = apply_threshold(rows, cases, threshold)
    times = sorted(row["latency_ms"] for row in rows)
    return {
        "split": split, "strategy": strategy, "depth": depth, "threshold": threshold,
        "top_k": TOP_K, "python": platform.python_version(),
        "platform": platform.platform(), "indexed_chunks": retriever.collection.count(),
        "index_sha256": hashlib.sha256(json.dumps(manifest, sort_keys=True).encode("utf-8")).hexdigest(),
        "corpus_sha256": {p.name: hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest() for p in paths},
        "totals": summarize(rows),
        "ungated": ungated,
        "by_category": {category: summarize([row for row in rows if row["category"] == category])
                        for category in sorted({row["category"] for row in rows})},
        "latency_ms": {f"p{q}": times[math.ceil(q / 100 * len(times)) - 1] for q in (50, 95)},
        "cases": rows,
        "development_thresholds": [
            {"threshold": cutoff, **summarize(apply_threshold(rows, cases, cutoff))}
            for cutoff in sorted({row["confidence"] for row in rows})
        ] if split == "dev" and threshold is None else [],
    }


def apply_threshold(rows, cases, threshold):
    scored = []
    for row, case in zip(rows, cases):
        sections = row["retrieved"] if row["confidence"] >= threshold else []
        scored.append({**score_case(case, sections, row["latency_ms"]),
                       "complete": bool(sections) and row["complete"],
                       "confidence": row["confidence"]})
    return scored


def quality_passes(totals):
    # Catch a dead or irrelevant retriever. The Phase 3 acceptance targets are
    # reported separately so this baseline can still be recorded.
    return totals["answerable"] > 0 and totals["section_hits"] > 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=("dev", "heldout"), default="dev")
    parser.add_argument("--strategy", choices=("lexical", "dense", "hybrid", "policy"), default="policy")
    parser.add_argument("--depth", type=int, default=6)
    parser.add_argument("--threshold", type=float)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--index-worker", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.index_worker:
        print(json.dumps(measure(args.split, args.index_worker, args.strategy, args.depth, args.threshold)))
        return

    # Child processes release Chroma's native handles before cleanup on Windows.
    scratch_parent = ROOT / ".local"
    scratch_parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="rag-eval-", dir=scratch_parent) as index_path:
        env = {**os.environ, "CHROMA_PERSIST_DIRECTORY": index_path, "HF_HUB_OFFLINE": "1",
               "GOOGLE_API_KEY": "", "TAVILY_API_KEY": ""}
        ingest = subprocess.run(
            [sys.executable, "-m", "scripts.ingest"], cwd=ROOT, env=env,
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        if ingest.returncode:
            raise SystemExit(ingest.stdout + ingest.stderr)
        command = [sys.executable, "-m", "evals.run_rag_eval", "--split", args.split,
                   "--index-worker", index_path, "--strategy", args.strategy, "--depth", str(args.depth)]
        if args.threshold is not None:
            command.extend(["--threshold", str(args.threshold)])
        raw = subprocess.check_output(command, cwd=ROOT, env=env, text=True, encoding="utf-8")
    report = json.loads(raw)
    if args.output:
        args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: report[key] for key in ("split", "totals", "by_category", "latency_ms")}, indent=2))
    if not quality_passes(report["totals"]):
        raise SystemExit("Retrieval failed the baseline sanity check: zero correct sections.")


if __name__ == "__main__":
    main()
