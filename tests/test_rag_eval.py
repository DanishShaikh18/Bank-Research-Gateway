from unittest import TestCase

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
