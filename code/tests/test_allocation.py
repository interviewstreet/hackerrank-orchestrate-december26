"""Tests for the budget split and every special rule. No API calls.

Rules are written by hand here, in the form that Claude will fill in later.
"""

import csv
import json
import unittest
from dataclasses import replace
from fractions import Fraction

from agent import allocation, config, data, performance, rules
from agent.allocation import PlanError
from agent.rules import RuleError


def rule(kind, **values):
    return rules.parse_rule({"kind": kind, "quote": "quoted text", "source_id": "case", **values})


SIGNED_PLAN = [
    rule("booking_option", name="Seattle video", overlaps=["Bundle"], buys=[
        {"ad_id": "ad_13", "scope_id": "SEATTLE", "amount_usd": 60, "outcomes": 12, "numerator": 3, "denominator": 20},
    ]),
    rule("booking_option", name="Boston text", overlaps=["Bundle"], buys=[
        {"ad_id": "ad_12", "scope_id": "BOSTON", "amount_usd": 60, "outcomes": 8, "numerator": 1, "denominator": 20},
    ]),
    rule("booking_option", name="Bundle", buys=[
        {"ad_id": "ad_13", "scope_id": "SEATTLE", "amount_usd": 42, "outcomes": 10, "numerator": 1, "denominator": 12},
        {"ad_id": "ad_12", "scope_id": "BOSTON", "amount_usd": 58, "outcomes": 7, "numerator": 1, "denominator": 18},
    ]),
]


def signed_plan(seattle, boston):
    names = {"SEATTLE": seattle, "BOSTON": boston}
    return [
        replace(option, buys=tuple(replace(buy, scope_id=names[buy.scope_id]) for buy in option.buys))
        for option in SIGNED_PLAN
    ]


class AllocationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dataset = data.Dataset(config.Paths.dataset)

    def results(self, case_id, special=()):
        return performance.get_performance(self.dataset.case(case_id), rules.signed_values(special))

    def plan(self, case_id, special=(), creative=None, **changes):
        request = {**self.dataset.request(case_id), **changes}
        return allocation.allocate(request, self.results(case_id, special), special, creative)

    def amounts(self, plan):
        return {ad_id: float(amount) for (ad_id, _), amount in plan.amounts.items()}

    def reasons(self, plan):
        return {item.ad_id: item.reason for item in plan.excluded if item.reason != "placement is not eligible"}


class StandardMethodTest(AllocationTest):
    def test_worked_plans(self):
        with (self.dataset.folder / "sample_output.csv").open(encoding="utf-8", newline="") as source:
            expected_plans = list(csv.DictReader(source))
        self.assertEqual(len(expected_plans), 37)
        for row in expected_plans:
            plan = self.plan(row["case_id"])
            expected = {
                (item["ad_variant_id"], item["scope"]["scope_id"]): Fraction(str(item["allocation_usd"]))
                for item in json.loads(row["allocations_json"])
            }
            self.assertEqual(plan.amounts, expected, row["case_id"])
            self.assertEqual(plan.unallocated_usd, Fraction(row["unallocated_budget_usd"]), row["case_id"])

    def test_nothing_qualifies(self):
        case = self.dataset.case("case_49")
        strict = replace(case, request={**case.request, "secondary_limit_pct": "1"})
        plan = allocation.allocate(strict.request, performance.get_performance(strict))
        self.assertEqual(plan.amounts, {})
        self.assertEqual(plan.unallocated_usd, 150)
        self.assertEqual(set(self.reasons(plan).values()), {"misses the secondary limit"})

    def test_unprofitable_ads_get_nothing(self):
        plan = self.plan("case_12")
        self.assertTrue(plan.amounts)
        request = self.dataset.request("case_12")
        losing = [replace(row, primary_value=Fraction(-1)) for row in self.results("case_12")]
        self.assertEqual(allocation.allocate(request, losing).amounts, {})

    def test_batches_wait_for_a_decision(self):
        plan = self.plan("case_412")
        self.assertIn("combining", self.reasons(plan)["ad_146"])
        self.assertTrue(any("ad_146" in flag for flag in plan.flags))


class CreativeTest(AllocationTest):
    def check(self, black, white):
        [scope_id] = {row.scope_id for row in self.results("case_588") if row.can_be_funded}
        return self.plan("case_588", creative={("ad_218", scope_id): black, ("ad_219", scope_id): white})

    def test_cheaper_ad_loses_when_it_fails(self):
        self.assertIn("ad_219", self.amounts(self.plan("case_588")))
        self.assertEqual(set(self.amounts(self.check(black=True, white=False))), {"ad_218"})

    def test_unclear_is_not_funded(self):
        plan = self.check(black=None, white=False)
        self.assertEqual(plan.amounts, {})
        self.assertIn("unclear", self.reasons(plan)["ad_218"])

    def test_tie_is_flagged_and_repeatable(self):
        first, second = self.plan("case_75"), self.plan("case_75")
        self.assertEqual(first, second)
        self.assertTrue(any(flag.startswith("tie") for flag in first.flags))
        self.assertEqual(set(self.amounts(first)), {"ad_55"})  # 16.98% is further inside than 17.74%

    def test_creative_rule_settles_a_tie(self):
        [scope_id] = {row.scope_id for row in self.results("case_75") if row.can_be_funded}
        plan = self.plan("case_75", creative={("ad_54", scope_id): True, ("ad_55", scope_id): False})
        self.assertEqual(self.amounts(plan), {"ad_54": 130})
        self.assertEqual(plan.flags, [])


class SpecialRuleTest(AllocationTest):
    def test_minimum_outcomes(self):
        counts = [row.outcome.value for row in self.results("case_49") if row.ad_id == "ad_71" and row.can_be_funded]
        self.assertEqual(counts, [44])
        for minimum, allowed in ((43, True), (44, True), (45, False)):
            plan = self.plan("case_49", [rule("minimum_outcomes", count=minimum)])
            self.assertEqual("ad_71" not in self.reasons(plan), allowed, minimum)

    def shared_caps(self):
        ads = ["ad_135", "ad_136"]
        return [
            rule("shared_cap", ad_ids=ads, amount_usd=133, published_on="2026-09-29", effective_on="2026-09-29"),
            rule("shared_cap", ad_ids=ads, amount_usd=110, published_on="2026-10-05", effective_on="2026-10-05"),
        ]

    def test_shared_cap_uses_the_version_in_force(self):
        plan = self.plan("case_82", self.shared_caps())
        self.assertEqual(self.amounts(plan), {"ad_135": 72, "ad_136": 38})
        self.assertEqual(plan.unallocated_usd, 15)

    def test_shared_cap_not_yet_in_force(self):
        with self.assertRaises(RuleError):
            rules.shared_caps_in_force(self.shared_caps(), "2026-09-01")
        [cap] = rules.shared_caps_in_force(self.shared_caps(), "2026-10-01")
        self.assertEqual(cap.amount_usd, 133)

    def test_whole_block(self):
        plan = self.plan("case_63", [rule("whole_block")])
        self.assertEqual(self.amounts(plan), {"ad_28": 131})
        self.assertEqual(plan.unallocated_usd, 14)
        self.assertEqual({item["projected_outcomes"] for item in plan.projections.values()}, {15, 9})

    def test_block_that_does_not_fit_is_not_split(self):
        plan = self.plan("case_63", [rule("whole_block")], budget_usd="100")
        self.assertEqual(self.amounts(plan), {"ad_29": 62})

    def reservation(self, first, second):
        return [
            rule("reservation"),
            rule("signed_value", ad_id="ad_102", value_usd=first),
            rule("signed_value", ad_id="ad_101", value_usd=second),
        ]

    def test_reservation_with_the_best_profit(self):
        plan = self.plan("case_59", self.reservation(6.30, 9.20))
        self.assertEqual(self.amounts(plan), {"ad_101": 135})
        profits = {float(item["projected_net_value_usd"]) for item in plan.projections.values()}
        self.assertEqual(profits, {26.0, 46.65})

    def test_unprofitable_reservations_are_not_bought(self):
        plan = self.plan("case_59", self.reservation(1, 1))
        self.assertEqual(plan.amounts, {})
        self.assertEqual(plan.unallocated_usd, 135)

    def test_signed_value_is_required(self):
        with self.assertRaises(RuleError):
            self.plan("case_59", [rule("reservation"), rule("signed_value", ad_id="ad_101", value_usd=9)])
        with self.assertRaises(PlanError):
            self.plan("case_36")

    def test_signed_value_decides_which_product_leads(self):
        special = [
            rule("signed_value", ad_id="ad_09", value_usd=22),
            rule("signed_value", ad_id="ad_11", value_usd=25),
        ]
        rows = {row.ad_id: row for row in self.results("case_36", special) if row.can_be_funded}
        passing = [row for row in rows.values() if row.secondary.meets_limit]
        best = max(passing, key=lambda row: row.primary_value / Fraction(str(row.spend_usd)))
        self.assertEqual(self.plan("case_36", special).ranked[0][0], best.ad_id)

    def test_booking_options(self):
        """Same packages, but case_442 also limits every market to 12%."""
        both = self.plan("case_293", signed_plan("scope_291", "scope_292"))
        self.assertEqual(self.amounts(both), {"ad_13": 60, "ad_12": 60})

        special = [*signed_plan("scope_293", "scope_294"), rule("market_limit", limit_pct=12)]
        bundle = self.plan("case_442", special)
        self.assertEqual(self.amounts(bundle), {"ad_13": 42, "ad_12": 58})
        self.assertEqual(bundle.unallocated_usd, 20)

    def test_second_safety_limit(self):
        request = self.dataset.request("case_382")
        zero = rule("other_limit", metric="live_mode_misrouting_rate", operator="<=", limit_pct=0)
        for row in self.results("case_382"):
            if row.can_be_funded:
                dirty = row.other_rates[0].numerator != 0
                reason = allocation._exclusion(request, row, [zero], {})
                self.assertEqual(reason == "misses the limit on live_mode_misrouting_rate",
                                 dirty and allocation._exclusion(request, row, [], {}) is None)

    def test_worst_case_of_an_open_audit(self):
        """Two requests that differ in one audited misroute: 2% passes the limit, 3% does not."""
        for case_id, counted, funded in (("case_642", 0, "ad_191"), ("case_643", 1, "ad_107")):
            worst = rule("worst_case", ad_id="ad_191", counted=counted, unresolved=2, total=100)
            self.assertEqual(self.amounts(self.plan(case_id, [worst])), {funded: 140})
            self.assertEqual(self.amounts(self.plan(case_id)), {"ad_107": 140})  # pending without the rule
        with self.assertRaises(RuleError):
            self.plan("case_642", [rule("worst_case", ad_id="ad_191", counted=0, unresolved=2, total=98)])

    def test_rules_that_cannot_be_combined(self):
        with self.assertRaises(RuleError):
            self.plan("case_63", [rule("whole_block"), rule("reservation")])


class RuleFormTest(unittest.TestCase):
    def test_invalid_forms_are_rejected(self):
        source = {"quote": "text", "source_id": "case"}
        dates = {"published_on": "2026-01-01", "effective_on": "2026-01-01"}
        invalid = [
            {"kind": "something_else", **source},
            {"kind": "whole_block", "quote": " ", "source_id": "case"},
            {"kind": "whole_block", "source_id": "case"},
            {"kind": "minimum_outcomes", "count": 2.5, **source},
            {"kind": "minimum_outcomes", "count": -1, **source},
            {"kind": "minimum_outcomes", "count": 9, "extra": 1, **source},
            {"kind": "signed_value", "ad_id": "ad_1", "value_usd": "a lot", **source},
            {"kind": "shared_cap", "ad_ids": ["ad_1"], "amount_usd": 5, **dates, **source},
            {"kind": "shared_cap", "ad_ids": ["ad_1", "ad_2"], "amount_usd": 5, **dates, **source, "effective_on": "soon"},
            {"kind": "other_limit", "metric": "m", "operator": "<", "limit_pct": 1, **source},
            {"kind": "booking_option", "name": "empty", "buys": [], **source},
        ]
        for raw in invalid:
            with self.subTest(raw=raw), self.assertRaises(RuleError):
                rules.parse_rule(raw)

    def test_conflicting_signed_values(self):
        with self.assertRaises(RuleError):
            rules.signed_values([rule("signed_value", ad_id="ad_1", value_usd=value) for value in (1, 2)])


class SafetyCheckTest(AllocationTest):
    def test_broken_plans_are_refused(self):
        case_id = "case_01"
        request = self.dataset.request(case_id)
        results = self.results(case_id)
        good = allocation.allocate(request, results)
        (placement, amount), *_ = good.amounts.items()
        other = next(key for key in good.amounts if key != placement)

        def moved(target, extra):
            amounts = {**good.amounts, target: good.amounts.get(target, Fraction(0)) + extra}
            return replace(good, amounts=amounts, unallocated_usd=good.unallocated_usd - extra)

        broken = {
            "does not add up": replace(good, unallocated_usd=good.unallocated_usd + 1),
            "over the budget": moved(placement, Fraction(1000)),
            "over a cap": moved(placement, good.unallocated_usd),
            "unknown placement": moved(("ad_99", placement[1]), Fraction(1)),
            "part of a cent": moved(other, Fraction(-1, 1000)),
            "negative": moved(placement, -amount - 1),
        }
        allocation.check_plan(good, request, results)
        for name, plan in broken.items():
            with self.subTest(name), self.assertRaises(PlanError):
                allocation.check_plan(plan, request, results)

    def test_shared_cap_is_checked(self):
        ads = ("ad_135", "ad_136")
        plan = self.plan("case_82")
        cap = rule("shared_cap", ad_ids=ads, amount_usd=110, published_on="2026-10-05", effective_on="2026-10-05")
        with self.assertRaisesRegex(PlanError, "shared cap"):
            allocation.check_plan(plan, self.dataset.request("case_82"), self.results("case_82"), [cap])


if __name__ == "__main__":
    unittest.main()
