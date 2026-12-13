"""Regression, adversarial and metamorphic tests of how request wording is read. No model calls."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent import integrity, semantics  # noqa: E402
from agent.data import read_requests  # noqa: E402

PLAIN = next(r for r in read_requests()
             if (report := integrity.assess(r)).ok and not report.constraints and report.spec["family"] == "greedy"
             and r["secondary_operator"] == "<=" and not integrity._restatements(r, r["question"])[1])
BUDGET, LIMIT = float(PLAIN["budget_usd"]), float(PLAIN["secondary_limit_pct"])
METRIC = " ".join(w for w in PLAIN["secondary_metric"].split("_") if w not in ("rate", "share", "eligible"))


def status(extra: str, **fields) -> str:
    return integrity.assess({**PLAIN, "question": f"{PLAIN['question']} {extra}", **fields}).status


class MissedSentences(unittest.TestCase):
    """The eleven sentences the frozen engine let through, grouped by why."""

    def test_amounts_in_words_or_other_currencies(self):
        for text in ("We are looking at roughly twelve thousand euros for the upcoming quarter.",
                     "Give exactly twenty percent of the budget to publisher Y.",
                     "Pay each creator a flat fee of five hundred bucks."):
            self.assertNotEqual(status(text), "complete", text)

    def test_instructions_with_any_verb(self):
        for text in ("Halt all promotions during the final week of August.",
                     "Blacklist any news site covering celebrity gossip.",
                     "Verify the conversion pixel fires on the checkout success page.",
                     "Append proper UTM tags to every single outbound link.",
                     "Feature code SAVE10 prominently in all ad creatives.",
                     "Turn on maximum brand safety filtering on programmatic buys.",
                     # verbs that appear nowhere in the earlier sets
                     "Quarantine every unvetted publisher.", "Sunset the legacy banner.", "Freeze all social buys."):
            self.assertNotEqual(status(text), "complete", text)

    def test_mandates_and_schedules(self):
        for text in ("Vertical video nine-by-sixteen is mandatory for reels.",
                     "Sponsored newsletter placements go out on Tuesday mornings.",
                     "Static banners are prohibited.", "Our ads run on weekends."):
            self.assertNotEqual(status(text), "complete", text)

    def test_background_still_passes(self):
        for text in ("The office coffee machine broke down again yesterday.",
                     "Sarah moved her desk to the window.", "Our team won the ping-pong tournament."):
            self.assertEqual(status(text), "complete", text)

    def test_background_with_a_time_needs_a_second_reading(self):
        text = "IT is rolling out updates this evening."
        self.assertEqual(status(text), "unsupported")
        read = lambda row, items: [{"background": 1.0, "requirement": 0.0} for _ in items]
        self.assertTrue(integrity.assess({**PLAIN, "question": f"{PLAIN['question']} {text}"}, read).ok)


class Restatements(unittest.TestCase):
    def forms(self, budget=BUDGET, limit=LIMIT):
        return [f"We have a total budget of {budget:g} dollars.", f"The money available is ${budget:g}.",
                f"Please work within the ${budget:g} budget limit.",
                f"The {METRIC} percentage must not go above {limit:g} percent.",
                f"Keep the {METRIC} rate at or below {limit:g}%.",
                f"Ensure that {METRIC}s do not exceed {limit:g} percent."]

    def test_equivalent_wording_is_accepted(self):
        for text in self.forms():
            self.assertEqual(status(text), "complete", text)

    def test_repeating_it_changes_nothing(self):
        self.assertEqual(status(" ".join(self.forms() * 2)), "complete")

    def test_a_different_value_conflicts(self):
        for text in self.forms(BUDGET + 1, LIMIT + 1):
            self.assertEqual(status(text), "conflicting", text)

    def test_two_statements_that_disagree_conflict(self):
        self.assertEqual(status(f"We have a total budget of ${BUDGET:g}. We have a total budget of ${BUDGET * 2:g}."),
                         "conflicting")

    def test_the_opposite_direction_conflicts(self):
        self.assertEqual(status(f"The {METRIC} rate must be at least {LIMIT:g}%."), "conflicting")

    def test_an_added_condition_is_not_a_restatement(self):
        for text in (f"Keep the {METRIC} rate at or below {LIMIT:g}% in Texas.",
                     f"Spend at least ${BUDGET:g}.", f"Do not spend the ${BUDGET:g}.",
                     f"We have a total budget of ${BUDGET:g} for video only."):
            self.assertNotEqual(status(text), "complete", text)

    def test_another_metric_is_not_a_restatement(self):
        self.assertNotEqual(status(f"Keep the refund dispute rate at or below {LIMIT:g}%."), "complete")


class Riders(unittest.TestCase):
    RIDERS = (", but skip the second market", ", and keep it off weekends", ", capped at ten euros",
              ", excluding video", ", favouring the newest ad")

    def test_a_clause_added_to_known_wording_stops_the_case(self):
        for request in read_requests()[::25]:
            for a, b in integrity.sentences(request["question"]):
                text = request["question"][a:b]
                for rider in self.RIDERS:
                    question = request["question"][:a] + text[:-1] + rider + text[-1] + request["question"][b:]
                    self.assertFalse(integrity.assess({**request, "question": question}).ok, f"{text} +{rider}")


class Metamorphic(unittest.TestCase):
    def test_sentence_order_does_not_change_the_status(self):
        rider = "Halt all promotions in August."
        self.assertEqual(status(rider), integrity.assess({**PLAIN, "question": f"{rider} {PLAIN['question']}"}).status)

    def test_words_and_digits_read_the_same(self):
        for words, digits in (("twenty percent", "20%"), ("five hundred bucks", "$500"), ("USD 500", "$500")):
            self.assertEqual(semantics.normalize(words), digits)

    def test_every_supplied_request_is_complete(self):
        self.assertEqual([r["case_id"] for r in read_requests() + read_requests("sample_marketing_requests.csv")
                          if not integrity.assess(r).ok], [])


if __name__ == "__main__":
    unittest.main()
