import sys
import unittest
from pathlib import Path

CODE_DIR = Path(__file__).resolve().parent.parent
if str(CODE_DIR) not in sys.path:
    sys.path.insert(0, str(CODE_DIR))

from tools.brief_retriever import BriefRetriever
from tools.evidence_retriever import EvidenceRetriever
from agent.llm_reasoner import LLMReasoner


class _RejectingDummyClient:
    def __init__(self, bad_decision):
        self.bad_decision = bad_decision

    def run_agent_loop(self, request_summary, callable_map, validator_fn=None, max_tool_turns=8):
        errs = validator_fn(self.bad_decision) if validator_fn else []
        if errs:
            return None, [{"turn": "validation_reject", "errors": errs}], "constraint_fallback", "dummy"
        return self.bad_decision, [], "llm_ok", "dummy"


class TestLLMValidation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.briefs = BriefRetriever()
        cls.ret = EvidenceRetriever()

    def test_rejects_invented_source_id_and_falls_back(self):
        bad = {
            "allocations": [{"ad_variant_id": "ad_12", "scope": {"scope_id": "scope_110"}, "allocation_usd": 55}],
            "unallocated_budget_usd": 125,
            "creative_recommendations": [],
            "comparisons": [],
            "evidence_refs": [{"source_id": "fake_report_999", "detail": "hallucinated"}],
            "rationale": "Test rationale",
        }
        reasoner = LLMReasoner(_RejectingDummyClient(bad))
        req = {
            "case_id": "case_01",
            "campaign_id": "campaign_03",
            "question": "q",
            "as_of": "2026-06-05",
            "decision_deadline": "2026-06-07",
            "budget_usd": "180.0",
            "objective": "cost_per_outcome",
            "success_event": "first_fulfilled_attributed_app_order",
            "secondary_metric": "seven_day_uninstall_rate",
            "secondary_operator": "<=",
            "secondary_limit_pct": "10.0",
        }
        res = reasoner.run_agent(self.briefs, self.ret, req, "[]")
        self.assertIsNone(res["decision"])
        self.assertEqual(res["status_tag"], "constraint_fallback")
        self.assertTrue(any("fake_report_999" in e for e in res["trajectory"][0]["errors"]))

    def test_rejects_invented_ad_and_comparison_id(self):
        bad = {
            "allocations": [],
            "unallocated_budget_usd": 180,
            "creative_recommendations": [{"ad_variant_id": "ad_999", "element": "copy", "proposed_change": "x"}],
            "comparisons": [{"status": "analyzed", "comparison_id": "ab-test_999", "arms": [], "varied": [], "held_fixed": []}],
            "evidence_refs": [],
            "rationale": "Test rationale",
        }
        reasoner = LLMReasoner(_RejectingDummyClient(bad))
        req = {
            "case_id": "case_01",
            "campaign_id": "campaign_03",
            "question": "q",
            "as_of": "2026-06-05",
            "decision_deadline": "2026-06-07",
            "budget_usd": "180.0",
            "objective": "cost_per_outcome",
            "success_event": "first_fulfilled_attributed_app_order",
            "secondary_metric": "seven_day_uninstall_rate",
            "secondary_operator": "<=",
            "secondary_limit_pct": "10.0",
        }
        res = reasoner.run_agent(self.briefs, self.ret, req, "[]")
        self.assertIsNone(res["decision"])
        errs = res["trajectory"][0]["errors"]
        self.assertTrue(any("ad_999" in e for e in errs))
        self.assertTrue(any("ab-test_999" in e for e in errs))

    def test_rejects_fabricated_media_path_and_timestamp(self):
        bad = {
            "allocations": [],
            "unallocated_budget_usd": 180,
            "creative_recommendations": [
                {
                    "ad_variant_id": "ad_13",
                    "element": "image",
                    "proposed_change": "x",
                    "reference": "media/fake/nonexistent.jpg at 00:45",
                }
            ],
            "comparisons": [],
            "evidence_refs": [],
            "rationale": "Test rationale",
        }
        reasoner = LLMReasoner(_RejectingDummyClient(bad))
        req = {
            "case_id": "case_01",
            "campaign_id": "campaign_03",
            "question": "q",
            "as_of": "2026-06-05",
            "decision_deadline": "2026-06-07",
            "budget_usd": "180.0",
            "objective": "cost_per_outcome",
            "success_event": "first_fulfilled_attributed_app_order",
            "secondary_metric": "seven_day_uninstall_rate",
            "secondary_operator": "<=",
            "secondary_limit_pct": "10.0",
        }
        res = reasoner.run_agent(self.briefs, self.ret, req, "[]")
        self.assertIsNone(res["decision"])
        errs = res["trajectory"][0]["errors"]
        self.assertTrue(any("Fabricated media reference" in e for e in errs))
        self.assertTrue(any("Fabricated or unverified video timestamp" in e for e in errs))


if __name__ == "__main__":
    unittest.main()
