"""The coverage ledger and the targeted second reading. The model is replaced by fixed answers."""
import sys
import unittest
from pathlib import Path

CODE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CODE))
sys.path.insert(0, str(CODE / "evaluation"))

from agent import integrity  # noqa: E402
from agent.data import read_requests  # noqa: E402
from audit_traces import ledger_problems  # noqa: E402

REQUESTS = read_requests()
PLAIN = next(r for r in REQUESTS
             if (report := integrity.assess(r)).ok and not report.constraints and report.spec["family"] == "greedy"
             and r["secondary_operator"] == "<=" and not integrity._restatements(r, r["question"])[1])
BUDGET, LIMIT = float(PLAIN["budget_usd"]), float(PLAIN["secondary_limit_pct"])


def request(extra: str) -> dict:
    return {**PLAIN, "question": f"{PLAIN['question']} {extra}"}


def reading(**probabilities):
    calls: list = []

    def resolve(row, items):
        calls.extend(items)
        return [dict(probabilities) for _ in items]

    resolve.calls = calls
    return resolve


class Ledger(unittest.TestCase):
    def test_every_supplied_word_is_accounted_for(self):
        for row in REQUESTS:
            report = integrity.assess(row)
            self.assertEqual(ledger_problems(row, report.record(), not report.ok), [], row["case_id"])

    def test_a_mixed_sentence_is_split(self):
        report = integrity.assess(request("The office moved last week, so keep spend off video."))
        kinds = {e.text: e.kind for e in report.ledger}
        self.assertEqual(kinds["The office moved last week,"], "context")
        self.assertNotEqual(kinds["so keep spend off video."], "context")
        self.assertFalse(report.ok)

    def test_unresolved_stops_without_a_reading(self):
        self.assertFalse(integrity.assess(request("It might be wise to move money toward social.")).ok)


class Resolver(unittest.TestCase):
    UNTYPED = "We could grab lunch sometime."

    def test_requirement_stops(self):
        self.assertEqual(integrity.assess(request(self.UNTYPED), reading(requirement=0.9, idea=0.1)).status, "ambiguous")

    def test_doubt_stops(self):
        self.assertFalse(integrity.assess(request(self.UNTYPED), reading(requirement=0.3, idea=0.7)).ok)

    def test_suggestion_is_noted_not_applied(self):
        report = integrity.assess(request(self.UNTYPED), reading(requirement=0.05, idea=0.9))
        self.assertTrue(report.ok)
        self.assertEqual(report.preferences, [self.UNTYPED])

    def test_background_is_accepted(self):
        self.assertTrue(integrity.assess(request("I finished reading the channel report."),
                                         reading(requirement=0.0, background=1.0)).ok)

    def test_no_reply_stops(self):
        report = integrity.assess(request(self.UNTYPED), lambda row, items: [None for _ in items])
        self.assertIn("second_reading_unavailable", {i.code for i in report.issues})

    def test_a_reading_cannot_dismiss_a_potentially_binding_clause(self):
        resolve = reading(requirement=0.0, background=1.0)
        for text in ("It might be wise to move money toward social.", "Perhaps we could focus on the new line?",
                     "If the bounce rate climbs, pause the buy."):
            self.assertFalse(integrity.assess(request(text), resolve).ok, text)
        self.assertEqual(resolve.calls, [])

    def test_escalation_can_only_add_a_stop(self):
        text = "Our legal team finished its review."
        self.assertTrue(integrity.assess(request(text), reading(requirement=0.9), escalate=False).ok)
        self.assertFalse(integrity.assess(request(text), reading(requirement=0.9), escalate=True).ok)

    def test_explicit_constraints_never_reach_the_model(self):
        for text in ("Spend no more than ten euros on video.", "Static banners are prohibited.",
                     "Never place ads on social."):
            resolve = reading(requirement=0.0, background=1.0)
            self.assertFalse(integrity.assess(request(text), resolve).ok, text)
            self.assertEqual(resolve.calls, [], text)

    def test_supplied_requests_need_no_reading(self):
        resolve = reading(requirement=1.0)
        self.assertTrue(all(integrity.assess(r, resolve).ok for r in REQUESTS))
        self.assertEqual(resolve.calls, [])


class Restatement(unittest.TestCase):
    TEXT = f"As we noted, the total budget is set at ${BUDGET:g}."

    def test_a_matching_figure_needs_no_reading(self):
        resolve = reading(requirement=1.0)
        self.assertTrue(integrity.assess(request(self.TEXT), resolve).ok)
        self.assertEqual(resolve.calls, [])

    def test_a_pause_rule_is_not_a_repeat_of_the_limit(self):
        text = f"The campaign should be paused if the secondary rate exceeds {LIMIT:g}%."
        report = integrity.assess(request(text))
        self.assertFalse(report.ok)
        self.assertIn("conditional_rule", {e.requirement for e in report.ledger})

    def test_a_different_figure_conflicts_whatever_the_model_says(self):
        resolve = reading(repeats=1.0)
        report = integrity.assess(request(f"As we noted, the total budget is set at ${BUDGET + 1:g}."), resolve)
        self.assertEqual(report.status, "conflicting")
        self.assertEqual(resolve.calls, [])

    def test_stricter_wording_is_not_a_repeat(self):
        resolve = reading(repeats=1.0)
        self.assertFalse(integrity.assess(request(f"Keep the guardrail rate strictly below {LIMIT:g}%."), resolve).ok)
        self.assertEqual(resolve.calls, [])


if __name__ == "__main__":
    unittest.main()
