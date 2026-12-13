"""Test prices, timing and how a finished result is described."""

import unittest
from types import SimpleNamespace

import tests.fakes  # noqa: F401  puts code/ on the path
from agent.analyses.comparisons import lift
from agent.analyses.experiments import price_test


def priced(left, per_arm, fee=0.0, **kw):
    return price_test(SimpleNamespace(left=left, note=lambda *a, **k: None), {}, per_arm, fee, **kw)


class Price(unittest.TestCase):
    def test_both_arms_and_the_fee_are_counted(self):
        c = priced(65, 22, 6)
        self.assertEqual((c["estimated_cost_usd"], c["fits_budget"]), (50, True))

    def test_exactly_the_money_left_fits(self):
        self.assertTrue(priced(50, 22, 6)["fits_budget"])

    def test_the_shortfall_is_reported(self):
        c = priced(40, 22, 6)
        self.assertEqual((c["fits_budget"], c["shortfall_usd"]), (False, 10))

    def test_delivery_and_review_days_both_count(self):
        timing = dict(start="2026-02-22", need=24, per_day=12, avail=30, review=2)
        self.assertEqual(priced(99, 10, deadline="2026-02-26", **timing)["result_date"], "2026-02-26")
        self.assertTrue(priced(99, 10, deadline="2026-02-26", **timing)["fits_deadline"])
        self.assertFalse(priced(99, 10, deadline="2026-02-25", **timing)["fits_deadline"])

    def test_a_small_roster_blocks_the_test(self):
        self.assertFalse(
            priced(99, 10, start="2026-02-22", need=16, per_day=16, avail=13, review=2, deadline="2026-03-01")["sample_available"]
        )


class Lift(unittest.TestCase):
    def test_lift_is_outcomes_per_dollar(self):
        a, b = SimpleNamespace(outcomes=10, spend=100.0, per_dollar=0.1), SimpleNamespace(outcomes=15, spend=100.0, per_dollar=0.15)
        self.assertAlmostEqual(lift(a, b), 50.0)


if __name__ == "__main__":
    unittest.main()
