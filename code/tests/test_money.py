"""Metrics, record choice and the budget split."""

import unittest

from tests.fakes import line, outcome
from agent.data import CaseTools
from agent.metrics import money, passes, pick_outcome
from agent.planner import allocate


def split(lines, budget, **kw):
    out, left = allocate(lines, budget, **kw)
    return [(ln.ad_id, usd) for ln, usd in out], left


class Limit(unittest.TestCase):
    def test_exactly_at_the_limit_passes(self):
        self.assertTrue(passes("<=", 10.0, 10))
        self.assertTrue(passes(">=", 75.0, 75))

    def test_just_past_the_limit_fails(self):
        self.assertFalse(passes("<=", 10.01, 10))
        self.assertFalse(passes(">=", 74.99, 75))

    def test_a_missing_rate_is_unknown_and_not_a_pass(self):
        self.assertIsNone(passes("<=", None, 10))

    def test_money_has_no_stray_decimals(self):
        self.assertEqual((money(95.0), money(5.499)), (95, 5.5))


class Records(unittest.TestCase):
    def test_latest_signed_report_wins(self):
        rows = [outcome(1, "2026-01-01", 5), outcome(2, "2026-01-03", 9), outcome(3, "2026-01-02", 7)]
        self.assertEqual(pick_outcome(rows, "order")["count"], 9)

    def test_a_dashboard_never_replaces_a_signed_count(self):
        rows = [outcome(1, "2026-01-01", 5), outcome(2, "2026-01-09", 99, definition="Operational dashboard export")]
        self.assertEqual(pick_outcome(rows, "order")["count"], 5)

    def test_another_event_is_not_counted(self):
        self.assertIsNone(pick_outcome([outcome(1, "2026-01-01", 5, event="click")], "order"))

    def test_the_cutoff_hides_later_limits(self):
        row = lambda n, day, cap, starts=None: {
            "limit_id": f"ad-limit_{n}",
            "ad_id": "ad_1",
            "reported_on": day,
            "effective_on": starts or day,
            "max_spend_usd": cap,
        }
        store = type(
            "Store",
            (),
            {
                "by": {
                    "ad_limits": {
                        "s1": [
                            row(1, "2026-01-01", 50),
                            row(2, "2026-01-05", 80),
                            row(3, "2026-02-01", 500),
                            row(4, "2026-01-08", 900, "2026-01-20"),
                        ]
                    }
                }
            },
        )
        current, other = CaseTools(store, {"as_of": "2026-01-10"}, []).limits("s1")
        self.assertEqual(current["ad_1"]["max_spend_usd"], 80)
        self.assertEqual([r["limit_id"] for r in other], ["ad-limit_1", "ad-limit_4"])  # 3 is unpublished, 4 is announced but not in force


class Split(unittest.TestCase):
    def test_best_value_goes_first_and_the_cap_passes_the_rest_on(self):
        self.assertEqual(split([line("ad_1", "s1", 0.1), line("ad_2", "s2", 0.3, cap=95)], 160), ([("ad_2", 95), ("ad_1", 65)], 0))

    def test_failed_unknown_and_ineligible_ads_get_nothing(self):
        bad = [line("ad_1", ok=False), line("ad_2", ok=None), line("ad_3", eligible=0), line("ad_4", outcomes=0)]
        self.assertEqual(split(bad, 100), ([], 100))

    def test_a_loss_making_ad_gets_nothing(self):
        self.assertEqual(split([line(per_dollar=-0.2)], 100), ([], 100))

    def test_ads_in_one_placement_share_its_cap(self):
        self.assertEqual(
            split([line("ad_1", per_dollar=0.3, scope_cap=60, cap=40), line("ad_2", per_dollar=0.2, scope_cap=60)], 100),
            ([("ad_1", 40), ("ad_2", 20)], 40),
        )

    def test_a_shared_cap_covers_both_ads_together(self):
        two = [line("ad_1", "s1", 0.3, cap=70), line("ad_2", "s2", 0.2)]
        self.assertEqual(split(two, 200, shared_cap=100, shared_ads=("ad_1", "ad_2")), ([("ad_1", 70), ("ad_2", 30)], 100))

    def test_a_shared_cap_does_not_touch_other_ads(self):
        two = [line("ad_1", "s1", 0.3), line("ad_9", "s2", 0.2)]
        self.assertEqual(split(two, 200, shared_cap=100, shared_ads=("ad_1", "ad_2")), ([("ad_1", 100), ("ad_9", 100)], 0))

    def test_equal_value_prefers_the_safer_ad(self):
        self.assertEqual(split([line("ad_1", rate=9.0), line("ad_2", rate=2.0)], 50)[0], [("ad_2", 50)])


if __name__ == "__main__":
    unittest.main()
