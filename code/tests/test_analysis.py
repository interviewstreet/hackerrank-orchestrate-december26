"""Certificates come from the decisions, and provenance labels come from the records."""
import sys
import unittest
from pathlib import Path

CODE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CODE))
from agent import provenance  # noqa: E402
from agent.data import Store, build_case, read_requests  # noqa: E402
from evaluation import analysis  # noqa: E402


class Certificates(unittest.TestCase):
    def test_certificate_matches_a_solved_request_and_follows_its_budget(self):
        store, request = Store(), read_requests()[0]
        trace = {"steps": []}
        first = analysis.analyse(store, request, trace, [])["certificate"]
        doubled = analysis.analyse(store, {**request, "budget_usd": "0"}, trace, [])["certificate"]
        self.assertTrue(first["funded"])
        self.assertEqual(doubled["funded"], [])
        self.assertEqual(sum(f["usd"] for f in first["funded"]) + first["unallocated_usd"], float(request["budget_usd"]))

    def test_claims_are_labelled_by_what_resolves(self):
        store, request = Store(), read_requests()[0]
        case = build_case(store, request)
        rows = provenance.trace_claims(store, case, f"The budget is {request['budget_usd']} dollars. "
                                       "Sales rose 987654 percent. This reads well enough.", [], [], [])
        self.assertEqual([r["status"] for r in rows], ["traced", "untraced", "unattributed"])


class Intervals(unittest.TestCase):
    def pair(self, outcomes, numerator, denominator, spend=100.0):
        case = type("C", (), {"request": {"secondary_limit_pct": "10", "secondary_operator": "<="}})()
        pair = type("P", (), {"outcomes": outcomes, "numerator": numerator, "denominator": denominator,
                              "spend": spend})()
        return analysis.uncertainty(case, pair)

    def test_no_outcomes_has_no_upper_cost_bound_and_is_flagged(self):
        found = self.pair(0, 0, 0)
        self.assertIsNone(found["cost_per_outcome_95"][1])
        self.assertEqual(found["insufficient_evidence"], ["fewer than 5 outcomes", "no secondary result"])
        self.assertNotIn("secondary_pct_95", found)

    def test_small_samples_are_flagged_and_use_exact_bounds(self):
        found = self.pair(1, 1, 3)
        self.assertEqual(len(found["insufficient_evidence"]), 2)
        self.assertEqual(found["cost_per_outcome_95"], [round(100 / 5.5716, 2), round(100 / 0.02532, 2)])
        self.assertEqual(found["limit_reading"], "interval straddles the limit")

    def test_extreme_rates_stay_inside_0_and_100(self):
        for k, n in ((0, 5), (5, 5), (0, 100000), (100000, 100000)):
            low, high = analysis.wilson(k, n)
            self.assertTrue(0 <= low <= 100 * k / n <= high <= 100 + 1e-9, (k, n))
        self.assertGreater(analysis.wilson(0, 5)[1], 40)  # nothing observed in five is not evidence of zero

    def test_intervals_narrow_as_evidence_grows_and_unsettled_counts_get_none(self):
        width = lambda a: a["secondary_pct_95"][1] - a["secondary_pct_95"][0]
        self.assertGreater(width(self.pair(10, 4, 50)), width(self.pair(10, 400, 5000)))
        self.assertNotIn("cost_per_outcome_95", self.pair(None, 1, 100))


if __name__ == "__main__":
    unittest.main()
