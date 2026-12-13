"""Typed requirements: what is read, and separately whether it is enforced."""
import sys
import unittest
from pathlib import Path

CODE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CODE))

from agent import compiler  # noqa: E402

ROW = {"budget_usd": "200", "secondary_limit_pct": "10", "secondary_operator": "<=",
       "secondary_metric": "checkout_failure_rate", "question": ""}


def compiled(text: str, **row) -> compiler.Requirement:
    whole = {**ROW, **row}
    return compiler.compile_clause(text, text, whole, compiler.act_of(text, text))


class Types(unittest.TestCase):
    def test_standard_instructions_pass_in_any_wording(self):
        for text, kind in (("Tally each paid and dispatched parcel once per household.", None),
                           ("Count one settled booking per eligible company.", "metric_definition"),
                           ("Summarise what the earlier trial showed.", "reporting"),
                           ("Which option deserves the money?", "objective"),
                           ("Fund the eligible rollout first.", "allocation"),
                           ("Keep the approved caption and button unchanged.", "allocation"),
                           ("Leave the money unspent if neither qualifies.", "allocation")):
            found = compiled(text)
            if kind:
                self.assertIn(found.enforcement, compiler.PROCEED, text)
                self.assertEqual(found.type, kind, text)

    def test_restrictions_are_never_enforced_silently(self):
        for text in ("Count only orders from new customers.", "Report the results but exclude video.",
                     "Fund the eligible rollout on weekends only.", "Put the money into video.",
                     "Keep the checkout failure rate at or below 10% in Texas.",
                     "Keep the refund rate at or below 10%.", "Verify the tracking pixel on the confirmation page.",
                     "Pause the buy if the checkout failure rate passes 10%.",
                     "Could we try to shift toward mobile?"):
            self.assertIn(compiled(text).enforcement, compiler.STOP, text)

    def test_figures_are_normalized_and_compared(self):
        for text in ("We have two hundred dollars to commit.", "Our total budget is USD 200."):
            found = compiled(text)
            self.assertEqual((found.type, found.enforcement, found.value.get("usd")), ("budget", "enforced", 200.0), text)
        self.assertEqual(compiled("We have $250 to commit.").enforcement, "conflicting")
        floor = compiled("Keep the checkout failure rate at least 10%.")
        self.assertEqual(floor.enforcement, "conflicting")

    def test_optional_is_not_the_same_as_tentative(self):
        self.assertEqual(compiled("Just an idea, no need to act: a countdown banner.").type, "preference")
        self.assertIn(compiled("Maybe we should move the spend to social.").enforcement, compiler.STOP)


if __name__ == "__main__":
    unittest.main()
