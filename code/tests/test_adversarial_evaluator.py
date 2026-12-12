import copy
import csv
import json
import sys
import unittest
from pathlib import Path

CODE_DIR = Path(__file__).resolve().parent.parent
if str(CODE_DIR) not in sys.path:
    sys.path.insert(0, str(CODE_DIR))

import config
from evaluation.evaluator import IndependentDatasetOracle, evaluate_case_independently


class TestAdversarialEvaluator(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.oracle = IndependentDatasetOracle()
        with open(config.SAMPLE_MARKETING_REQUESTS_CSV, encoding="utf-8") as f:
            cls.reqs = {r["case_id"]: r for r in csv.DictReader(f)}
        with open(config.SAMPLE_OUTPUT_CSV, encoding="utf-8") as f:
            cls.outs = {r["case_id"]: r for r in csv.DictReader(f)}

    @classmethod
    def tearDownClass(cls):
        cls.oracle.close()

    def _base_case01(self):
        return copy.deepcopy(self.reqs["case_01"]), copy.deepcopy(self.outs["case_01"])

    def test_01_rejects_post_as_of_evidence(self):
        req, row = self._base_case01()
        # Pick an actual report published after case_01 as_of (2026-06-05)
        fut = self.oracle._conn("outcome_reports.sqlite").execute(
            "SELECT report_id FROM outcome_reports WHERE reported_on > ? LIMIT 1", (req["as_of"],)
        ).fetchone()
        refs = json.loads(row["evidence_refs_json"])
        refs.append({"source_id": fut["report_id"], "detail": "Leaked future report"})
        row["evidence_refs_json"] = json.dumps(refs)
        res = evaluate_case_independently(self.oracle, req, row)
        self.assertEqual(res["verdict"], "FAIL")
        self.assertTrue(any("Post-as_of" in f for f in res["failures"]))

    def test_02_rejects_ineligible_placement(self):
        req, row = copy.deepcopy(self.reqs["case_02"]), copy.deepcopy(self.outs["case_02"])
        # case_02 has an ineligible scope in Chicago (let's grab it from oracle)
        scopes = self.oracle.get_scopes("case_02")
        inelig_sid = next(sid for sid, s in scopes.items() if s["eligible"] != 1)
        row["allocations_json"] = json.dumps([
            {"ad_variant_id": "ad_04", "scope": {"scope_id": inelig_sid}, "allocation_usd": 171}
        ])
        row["unallocated_budget_usd"] = "0"
        res = evaluate_case_independently(self.oracle, req, row)
        self.assertEqual(res["verdict"], "FAIL")
        self.assertTrue(any("ineligible" in f.lower() for f in res["failures"]))

    def test_03_rejects_incorrect_primary_denominator(self):
        req, row = self._base_case01()
        ms = json.loads(row["decision_metrics_json"])
        for m in ms:
            if m["ad_variant_id"] == "ad_13" and m["scope"]["scope_id"] == "scope_29":
                m["primary"]["value"] = 0.47  # wrong denominator (e.g. spend/clicks instead of spend/outcomes)
        row["decision_metrics_json"] = json.dumps(ms)
        res = evaluate_case_independently(self.oracle, req, row)
        self.assertEqual(res["verdict"], "FAIL")
        self.assertTrue(any("denominator" in f.lower() for f in res["failures"]))

    def test_04_rejects_secondary_limit_violation(self):
        req, row = self._base_case01()
        # ad_13 in scope_110 failed secondary limit (12% > 10%)
        row["allocations_json"] = json.dumps([
            {"ad_variant_id": "ad_13", "scope": {"scope_id": "scope_110"}, "allocation_usd": 70}
        ])
        row["unallocated_budget_usd"] = "110"
        res = evaluate_case_independently(self.oracle, req, row)
        self.assertEqual(res["verdict"], "FAIL")
        self.assertTrue(any("secondary limit" in f.lower() for f in res["failures"]))

    def test_05_rejects_pending_metric_treated_as_confirmed(self):
        req, row = self._base_case01()
        ms = json.loads(row["decision_metrics_json"])
        for m in ms:
            if m["ad_variant_id"] == "ad_12" and m["scope"]["scope_id"] == "scope_29":
                m["secondary"]["status"] = "confirmed"
                m["secondary"]["value"] = 5.0
                m["secondary"]["meets_limit"] = True
        row["decision_metrics_json"] = json.dumps(ms)
        res = evaluate_case_independently(self.oracle, req, row)
        self.assertEqual(res["verdict"], "FAIL")
        self.assertTrue(any("secondary status mismatch" in f.lower() for f in res["failures"]))

    def test_06_rejects_invalid_ab_causal_attribution(self):
        req, row = self._base_case01()
        comps = json.loads(row["comparisons_json"])
        comps[0]["varied"] = ["headline and image and CTA"]
        comps[0]["finding"] = "The isolated effect of the headline alone drove the win."
        row["comparisons_json"] = json.dumps(comps)
        res = evaluate_case_independently(self.oracle, req, row)
        self.assertEqual(res["verdict"], "FAIL")
        self.assertTrue(any("causal attribution" in f.lower() for f in res["failures"]))

    def test_07_rejects_unsupported_creative_recommendation(self):
        req, row = self._base_case01()
        row["creative_recommendations_json"] = json.dumps([
            {"ad_variant_id": None, "element": "color", "proposed_change": "Make it brighter."}
        ])
        res = evaluate_case_independently(self.oracle, req, row)
        self.assertEqual(res["verdict"], "FAIL")
        self.assertTrue(any("unsupported creative" in f.lower() for f in res["failures"]))

    def test_08_rejects_test_cost_exceeding_available_budget(self):
        req, row = self._base_case01()
        comps = json.loads(row["comparisons_json"])
        comps.append({
            "status": "proposed",
            "comparison_id": None,
            "arms": ["A", "B"],
            "varied": ["opening"],
            "held_fixed": ["audience"],
            "estimated_cost_usd": 500.0,
            "available_for_test_usd": 15.0,
            "fits_budget": True,
            "decision_rule": "Switch if better.",
        })
        row["comparisons_json"] = json.dumps(comps)
        res = evaluate_case_independently(self.oracle, req, row)
        self.assertEqual(res["verdict"], "FAIL")
        self.assertTrue(any("exceeds available budget" in f.lower() for f in res["failures"]))

    def test_09_rejects_invented_ids(self):
        req, row = self._base_case01()
        refs = json.loads(row["evidence_refs_json"])
        refs.append({"source_id": "outcome-report_99999", "detail": "Fake report"})
        row["evidence_refs_json"] = json.dumps(refs)
        res = evaluate_case_independently(self.oracle, req, row)
        self.assertEqual(res["verdict"], "FAIL")
        self.assertTrue(any("fabricated evidence source_id" in f.lower() for f in res["failures"]))

    def test_10_rejects_budget_arithmetic_mismatch(self):
        req, row = self._base_case01()
        row["unallocated_budget_usd"] = "999"
        res = evaluate_case_independently(self.oracle, req, row)
        self.assertEqual(res["verdict"], "FAIL")
        self.assertTrue(any("budget mismatch" in f.lower() for f in res["failures"]))

    def test_11_rejects_fabricated_media_path(self):
        req, row = self._base_case01()
        row["creative_recommendations_json"] = json.dumps([
            {"ad_variant_id": "ad_13", "element": "image", "proposed_change": "x", "reference": "media/fake/missing.jpg"}
        ])
        res = evaluate_case_independently(self.oracle, req, row)
        self.assertEqual(res["verdict"], "FAIL")
        self.assertTrue(any("fabricated media path" in f.lower() for f in res["failures"]))

    def test_12_rejects_nonexistent_video_timestamp(self):
        req, row = self._base_case01()
        row["creative_recommendations_json"] = json.dumps([
            {"ad_variant_id": "ad_13", "element": "video opening", "proposed_change": "x", "reference": "00:55–00:59"}
        ])
        res = evaluate_case_independently(self.oracle, req, row)
        self.assertEqual(res["verdict"], "FAIL")
        self.assertTrue(any("nonexistent video timestamp" in f.lower() for f in res["failures"]))

    def test_13_rejects_contradicting_creative_evidence(self):
        req, row = self._base_case01()
        # ad_12 is text-only (no video media_path)
        row["creative_recommendations_json"] = json.dumps([
            {"ad_variant_id": "ad_12", "element": "video opening shot", "proposed_change": "Trim the video opening."}
        ])
        res = evaluate_case_independently(self.oracle, req, row)
        self.assertEqual(res["verdict"], "FAIL")
        self.assertTrue(any("contradicts creative evidence" in f.lower() for f in res["failures"]))

    def test_14_rejects_allocation_exceeding_placement_cap(self):
        req, row = self._base_case01()
        # ad_12 in scope_110 has ad_limit max_spend_usd = 55
        row["allocations_json"] = json.dumps([
            {"ad_variant_id": "ad_12", "scope": {"scope_id": "scope_110"}, "allocation_usd": 70},
            {"ad_variant_id": "ad_13", "scope": {"scope_id": "scope_29"}, "allocation_usd": 110},
        ])
        row["unallocated_budget_usd"] = "0"
        res = evaluate_case_independently(self.oracle, req, row)
        self.assertEqual(res["verdict"], "FAIL")
        self.assertTrue(any("exceeds ad_limit" in f.lower() for f in res["failures"]))

    def test_15_rejects_test_proposed_beyond_deadline(self):
        req, row = self._base_case01()
        comps = json.loads(row["comparisons_json"])
        comps.append({
            "status": "proposed",
            "comparison_id": None,
            "arms": ["A", "B"],
            "varied": ["opening"],
            "held_fixed": ["audience"],
            "fits_deadline": True,
            "decision_rule": "Run for 14 days and switch if better.",
        })
        row["comparisons_json"] = json.dumps(comps)
        res = evaluate_case_independently(self.oracle, req, row)
        self.assertEqual(res["verdict"], "FAIL")
        self.assertTrue(any("beyond campaign deadline" in f.lower() for f in res["failures"]))

    def test_16_rejects_incorrect_net_value(self):
        req = copy.deepcopy(self.reqs["case_12"])
        row = copy.deepcopy(self.outs["case_12"])
        ms = json.loads(row["decision_metrics_json"])
        ms[0]["primary"]["value"] = 9999.0  # corrupt net_value
        row["decision_metrics_json"] = json.dumps(ms)
        res = evaluate_case_independently(self.oracle, req, row)
        self.assertEqual(res["verdict"], "FAIL")
        self.assertTrue(any("net_value" in f.lower() for f in res["failures"]))

    def test_17_rejects_rationale_contradicting_decision(self):
        req, row = self._base_case01()
        row["rationale"] = "Leave the full $180 unallocated because no ad passed."
        res = evaluate_case_independently(self.oracle, req, row)
        self.assertEqual(res["verdict"], "FAIL")
        self.assertTrue(any("rationale contradicts" in f.lower() for f in res["failures"]))


if __name__ == "__main__":
    unittest.main()
