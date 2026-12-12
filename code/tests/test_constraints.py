import json
import sys
import unittest
from pathlib import Path

CODE_DIR = Path(__file__).resolve().parent.parent
if str(CODE_DIR) not in sys.path:
    sys.path.insert(0, str(CODE_DIR))

from tools.evidence_retriever import EvidenceRetriever
from validation.output_validator import validate_case_output


class TestConstraints(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ret = EvidenceRetriever()

    def test_validator_catches_bad_budget_and_ineligible_scope(self):
        req = {
            "case_id": "case_02",
            "campaign_id": "campaign_01",
            "as_of": "2026-01-17",
            "budget_usd": "171.0",
        }
        # scope_02 does not belong to case_02 and budget doesn't reconcile
        bad_row = {
            "case_id": "case_02",
            "allocations_json": json.dumps([
                {"ad_variant_id": "ad_04", "scope": {"scope_id": "scope_02"}, "allocation_usd": 200}
            ]),
            "unallocated_budget_usd": 0,
            "decision_metrics_json": "[]",
            "creative_recommendations_json": "[]",
            "comparisons_json": "[]",
            "evidence_refs_json": "[]",
            "rationale": "Test bad row.",
        }
        errs = validate_case_output(self.ret, req, bad_row)
        self.assertTrue(len(errs) >= 2)


if __name__ == "__main__":
    unittest.main()
