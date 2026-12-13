"""Tests for finished tests, batches and breakdowns. No API calls."""

import unittest
from collections import Counter

from agent import allocation, comparison, config, data, performance
from agent.claude import BAD_ANSWER, ClaudeError
from agent.comparison import FAIR, NOT_FAIR, Fairness, Problem

SPLIT = {
    "case_52": NOT_FAIR, "case_219": NOT_FAIR, "case_541": NOT_FAIR, "case_596": NOT_FAIR, "case_58": "pending",
    "case_107": FAIR, "case_161": FAIR, "case_355": FAIR, "case_412": FAIR, "case_449": FAIR, "case_457": FAIR,
    "case_565": FAIR, "case_638": FAIR, "case_639": FAIR,
}  # fmt: skip


class FakeClaude:
    def __init__(self, *answers):
        self.answers = list(answers)
        self.messages = []

    def ask(self, label, system, content, schema, record, max_tokens):
        self.messages.append("\n".join(content))
        return self.answers.pop(0)


class CaseLoader(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dataset = data.Dataset(config.Paths.dataset)

    def load(self, case_id):
        case = self.dataset.case(case_id)
        results = performance.get_performance(case)
        return case, results, comparison.get_comparison(case, results, self.dataset.folder)

    def combined(self, case_id):
        case, results, test = self.load(case_id)
        return case, comparison.combined_results(results, test, Fairness(FAIR), case.request)


class ComparisonTest(CaseLoader):
    def test_tests_and_their_real_changes(self):
        found, batches = Counter(), set()
        for case_id in self.dataset.scored:
            test = self.load(case_id)[2]
            if test is None:
                continue
            if test.has_batches:
                batches.add(case_id)
            else:
                found[tuple(change.element for change in test.changes)] += 1
        self.assertEqual(batches, set(SPLIT))
        self.assertEqual(
            found,
            {
                ("caption",): 38, ("caption", "button"): 16, ("media",): 12, ("playback window",): 8,
                ("button", "playback window"): 4, ("button", "media"): 4,
            },
        )  # fmt: skip

    def test_batches_are_added_before_dividing(self):
        for case_id, ad_id, cost, rate, passes in (
            ("case_412", "ad_146", 4.58, 8.89, True),
            ("case_161", "ad_173", 5.65, 10.46, False),
        ):
            _, results = self.combined(case_id)
            [row] = [row for row in results if row.ad_id == ad_id and row.can_be_funded]
            self.assertEqual(round(float(row.primary_value), 2), cost)
            self.assertEqual(round(float(row.secondary.percent), 2), rate)
            self.assertEqual(row.secondary.meets_limit, passes)

    def test_fair_batches_can_be_funded_and_others_cannot(self):
        case, results, test = self.load("case_412")
        for fairness, funded in ((Fairness(FAIR), {"ad_146"}), (Fairness(NOT_FAIR), {"ad_13"})):
            rows = comparison.combined_results(results, test, fairness, case.request)
            plan = allocation.allocate(case.request, rows)
            self.assertEqual({ad_id for ad_id, _ in plan.amounts}, funded)

    def test_open_batches_stay_open(self):
        case, results, test = self.load("case_58")
        self.assertEqual(comparison.test_status(test, Fairness(FAIR)), performance.PENDING)
        _, rows = self.combined("case_58")
        [row] = [row for row in rows if row.ad_id == "ad_184"]
        self.assertEqual((row.outcome.status, row.outcome.value, row.primary_value), ("pending", None, None))

    def test_batches_in_another_placement_are_never_added(self):
        for case_id in ("case_52", "case_219", "case_541", "case_596"):
            case, results, test = self.load(case_id)
            self.assertFalse(test.arms[1].in_one_placement)
            self.assertEqual(comparison.test_status(test, Fairness(FAIR)), NOT_FAIR)  # code overrules Claude
            self.assertEqual(len(self.combined(case_id)[1]), len(results))
            with self.assertRaises(data.DatasetError):
                comparison.combine(test.arms[1].batches, case.request)

    def test_credit_needs_a_fair_test_with_one_change(self):
        one, two = self.load("case_41")[2], self.load("case_77")[2]
        note = (Problem("quote", "why"),)
        self.assertTrue(comparison.isolates_one_change(one, Fairness(FAIR)))
        self.assertFalse(comparison.isolates_one_change(two, Fairness(FAIR)))
        still_open = self.load("case_58")[2]
        self.assertFalse(comparison.isolates_one_change(still_open, Fairness(FAIR)))
        self.assertFalse(comparison.isolates_one_change(one, Fairness(NOT_FAIR, note)))
        self.assertFalse(comparison.isolates_one_change(one, Fairness(FAIR, other_changes=note)))

    def test_breakdowns_name_everything_that_differs(self):
        found = 0
        for case_id in self.dataset.scored:
            for item in comparison.get_breakdowns(performance.get_performance(self.dataset.case(case_id))):
                found += 1
                self.assertTrue(item.differs_in, case_id)
                self.assertGreater(len({row.scope_id for row in item.rows}), 1)
                values = [row.primary_value for row in item.rows if row.primary_value is not None]
                is_cost = item.rows[0].primary_name == "cost_per_outcome"
                self.assertEqual(values, sorted(values, reverse=not is_cost))
        self.assertGreater(found, 0)


class FairnessTest(CaseLoader):
    def judge(self, case_id, *answers):
        case, _, test = self.load(case_id)
        self.claude = FakeClaude(*answers)
        return comparison.judge_fairness(self.claude, case, test, lambda call: None)

    def test_message_has_no_results(self):
        case, results, test = self.load("case_219")
        message = comparison.fairness_content(test)
        self.assertIn("2 batches, recorded in different placement records", message)
        self.assertIn("automatic audience expansion", message)
        for row in results:
            self.assertNotIn(f"{row.spend_usd:g}", message)

    def test_problems_need_real_quotes(self):
        quote = "The late delivery never used the first-install assignment roster."
        right = {"problems": [{"quote": quote, "why": "Not assigned"}], "result": NOT_FAIR, "other_changes": []}
        self.assertEqual(self.judge("case_219", right).result, NOT_FAIR)
        wrong = {**right, "problems": [{"quote": "The sample is too small.", "why": "Small"}]}
        self.assertEqual(self.judge("case_219", wrong, right).result, NOT_FAIR)
        self.assertIn("rejected an earlier answer", self.claude.messages[1])
        self.assertEqual(self.judge("case_219", wrong, wrong).result, comparison.UNCLEAR)

    def test_result_must_follow_from_the_problems(self):
        test = self.load("case_219")[2]
        for answer in (
            {"problems": [], "result": NOT_FAIR, "other_changes": []},
            {"problems": [{"quote": "general Seattle install pool", "why": ""}], "result": FAIR, "other_changes": []},
        ):
            with self.assertRaises(ClaudeError) as caught:
                comparison.read_fairness(answer, test)
            self.assertEqual(caught.exception.kind, BAD_ANSWER)


if __name__ == "__main__":
    unittest.main()
