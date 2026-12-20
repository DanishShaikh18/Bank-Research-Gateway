"""Score extractive policy answers. Default to replaying the saved sample offline."""
import argparse
import hashlib
import json
import re
from pathlib import Path

from evals.run_rag_eval import POLICIES, load_cases


SAMPLE = ("rag_061", "rag_045", "rag_063", "rag_068", "rag_064")
SAVED = Path(__file__).with_name("expanded-answers.json")


def grade(case, result):
    if result["mode"] != "cited_answer":
        refused = result["mode"] == "insufficient_evidence"
        return {"correct": refused and not case["answerable"], "citations": 0, "supported": 0}

    sources = {s["id"]: s for s in result["sources"]}
    required = {(quote, doc, section) for refs, quotes in zip(case["evidence"], case["quotes"], strict=True)
                for doc, section in refs for quote in quotes}
    found = set()
    lines = result["response"].splitlines()
    supported = 0
    for line in lines:
        match = re.fullmatch(r"(.+) \[(S\d+)\]", line)
        if not match:
            continue
        text, code = match.groups()
        source = sources.get(code)
        if source and text in re.split(r"(?<=[.!?])\s+|\n+", source["excerpt"]):
            supported += 1
            found.add((text, source["document"], source["section"]))
    complete = all(any((quote, doc, section) in found for doc, section in refs)
                   for refs, quotes in zip(case["evidence"], case["quotes"], strict=True) for quote in quotes)
    return {"correct": bool(found) and complete and found <= required and supported == len(lines),
            "citations": len(lines), "supported": supported}


def collect(cases):
    from app.config import config
    from app.rag import ChromaRetriever
    from app.research import answer_policy
    from app.telemetry import request_audit

    if not config.google_api_key:
        raise SystemExit("Gemini key missing")
    retriever = ChromaRetriever(create=False)
    # Do not send content from a user's custom policy index.
    rows = retriever.collection.get()
    manifest = sorted(zip(rows["ids"], rows["documents"], rows["metadatas"]))
    expected = json.loads(SAVED.with_name("expanded-retrieval.json").read_text())[0]["index_sha256"]
    if hashlib.sha256(json.dumps(manifest, sort_keys=True).encode()).hexdigest() != expected:
        raise SystemExit("Rebuild the fictional fixture index first.")
    sample = []
    for case_id in SAMPLE:
        with request_audit("eval", "internal") as audit:
            result = answer_policy(cases[case_id]["question"], retriever.search,
                                   key=config.google_api_key, model=config.gemini_model)
        sample.append({"id": case_id, "model": config.gemini_model, "calls": audit["provider_calls"],
                       "usage": audit["generation_usage"], "result": result.model_dump()})
        if result.fallback_reason:
            print(result.fallback_reason)
            break
    return sample


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Use up to five Gemini calls")
    args = parser.parse_args()
    cases = {case["id"]: case for case in load_cases(sorted(POLICIES.glob("*.md")))}
    sample = collect(cases) if args.live else json.loads(SAVED.read_text(encoding="utf-8"))
    for row in sample:
        print(row["id"], row["calls"], row["result"]["mode"], grade(cases[row["id"]], row["result"]))
    if args.live:
        finished = len(sample) == len(SAMPLE) and not sample[-1]["result"]["fallback_reason"]
        path = SAVED if finished else SAVED.with_suffix(".partial.json")
        path.write_text(json.dumps(sample, indent=2) + "\n", encoding="utf-8")
