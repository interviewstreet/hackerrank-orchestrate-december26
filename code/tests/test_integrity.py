"""Fail-closed behaviour, trace completeness, evidence isolation and the creative quality rules. No model calls."""
from __future__ import annotations

import copy
import json
import random
import sys
import unittest
from pathlib import Path
from unittest import mock

CODE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(CODE), str(CODE / "evaluation")]

import independent  # noqa: E402
from agent import integrity, pipeline, quality, textrules  # noqa: E402
from agent.data import Store, read_requests  # noqa: E402
from agent.llm import LLM  # noqa: E402

STORE, LLM_OFF = Store(), LLM(enabled=False)
REQUESTS = read_requests()


def plain() -> dict:
    """A request with no special rule whose allocation spends money."""
    for request in REQUESTS:
        report = integrity.assess(request)
        if report.ok and not report.constraints and request["objective"] == "cost_per_outcome":
            row, trace = pipeline.run_case(STORE, LLM_OFF, request)
            if row["allocations_json"] != "[]" and not any(s["step"] == "creative_gate" for s in trace["steps"]):
                return request
    raise AssertionError("no plain request found")


BASE = plain()


def add(sentence: str, **fields) -> dict:
    return {**BASE, "question": f"{BASE['question']} {sentence}", **fields}


def run(request: dict, store: Store = STORE) -> tuple[dict, dict]:
    return pipeline.run_case(store, LLM_OFF, request)


class Abstention(unittest.TestCase):
    def assert_stopped(self, request: dict, status: str | None = None) -> None:
        row, trace = run(request)
        self.assertTrue(trace.get("abstained"), request["question"][-90:])
        self.assertEqual(row["allocations_json"], "[]")
        self.assertEqual(row["comparisons_json"], "[]")
        self.assertIn("Manual review required", row["rationale"])
        self.assertEqual(float(row["unallocated_budget_usd"]), float(request["budget_usd"]))
        if status:
            self.assertEqual(trace["steps"][1]["status"], status)

    def test_unfamiliar_conditions(self):
        for sentence in ("Spend nothing in the second market.", "Every funded ad must get at least $20.",
                         "Please split the money evenly.", "Hold back ten dollars for later.",
                         "The engagement rate must be at least 2%.", "No ad may take more than half of it.",
                         "Leave the video ads out."):
            with self.subTest(sentence):
                self.assert_stopped(add(sentence))

    def test_paraphrase_of_a_known_rule_is_not_silently_dropped(self):
        for sentence in ("An ad needs five or more verified results before any money goes to it.",
                         "Together ad_01 and ad_02 may receive $40 at most."):
            with self.subTest(sentence):
                self.assert_stopped(add(sentence))

    def test_contradicting_limit_and_operator(self):
        limit = float(BASE["secondary_limit_pct"])
        self.assert_stopped(add(f"The audited rate must be at least {limit}%."), "conflicting")
        self.assert_stopped(add(f"The signed plan uses the account-wide {limit + 3}% rate for rollout approval."),
                            "conflicting")

    def test_contradicting_budget(self):
        self.assert_stopped(add(f"The client has ${int(float(BASE['budget_usd'])) + 50} left."), "conflicting")

    def test_missing_unit(self):
        self.assert_stopped(add("Keep the spend limit to 40 in the first market."), "ambiguous")

    def test_bad_fields(self):
        for field, value in (("secondary_operator", "<"), ("objective", "reach"), ("budget_usd", "lots"),
                             ("secondary_limit_pct", ""), ("as_of", "soon")):
            with self.subTest(field):
                report = integrity.assess({**BASE, field: value})
                self.assertEqual(report.status, "failed")

    def test_corrupted_parser_output(self):
        request = next(r for r in REQUESTS if "shared_cap" in textrules.parse_request(r))
        real = textrules.parse_request

        def lossy(row):
            spec = real(row)
            spec.pop("shared_cap", None)
            return spec

        with mock.patch.object(textrules, "parse_request", lossy):
            self.assert_stopped(request, "failed")
        with mock.patch.object(textrules, "parse_request", mock.Mock(side_effect=AttributeError("x"))):
            self.assert_stopped(request, "failed")

    def test_supplied_requests_are_read_completely(self):
        stopped = [r["case_id"] for r in REQUESTS if not integrity.assess(r).ok]
        self.assertEqual(stopped, [])


class Isolation(unittest.TestCase):
    """Rows the request may not use must not move the decision."""

    def money(self, store: Store, request: dict = BASE) -> list:
        return json.loads(run(request, store)[0]["allocations_json"])

    def scope_ids(self, eligible: bool) -> list[str]:
        return [s["scope_id"] for s in STORE.scopes[BASE["case_id"]] if bool(s["eligible"]) == eligible]

    def test_future_rows_are_ignored(self):
        store = copy.copy(STORE)
        store.by_scope = dict(STORE.by_scope)
        for scope in self.scope_ids(True):
            store.by_scope[scope] = STORE.by_scope.get(scope, []) + [
                {**d, "delivery_id": d["delivery_id"] + "-later", "delivery_date": "9999-01-01", "spend_usd": 0.01}
                for d in STORE.by_scope.get(scope, [])]
        self.assertEqual(self.money(store), self.money(STORE))

    def test_ineligible_scope_cannot_be_funded(self):
        row, trace = run(BASE)
        records = next(s for s in trace["steps"] if s["step"] == "decision_records")["placements"]
        blocked = set(self.scope_ids(False))
        self.assertTrue(all(r["allocation_usd"] == 0 for r in records if r["scope_id"] in blocked))
        self.assertTrue(all(a["scope"]["scope_id"] not in blocked for a in json.loads(row["allocations_json"])))

    def test_input_order(self):
        store = copy.copy(STORE)
        shuffle = random.Random(7)
        store.by_scope = {k: shuffle.sample(v, len(v)) for k, v in STORE.by_scope.items()}
        store.scopes = {k: shuffle.sample(v, len(v)) for k, v in STORE.scopes.items()}
        self.assertEqual(self.money(store), self.money(STORE))

    def test_budget_perturbation_never_overspends(self):
        for factor in (0.1, 0.5, 1.5, 4.0):
            budget = round(float(BASE["budget_usd"]) * factor, 2)
            request = {**BASE, "budget_usd": str(budget)}
            if integrity.assess(request).ok:
                self.assertLessEqual(sum(a["allocation_usd"] for a in self.money(STORE, request)), budget + 0.01)

    def test_missing_outcomes_leave_money_unspent(self):
        store = copy.copy(STORE)
        store.outcomes = {}
        self.assertEqual(self.money(store), [])


class Traces(unittest.TestCase):
    def test_every_decision_is_explained(self):
        row, trace = run(BASE)
        steps = {s["step"]: s for s in trace["steps"]}
        for name in ("request", "constraint_integrity", "optimization", "evidence", "decision_records",
                     "execution_path", "claim_provenance", "completeness"):
            self.assertIn(name, steps)
        self.assertEqual(steps["request"]["as_of"], BASE["as_of"])
        funded = {(a["ad_variant_id"], a["scope"]["scope_id"]) for a in json.loads(row["allocations_json"])}
        placed = steps["decision_records"]["placements"]
        self.assertEqual(funded, {(p["ad_id"], p["scope_id"]) for p in placed if p["status"] == "funded"})
        for record in placed:
            self.assertTrue(record["reason"])
            self.assertTrue(record["eligibility"])
            if record["status"] == "funded":
                self.assertTrue(all(c["passed"] for c in record["eligibility"]), record)
                self.assertTrue(record["evidence_refs"])

    def test_independent_verifier_accepts_and_rejects(self):
        row, _ = run(BASE)
        raw = independent.Raw()
        self.assertEqual(independent.check_case(raw, BASE, row), [])
        allocations = json.loads(row["allocations_json"])
        allocations[0]["allocation_usd"] += 100000
        broken = {**row, "allocations_json": json.dumps(allocations)}
        self.assertIn("over_budget", [f["code"] for f in independent.check_case(raw, BASE, broken)])


class CreativeQuality(unittest.TestCase):
    CAPTION = "Check your phone today. Get an estimate in the app."

    def faults(self, change, element="Caption", button="Shop Now", condition=""):
        return quality.faults({"element": element, "proposed_change": change}, self.CAPTION, button, condition)

    def test_rejects_weak_edits(self):
        for change, element in (("Add an emoji to the caption.", "Caption"),
                                ("Change the opening line to include a different instruction.", "opening line"),
                                ("Change the caption to 'Check your phone today.'", "Caption"),
                                ("Change the button text to 'Shop Now'.", "Button"),
                                ("Update the subtitle if necessary, or keep it.", "subtitle")):
            with self.subTest(change):
                self.assertTrue(self.faults(change, element))

    def test_signed_condition_wins(self):
        condition = "Use a single cup. Two served drinks or any matcha hero are outside the placement."
        self.assertTrue(self.faults("Show the matcha drink beside the oolong.", "image", condition=condition))
        condition = "The placement requires a legible Salted Caramel wrapper in the opening second."
        self.assertTrue(self.faults("Show the Affogato wrapper in the opening second.", "opening shot",
                                    condition=condition))

    def test_accepts_a_concrete_edit(self):
        self.assertEqual(self.faults("Change the caption to 'Get your estimate before you upgrade.'"), [])


if __name__ == "__main__":
    unittest.main()
