"""Metamorphic relations of the solvers over every scored request. Needs only the dataset.

Clearance verdicts are left empty, so these hold for the solvers independently of any model.
"""
from __future__ import annotations

import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agent import solvers  # noqa: E402
from agent.data import Store, build_case, read_requests  # noqa: E402
from agent.llm import LLM  # noqa: E402
from agent.pipeline import run_case  # noqa: E402


def funded(decision) -> dict:
    return {solvers.key(p): round(usd, 2) for p, usd in decision.allocations}


class Metamorphic(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.store = Store()
        cls.cases = [build_case(cls.store, r) for r in read_requests()]

    def solve(self, case):
        return solvers.solve(self.store, copy.deepcopy(case), {})

    def test_spend_respects_budget_and_caps(self):
        for case in self.cases:
            decision, by_scope = self.solve(case), {}
            for pair, usd in decision.allocations:
                self.assertNotIn(solvers.key(pair), decision.excluded)
                by_scope[pair.scope_id] = by_scope.get(pair.scope_id, 0) + usd
                cap = pair.scope["max_spend_usd"]
                if cap is not None:
                    self.assertLessEqual(by_scope[pair.scope_id], cap + 0.005, case.request["case_id"])
            self.assertLessEqual(sum(by_scope.values()), float(case.request["budget_usd"]) + 0.005)

    def test_input_order_does_not_matter(self):
        for case in self.cases:
            turned = copy.copy(case)
            turned.pairs = list(reversed(case.pairs))
            self.assertEqual(funded(self.solve(case)), funded(self.solve(turned)), case.request["case_id"])

    def test_an_ineligible_ad_changes_nothing(self):
        for case in self.cases:
            if not case.pairs or case.spec["family"] == "bundle":
                continue
            extra = copy.deepcopy(case.pairs[0])
            extra.scope, extra.outcomes = {**extra.scope, "scope_id": "scope_000"}, 0  # no qualifying outcomes
            added = copy.copy(case)
            added.pairs = case.pairs + [extra]
            self.assertEqual(funded(self.solve(case)), funded(self.solve(added)), case.request["case_id"])

    def test_records_after_the_cutoff_change_nothing(self):
        for case in self.cases[::10]:
            later = copy.copy(self.store)
            later.by_scope = {k: v + [{**d, "delivery_id": d["delivery_id"] + "-later", "delivery_date": "9999-01-01",
                                       "spend_usd": 1e6} for d in v] for k, v in self.store.by_scope.items()}
            again = build_case(later, case.request)
            self.assertEqual([(p.ad_id, p.spend, p.outcomes) for p in case.pairs],
                             [(p.ad_id, p.spend, p.outcomes) for p in again.pairs], case.request["case_id"])

    def test_more_budget_never_funds_less(self):
        for case in self.cases:
            richer = copy.copy(case)
            richer.request = {**case.request, "budget_usd": str(float(case.request["budget_usd"]) * 1.25)}
            self.assertGreaterEqual(sum(funded(self.solve(richer)).values()) + 0.005,
                                    sum(funded(self.solve(case)).values()), case.request["case_id"])

    def plain(self):
        """Greedy cost-per-outcome requests with no special booking rule."""
        return [c for c in self.cases if c.spec["family"] not in ("block", "full_budget_net", "bundle")
                and c.request["objective"] not in ("net_value", "max_confirmed_outcomes")
                and not c.spec.get("shared_cap") and not c.spec.get("worst_case")]

    def test_solving_and_building_twice_agree(self):
        for case in self.cases:
            again = build_case(self.store, case.request)
            self.assertEqual(funded(self.solve(case)), funded(self.solve(again)), case.request["case_id"])

    def test_no_budget_funds_nothing(self):
        for case in self.cases:
            broke = copy.copy(case)
            broke.request = {**case.request, "budget_usd": "0"}
            self.assertEqual(funded(self.solve(broke)), {}, case.request["case_id"])

    def test_reports_and_notes_after_the_cutoff_change_nothing(self):
        def later(rows):
            return {k: v + [{**r, "reported_on": "9999-01-01", "count": 10**6, "numerator": 0, "max_spend_usd": 0,
                             "effective_on": "9999-01-01"} for r in v] for k, v in rows.items()}

        store = copy.copy(self.store)
        store.outcomes, store.secondary = later(self.store.outcomes), later(self.store.secondary)
        store.limits = later(self.store.limits)
        for case in self.cases[::5]:
            again = build_case(store, case.request)
            self.assertEqual(funded(self.solve(case)), funded(solvers.solve(store, again, {})), case.request["case_id"])

    def test_a_looser_secondary_limit_excludes_no_more(self):
        for case in self.cases:
            looser = copy.copy(case)
            step = 1 if case.request["secondary_operator"] == "<=" else -1
            looser.request = {**case.request,
                              "secondary_limit_pct": str(float(case.request["secondary_limit_pct"]) + 5 * step)}
            self.assertLessEqual(set(self.solve(looser).excluded), set(self.solve(case).excluded),
                                 case.request["case_id"])

    def test_dropping_or_worsening_an_unfunded_ad_changes_nothing(self):
        for case in self.plain():
            base = funded(self.solve(case))
            without = copy.copy(case)
            without.pairs = [p for p in case.pairs if solvers.key(p) in base]
            self.assertEqual(funded(self.solve(without)), base, case.request["case_id"])
            worse = copy.copy(case)
            worse.pairs = [copy.copy(p) for p in case.pairs]
            for pair in worse.pairs:
                if solvers.key(pair) not in base:
                    pair.spend *= 3
            self.assertEqual(funded(self.solve(worse)), base, case.request["case_id"])

    def test_a_funded_ad_that_misses_the_limit_is_dropped(self):
        for case in self.plain():
            base = funded(self.solve(case))
            if not base:
                continue
            target = next(iter(base))
            failing = copy.copy(case)
            failing.pairs = [copy.copy(p) for p in case.pairs]
            for pair in failing.pairs:
                if solvers.key(pair) == target:
                    pair.numerator = pair.denominator if case.request["secondary_operator"] == "<=" else 0
            self.assertNotIn(target, funded(self.solve(failing)), case.request["case_id"])

    def test_the_whole_run_is_reproducible_offline(self):
        llm = LLM(enabled=False)
        for case in self.cases[::50]:
            first, _ = run_case(self.store, llm, case.request)
            second, _ = run_case(self.store, llm, case.request)
            self.assertEqual(first, second, case.request["case_id"])


if __name__ == "__main__":
    unittest.main()
