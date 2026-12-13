"""Rule-family tests on synthetic records.  Run:  python -m unittest discover -s code/tests"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent import comparisons, creative, solvers, textrules  # noqa: E402
from agent.data import Case, Pair, Store  # noqa: E402


def request(question="Where should the money go?", **over):
    base = {"case_id": "case_t", "campaign_id": "c", "as_of": "2026-03-10", "budget_usd": "100", "question": question,
            "objective": "cost_per_outcome", "success_event": "order", "secondary_metric": "return_rate",
            "secondary_operator": "<=", "secondary_limit_pct": "10", "outcome_value_usd": "", "incentive_cost_usd": ""}
    return {**base, **{k: str(v) for k, v in over.items()}}


def pair(ad, spend=50.0, outcomes=10, rate=(1, 20), scope="s1", scope_cap=None, cap=None, capacity=None, **over):
    status = "confirmed" if outcomes is not None else "pending"
    note = None if cap is None and capacity is None else {"max_spend_usd": cap, "remaining_capacity": capacity,
                                                         "limit_id": "l", "reason": "cleared up to $"}
    p = Pair(ad_id=ad, scope={"scope_id": scope, "max_spend_usd": scope_cap, "eligible": 1, "region": "R",
                              "audience": "A", "channel": "feed"},
             spend=spend, outcomes=outcomes, outcome_status=status, cap=note,
             numerator=rate[0] if rate else None, denominator=rate[1] if rate else None,
             secondary_status="confirmed" if rate else "pending")
    for key, value in over.items():
        setattr(p, key, value)
    return p


class FakeStore:
    ads = {name: {"ad_copy": "Plain copy"} for name in ("ad_1", "ad_2", "ad_3")}
    secondary: dict = {}


def solve(pairs, req=None, gates=None):
    req = req or request()
    case = Case(request=req, spec=textrules.parse_request(req), scopes=[p.scope for p in pairs], pairs=pairs,
                all_pairs=pairs)
    decision = solvers.solve(FakeStore(), case, gates or {})
    return {p.ad_id: usd for p, usd in decision.allocations}, decision, case


class Greedy(unittest.TestCase):
    def test_cheapest_passing_first_then_next_within_caps(self):
        got, decision, _ = solve([pair("ad_1", outcomes=10, cap=60), pair("ad_2", outcomes=5, cap=30)])
        self.assertEqual(got, {"ad_1": 60, "ad_2": 30})
        self.assertEqual(decision.unallocated, 10)

    def test_pending_and_missed_limits_are_not_funded_but_boundary_passes(self):
        got, _, _ = solve([pair("ad_1", outcomes=50, rate=None), pair("ad_2", outcomes=40, rate=(3, 20)),
                           pair("ad_3", outcomes=5, rate=(2, 20))])
        self.assertEqual(got, {"ad_3": 100})

    def test_lower_bound_operator(self):
        req = request(secondary_operator=">=", secondary_limit_pct=50)
        got, _, _ = solve([pair("ad_1", rate=(9, 20)), pair("ad_2", rate=(10, 20))], req)
        self.assertEqual(got, {"ad_2": 100})

    def test_zero_capacity_zero_scope_cap_and_zero_outcomes(self):
        got, decision, _ = solve([pair("ad_1", capacity=0, cap=50), pair("ad_2", scope="s2", scope_cap=0),
                                  pair("ad_3", outcomes=0)])
        self.assertEqual((got, decision.unallocated), ({}, 100))

    def test_scope_cap_is_shared_by_ads_in_that_scope(self):
        got, _, _ = solve([pair("ad_1", outcomes=10, scope_cap=70), pair("ad_2", outcomes=5, scope_cap=70)])
        self.assertEqual(got, {"ad_1": 70})

    def test_max_outcomes_and_net_value_objectives(self):
        items = [pair("ad_1", spend=20, outcomes=8, cap=40), pair("ad_2", spend=90, outcomes=12, cap=40)]
        got, _, _ = solve(items, request(objective="max_confirmed_outcomes"))
        self.assertEqual(list(got)[0], "ad_2")
        got, _, _ = solve(items, request(objective="net_value", outcome_value_usd=9, incentive_cost_usd=2))
        self.assertEqual(got, {"ad_1": 40})  # ad_2 loses money: 12 x 7 < 90

    def test_minimum_outcomes(self):
        req = request("Require at least 8 confirmed outcomes before funding an unproven option.")
        got, _, _ = solve([pair("ad_1", spend=10, outcomes=7), pair("ad_2", outcomes=8)], req)
        self.assertEqual(got, {"ad_2": 100})

    def test_failed_creative_gate_blocks_funding(self):
        got, _, _ = solve([pair("ad_1", outcomes=20), pair("ad_2")], gates={("ad_1", "s1"): {"passes": False}})
        self.assertEqual(got, {"ad_2": 100})


class RequestRules(unittest.TestCase):
    def test_shared_cap_uses_latest_effective_value_only(self):
        req = request("The shared cap covers ad_1 and ad_2 together. The shared cap published and effective on "
                      "2026-03-01 was $90. The shared cap published and effective on 2026-03-09 is $70. The shared "
                      "cap published and effective on 2026-03-20 is $500.")
        got, _, _ = solve([pair("ad_1", outcomes=10, cap=40), pair("ad_2", outcomes=5)], req)
        self.assertEqual(got, {"ad_1": 40, "ad_2": 30})

    def test_signed_values_after_cutoff_are_ignored(self):
        req = request("The signed contribution terms published and effective on 2026-03-20 are $22 per qualifying "
                      "unit for ad_1 and $25 for ad_2. ")
        self.assertNotIn("ad_values", textrules.parse_request(req))

    def test_block_takes_one_quote_with_most_projected_outcomes(self):
        req = request("Book at most one complete block at its signed amount.", budget_usd=120,
                      objective="max_confirmed_outcomes")
        quote = lambda usd: {"max_spend_usd": usd, "limit_id": "q", "reason": "Signed indivisible booking"}
        got, decision, _ = solve([pair("ad_1", spend=50, outcomes=10, quote=quote(120)),
                                  pair("ad_2", spend=50, outcomes=14, quote=quote(80))], req)
        self.assertEqual(got, {"ad_1": 120})  # 24 projected beats 22
        self.assertEqual(decision.projections[("ad_1", "s1")]["projected"], 24)

    def test_full_budget_reservation_needs_positive_net(self):
        req = request("The reservations are full-budget alternatives.", incentive_cost_usd=3, budget_usd=100,
                      objective="net_value")
        terms = {"max_spend_usd": 100, "limit_id": "f",
                 "reason": "Signed account finance terms. Contribution is $8 per qualifying order"}
        got, decision, _ = solve([pair("ad_1", spend=50, outcomes=9, finance=terms)], req)
        self.assertEqual((got, decision.unallocated), ({}, 100))  # 18 x 5 - 100 < 0

    def test_bundle_picks_most_orders_within_limit(self):
        req = request(
            "Choose from these fixed booking options. Seattle video: spend $60 on ad_1 in Seattle for 12 qualifying "
            "orders from 20 installs with 3 uninstalls. Boston text: spend $60 on ad_2 in Boston for 8 qualifying "
            "orders from 20 installs with 1 uninstall.", budget_usd=120)
        a = pair("ad_1", scope="s1", scope_cap=200)
        b = pair("ad_2", scope="s2", scope_cap=200)
        a.scope["region"], b.scope["region"] = "Seattle", "Boston"
        got, _, _ = solve([a, b], req)
        self.assertEqual(got, {"ad_1": 60, "ad_2": 60})  # combined 4/40 = 10%, on the boundary

    def test_unresolved_checks_are_counted_as_failures(self):
        req = request("Use the fixed 100-checkout cohort: 98 have been adjudicated and two are unresolved. The audit "
                      "records 0 misroutes among adjudicated checkouts.", secondary_limit_pct=2)
        got, decision, _ = solve([pair("ad_1", rate=None)], req)
        self.assertEqual(got, {"ad_1": 100})
        self.assertEqual((decision.worst_case["worst"], decision.worst_case["tolerated"]), (2.0, 2))

    def test_test_floor_wordings(self):
        for text, per_arm, setup in (("at least $24 of media per arm.", 24, 0),
                                     ("at least $27 of media per arm plus a one-time $6 setup fee.", 27, 6),
                                     ("an experiment at $25 of media for each arm.", 25, 0),
                                     ("against the $30-per-arm minimum.", 30, 0)):
            self.assertEqual(textrules.parse_request(request(text))["test_floor"], {"per_arm": per_arm, "setup": setup})


class AccountNotes(unittest.TestCase):
    def test_note_kinds(self):
        self.assertEqual(textrules.limit_kind("Next booking proposal for April."), "future")
        self.assertEqual(textrules.limit_kind("Signed indivisible booking for the Boston video."), "block_quote")
        self.assertEqual(textrules.limit_kind("Signed account finance terms for this slot."), "finance")
        self.assertEqual(textrules.limit_kind("Keep the pickup-time selector visible."), "requirement")

    def test_signed_test_slot_timing(self):
        note = {"limit_id": "l", "reason": "London talent clearance. The slot begins 2026-03-10. Media is $23 per arm "
                "with no setup charge. The slot takes 19 unique eligible people per arm, with 24 available per arm and "
                "room to assign 21 per arm each day. Allow two days"}
        p = pair("ad_1", offers=[note])
        _, _, case = solve([p])
        option = comparisons._offer_options(case, p)[0]
        self.assertEqual((option["cost"], option["result_date"]), (46, "2026-03-13"))


class CreativeRules(unittest.TestCase):
    def test_request_rule_and_crop_approval(self):
        full = textrules.parse_request(request("The storefront image must run in full because production is locked."))
        self.assertTrue(full["full_image_only"] and full["request_condition"])
        case = Case(request=request(), spec={}, scopes=[], pairs=[], all_pairs=[])
        note = "the only cleared render of the photo is the top 76% of its height"
        self.assertEqual(creative.approved_crop(case, note), 76)
        case.spec = {"full_image_only": True}
        self.assertIsNone(creative.approved_crop(case, note))

    def test_gate_reply_needs_one_verdict_per_ad(self):
        good = {"candidates": [{"ad_id": "ad_1", "passes": True}, {"ad_2": "ad_2", "passes": False}]}
        self.assertEqual(set(creative._verdicts(good, {"ad_1", "ad_2"})), {"ad_1", "ad_2"})
        self.assertIsNone(creative._verdicts({"candidates": good["candidates"][:1]}, {"ad_1", "ad_2"}))


class Temporal(unittest.TestCase):
    def test_later_and_unsettled_definitions_are_ignored(self):
        store = object.__new__(Store)
        row = lambda rid, when, count, definition="": {"report_id": rid, "reported_on": when, "count": count,
                                                       "event": "order", "measurement_definition": definition}
        store.outcomes = {"d": [row("r1", "2026-03-01", 5), row("r2", "2026-03-05", 7),
                                row("r3", "2026-03-06", 99, "Operational dashboard"), row("r4", "2026-03-20", 50)]}
        self.assertEqual(store.outcome("d", "order", "2026-03-10")["count"], 7)


if __name__ == "__main__":
    unittest.main()
