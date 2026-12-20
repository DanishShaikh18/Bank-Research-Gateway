import json
from types import SimpleNamespace
from unittest import TestCase

from evals.check_answers import SAVED, grade
from evals.run_rag_eval import POLICIES, complete_evidence, load_cases

from evals.run_rag_eval import quality_passes, score_case, summarize


class SectionEvaluationTests(TestCase):
    case = {
        "id": "fixture",
        "category": "multi_section",
        "question": "What are both controls?",
        "answerable": True,
        "evidence": [[["policy.md", "MFA"], ["alternate.md", "MFA"]], [["policy.md", "Session"]]],
    }

    def test_wrong_section_and_empty_results_fail(self):
        for sections in ([], [("policy.md", "Introduction")]):
            row = score_case(self.case, sections, 0)
            self.assertFalse(row["hit"])
            self.assertFalse(quality_passes(summarize([row])))

    def test_alternative_evidence_and_partial_coverage(self):
        row = score_case(self.case, [("policy.md", "Introduction"), ("alternate.md", "MFA")], 0)
        self.assertTrue(row["hit"])
        self.assertEqual(row["reciprocal_rank"], 0.5)
        self.assertEqual(row["found_groups"], 1)
        self.assertEqual(summarize([row])["all_evidence_found"], 0)

    def test_unanswerable_results_are_reported_separately(self):
        case = {**self.case, "answerable": False, "evidence": []}
        totals = summarize([score_case(case, [("policy.md", "MFA")], 0)])
        self.assertEqual(totals["answerable"], 0)
        self.assertEqual(totals["unanswerable_with_results"], 1)


def test_required_exception_and_citation():
    case = {"answerable": True, "evidence": [[["p.md", "Access"]]],
            "quotes": [["Allowed.", "Only with approval."]]}
    first = SimpleNamespace(document_name="p.md", section="Access", content="Allowed.")
    second = SimpleNamespace(document_name="p.md", section="Access", content="Only with approval.")
    assert not complete_evidence(case, [first])
    assert complete_evidence(case, [first, second])
    result = {"mode": "cited_answer", "sources": [
        {"id": "S1", "document": "p.md", "section": "Access", "excerpt": first.content},
        {"id": "S2", "document": "p.md", "section": "Access", "excerpt": second.content}],
        "response": "Allowed. [S1]"}
    assert not grade(case, result)["correct"]
    result["response"] += "\nOnly with approval. [S1]"
    assert grade(case, result) == {"correct": False, "supported": 1, "citations": 2}
    result["response"] = "Allowed. [S1]\nOnly with approval. [S2]"
    assert grade(case, result)["correct"]
    assert not grade({"answerable": False}, {"mode": "excerpts"})["correct"]


def test_saved_citations_match_fixture_sections():
    cases = {c["id"]: c for c in load_cases(sorted(POLICIES.glob("*.md")))}
    for row in json.loads(SAVED.read_text(encoding="utf-8")):
        result = row["result"]
        score = grade(cases[row["id"]], result)
        assert score["supported"] == score["citations"]
        for source in result["sources"]:
            policy = (POLICIES / source["document"]).read_text(encoding="utf-8")
            section = policy.split("\n## " + source["section"] + "\n", 1)[1].split("\n## ", 1)[0]
            assert source["excerpt"].split("\n\n", 1)[1] in section
