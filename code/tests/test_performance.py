"""Tests for the performance tool, including a comparison with the worked plans. No API calls."""

import csv
import json
import unittest
from collections import Counter
from fractions import Fraction

from agent import config, data, performance
from agent.performance import CONFIRMED, PENDING, UNAVAILABLE


class PerformanceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dataset = data.Dataset(config.Paths.dataset)
        cls.case_ids = [*cls.dataset.scored, *cls.dataset.samples]

    def results(self, case_id, eligible_only=True):
        rows = performance.get_performance(self.dataset.case(case_id))
        return [row for row in rows if row.can_be_funded or not eligible_only]

    def by_ad(self, case_id):
        return {row.ad_id: row for row in self.results(case_id)}

    def test_worked_plans_have_the_same_metrics(self):
        with (self.dataset.folder / "sample_output.csv").open(encoding="utf-8", newline="") as source:
            plans = {row["case_id"]: json.loads(row["decision_metrics_json"]) for row in csv.DictReader(source)}
        self.assertEqual(len(plans), 37)
        for case_id, expected in plans.items():
            request = self.dataset.request(case_id)
            ours = Counter()
            for row in self.results(case_id):
                ours[self._key(performance.metrics_entry(row, request))] += 1
            self.assertEqual(ours, Counter(map(self._key, expected)), case_id)

    @staticmethod
    def _key(entry):
        """Compare the fields that the output guide defines. Extra fields are optional."""
        primary = [entry["primary"][name] for name in ("name", "value", "unit", "status")]
        secondary = [
            entry["secondary"][name]
            for name in ("name", "value", "unit", "status", "operator", "limit", "meets_limit")
        ]
        return entry["ad_variant_id"], entry["scope"]["scope_id"], *primary, *secondary

    def test_delivery_rows(self):
        rows = self.results("case_49", eligible_only=False)
        self.assertEqual(len(rows), 4)
        self.assertEqual(sum(row.can_be_funded for row in rows), 2)
        costs = [round(float(row.primary_value), 2) for row in rows]
        self.assertEqual(costs, [5.98, 11.96, 8.7, 6.84])

    def test_path_to_the_result(self):
        row = self.results("case_49")[0]
        self.assertEqual((row.impressions, row.clicks), (58029, 2052))
        self.assertEqual([(step.event, step.value) for step in row.steps], [("parlour_directions_tap", 316)])
        self.assertEqual(row.outcome.value, 64)

    def test_signed_count_beats_a_newer_dashboard(self):
        rows = self.by_ad("case_323")
        self.assertEqual(rows["ad_01"].outcome.value, 13)
        self.assertEqual(round(float(rows["ad_05"].primary_value), 2), 6.58)
        reasons = Counter(item.reason for item in rows["ad_01"].ignored)
        self.assertEqual(reasons, {performance.NOT_SIGNED: 1, performance.REPLACED: 1})

    def test_every_report_wording_was_reviewed(self):
        """Suspicious wordings must all be caught. A new one fails here until it is reviewed."""
        suspicious = ("dashboard", "deck", "provisional", "partial", "day is incomplete", "only the first")
        caught, partial, trusted = Counter(), Counter(), []
        for case_id in self.case_ids:
            for row in self.results(case_id, eligible_only=False):
                caught.update(count.event for count in row.unsigned_counts)
                partial.update(step.event for step in row.steps if step.status == performance.PARTIAL)
                for count in (row.outcome, *row.steps):
                    text = (count.definition or "").lower()
                    if count.status != performance.PARTIAL and any(word in text for word in suspicious):
                        trusted.append((case_id, text))
        self.assertEqual(trusted, [])
        self.assertEqual(
            caught,
            {
                "planning_deck_credited_outcomes": 34,
                "dashboard_display_count": 20,
                "sandbox_completion_dashboard_rows": 2,
                "engaged_landing_page_session": 1,
            },
        )
        self.assertEqual(partial, {"landing_engaged_session": 19, "landing_page_session": 20})

    def test_pending_audit_replaces_an_older_rate(self):
        rows = self.by_ad("case_189")
        self.assertEqual(rows["ad_140"].secondary.status, PENDING)
        self.assertIsNone(rows["ad_140"].secondary.percent)
        self.assertIsNone(rows["ad_140"].secondary.meets_limit)
        self.assertEqual(rows["ad_139"].outcome.value, 84)
        self.assertTrue(rows["ad_139"].secondary.meets_limit)

    def test_settled_zero_is_not_pending(self):
        statuses = Counter()
        for case_id, request in self.dataset.scored.items():
            if request["question"].startswith("The client asks whether to revise"):
                for row in self.results(case_id):
                    if f"test for {row.ad_id} only" in request["question"]:
                        statuses[row.outcome.status, row.outcome.value, row.primary_status] += 1
        self.assertEqual(statuses, {(CONFIRMED, 0, UNAVAILABLE): 10, (PENDING, None, PENDING): 10})

    def test_two_safety_checks(self):
        for case_id in ("case_429", "case_382"):
            for row in self.results(case_id):
                self.assertEqual(row.secondary.metric, "first_attempt_assigned_test_link_share")
                self.assertEqual([rate.metric for rate in row.other_rates], ["live_mode_misrouting_rate"])

    def test_every_number_has_a_source(self):
        for case_id in self.case_ids:
            for row in self.results(case_id, eligible_only=False):
                for item in (row.outcome, row.secondary, *row.steps, *row.other_rates):
                    self.assertTrue(item.source_id or item.status == UNAVAILABLE, case_id)
                if row.limit:
                    self.assertTrue(row.limit.source_id)

    def test_limits_are_in_force(self):
        known = {row["limit_id"]: row for row in data.read_table(self.dataset.folder, "ad_limits")}
        checked = 0
        for case_id in self.case_ids:
            as_of = self.dataset.request(case_id)["as_of"]
            for row in self.results(case_id):
                if row.limit:
                    checked += 1
                    self.assertLessEqual(known[row.limit.source_id]["effective_on"], as_of)
        self.assertGreater(checked, 0)

    def test_peers_can_never_be_funded(self):
        peers = performance.get_peer_performance(self.dataset.case("case_68"))
        self.assertTrue(peers)
        self.assertFalse(any(row.can_be_funded for row in peers))


class CalculationTest(unittest.TestCase):
    def test_limit_boundaries(self):
        cases = [
            ("<=", 99, True), ("<=", 100, True), ("<=", 101, False),
            (">=", 99, False), (">=", 100, True), (">=", 101, True),
        ]
        for operator, numerator, expected in cases:
            rate = Fraction(100 * numerator, 1000)
            self.assertIs(performance.meets(rate, operator, "10"), expected, (operator, numerator))

    def test_rounding_cannot_hide_a_failure(self):
        self.assertFalse(performance.meets(Fraction(100 * 10001, 100000), "<=", "10"))

    def test_zero_outcomes(self):
        self.assertIsNone(performance.primary_value("cost_per_outcome", 0, 50, None, Fraction(0)))
        self.assertEqual(performance.primary_value("max_confirmed_outcomes", 0, 50, None, Fraction(0)), 0)

    def test_net_value_subtracts_spend_and_incentives(self):
        value = performance.primary_value("net_value", 10, 30, Fraction(5), Fraction(1, 2))
        self.assertEqual(value, 15)
        self.assertIsNone(performance.primary_value("net_value", 10, 30, None, Fraction(0)))


if __name__ == "__main__":
    unittest.main()
