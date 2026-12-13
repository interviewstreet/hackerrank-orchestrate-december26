"""Tests for planning new tests and checking benchmarks. No API calls."""

import re
import unittest
from collections import Counter
from fractions import Fraction

from agent import allocation, benchmark, config, data, experiments, performance, rules
from agent.reader import Reading, TestTerms


def terms(name="slot", **known):
    values = dict.fromkeys(
        ("media_per_arm_usd", "setup_fee_usd", "total_cost_usd", "people_needed_per_arm",
         "people_available_per_arm", "people_per_arm_per_day", "start_date", "review_days", "results_due")
    ) | known  # fmt: skip
    return TestTerms(quote="", source_id="", name=name, **values)


IKEA = dict(media_per_arm_usd=Fraction(22), setup_fee_usd=Fraction(6), people_needed_per_arm=15,
            people_available_per_arm=34, people_per_arm_per_day=18, start_date="2026-01-28", review_days=2)  # fmt: skip
CADBURY = dict(media_per_arm_usd=Fraction(23), people_needed_per_arm=19, people_available_per_arm=24,
               people_per_arm_per_day=21, review_days=2, results_due="2026-12-13")  # fmt: skip


def postman(accelerated_people):
    shared = dict(start_date="2026-02-22", review_days=2)
    return [
        terms("standard", total_cost_usd=Fraction(28), people_needed_per_arm=24, people_available_per_arm=30,
              people_per_arm_per_day=12, **shared),
        terms("accelerated", total_cost_usd=Fraction(22), people_needed_per_arm=16,
              people_available_per_arm=accelerated_people, people_per_arm_per_day=16, **shared),
        terms("deadline", results_due="2026-02-25"),
    ]  # fmt: skip


class PlanningTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dataset = data.Dataset(config.Paths.dataset)

    def options(self, case_id, offered):
        case = self.dataset.case(case_id)
        plan = allocation.allocate(case.request, performance.get_performance(case))
        return experiments.test_options(Reading(test_terms=offered), plan.unallocated_usd)

    def test_cost_is_compared_with_the_money_left(self):
        offered = [terms(**IKEA), terms("deadline", results_due="2026-01-31")]
        for case_id, spare in (("case_50", 1), ("case_88", -33)):
            [option] = self.options(case_id, offered)
            self.assertEqual((option.cost_usd, option.spare_usd), (50, spare))
            self.assertEqual(option.fits_budget, spare >= 0)
            self.assertEqual((option.results_ready, option.fits_deadline), ("2026-01-31", True))

    def test_worked_plans_have_the_same_price_check(self):
        for case_id, available, fits in (("case_636", 60, True), ("case_637", 30, False)):
            [option] = self.options(case_id, [terms(media_per_arm_usd=Fraction(25))])
            self.assertEqual((option.cost_usd, option.available_usd, option.fits_budget), (50, available, fits))
            self.assertIsNone(option.fits_deadline)

    def test_one_day_later_misses_the_deadline(self):
        for case_id, start, fits in (("case_138", "2026-12-10", True), ("case_426", "2026-12-11", False)):
            [option] = self.options(case_id, [terms(start_date=start, **CADBURY)])
            self.assertEqual((option.fits_budget, option.fits_deadline), (True, fits))

    def test_choice_between_two_slots(self):
        options = self.options("case_433", postman(17))
        self.assertEqual([option.results_ready for option in options], ["2026-02-26", "2026-02-25"])
        self.assertEqual(experiments.best_option(options).name, "accelerated")
        self.assertIsNone(experiments.best_option(self.options("case_459", postman(13))))

    def test_larger_test_wins_when_both_are_possible(self):
        offered = [item for item in postman(17) if item.name != "deadline"]
        self.assertEqual(experiments.best_option(self.options("case_433", offered)).name, "standard")

    def test_conditional_tests_wait_for_a_settled_zero(self):
        decisions = Counter()
        for case_id in self.dataset.scored:
            case = self.dataset.case(case_id)
            question = case.request["question"]
            if found := re.search(r"follow-up creative test for (ad_\d+) only if", question):
                rule = rules.TestOnlyIfZero(quote="x", source_id="x", ad_id=found[1])
                reading = Reading(rules=[rule], asks={"new_test": "x"})
                decisions[experiments.proposal_decision(reading, performance.get_performance(case))[0]] += 1
        self.assertEqual(decisions, {True: 10, False: 10})

    def test_no_proposal_without_a_request(self):
        self.assertFalse(experiments.proposal_decision(Reading(), [])[0])
        self.assertTrue(experiments.proposal_decision(Reading(asks={"new_test": "x"}), [])[0])


class BenchmarkTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dataset = data.Dataset(config.Paths.dataset)

    def check(self, case_id):
        case = self.dataset.case(case_id)
        return benchmark.check_benchmark(
            case, performance.get_performance(case), performance.get_peer_performance(case)
        )

    def test_every_named_report(self):
        found = Counter()
        for case_id in self.dataset.scored:
            for item in self.check(case_id):
                found[item.asked_about_peer, item.is_peer, item.usable_for_engagement] += 1
                self.assertFalse(item.usable_for_goal and not item.usable_for_engagement)
        self.assertEqual(
            found,
            {
                (True, True, True): 9,  # same action and window
                (True, True, False): 8,  # all interactions over 14 days
                (True, False, False): 2,  # the client's own report, not the peer's
                (False, False, False): 38,  # an older client report
            },
        )

    def test_reasons_are_listed(self):
        [item] = self.check("case_68")
        different = {check.what for check in item.checks if not check.same}
        self.assertLessEqual({"measured action", "window length", "dates"}, different)
        self.assertEqual([c.reference for c in item.checks if c.what == "window length"], ["14 days"])

    def test_peer_ads_cannot_be_funded(self):
        for case_id in self.dataset.scored:
            for item in self.check(case_id):
                self.assertFalse(item.reference.can_be_funded, case_id)


if __name__ == "__main__":
    unittest.main()
