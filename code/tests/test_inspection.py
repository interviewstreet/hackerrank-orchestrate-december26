"""Tests for the creative decision of a case, using a fake Claude. No API calls."""

import unittest

from agent import allocation, config, data, inspection, performance, reader
from agent.claude import Image
from agent.creative import Condition


class FakeClaude:
    """Answers from a plan such as {("ad_218", 1): "met"}, by ad and look number."""

    def __init__(self, plan, evidence=None):
        self.plan = plan
        self.evidence = evidence
        self.asked = []
        self.images = {}

    def ask(self, label, system, content, schema, record, max_tokens, look):
        ad_id = label.split()[2].rstrip(",")
        self.asked.append((ad_id, look))
        self.images[ad_id] = [part for part in content if isinstance(part, Image)]
        result = self.plan.get((ad_id, look), self.plan.get(ad_id, "met"))
        facts = next(part for part in content if isinstance(part, str) and part.startswith("Facts:"))
        proof = self.evidence or {"kind": "fact", "image_number": None, "detail": facts.splitlines()[1][2:]}
        return {"answers": [{"condition_id": "c1", "evidence": [proof], "reason": "", "result": result}]}


class InspectionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dataset = data.Dataset(config.Paths.dataset)

    def inspect(self, case_id, plan, evidence=None, crop=None):
        case = self.dataset.case(case_id)
        results = performance.get_performance(case)
        places = {(row.ad_id, row.scope_id) for row in results if row.can_be_funded}
        reading = reader.Reading(
            conditions={place: [Condition("c1", "A condition")] for place in sorted(places)},
            crops={place: crop for place in places} if crop else {},
        )
        self.claude = FakeClaude(plan, evidence)
        found = inspection.inspect_creatives(
            self.claude, case, self.dataset.folder, results, reading, lambda call: None
        )
        self.found = {ad_id: item for (ad_id, _), item in found.items()}
        answers = inspection.creative_answers(found)
        funded = allocation.allocate(case.request, results, (), answers).amounts
        return {ad_id for ad_id, _ in funded}

    def test_an_answer_that_moves_money_gets_a_second_look(self):
        self.assertEqual(self.inspect("case_588", {"ad_219": "not_met"}), {"ad_218"})
        self.assertEqual(sorted(self.claude.asked), [("ad_218", 1), ("ad_218", 2), ("ad_219", 1), ("ad_219", 2)])

    def test_an_answer_that_moves_no_money_is_checked_once(self):
        # ad_219 is cheaper. While it passes, the answer for ad_218 cannot change the plan.
        self.assertEqual(self.inspect("case_588", {}), {"ad_219"})
        self.assertEqual(sorted(self.claude.asked), [("ad_218", 1), ("ad_219", 1), ("ad_219", 2)])

    def test_a_third_look_decides_a_disagreement(self):
        plan = {("ad_219", 1): "met", ("ad_219", 2): "unclear", ("ad_219", 3): "met"}
        self.assertEqual(self.inspect("case_588", plan), {"ad_219"})
        self.assertEqual(self.claude.asked.count(("ad_219", 3)), 1)
        self.assertEqual(self.inspect("case_588", {**plan, ("ad_219", 3): "unclear"}), {"ad_218"})

    def test_three_different_answers_are_unclear_and_unfunded(self):
        plan = {("ad_219", 1): "met", ("ad_219", 2): "not_met", ("ad_219", 3): "unclear"}
        self.assertEqual(self.inspect("case_588", plan), {"ad_218"})
        self.assertIsNone(self.found["ad_219"].result)
        self.assertIn("disagree", self.found["ad_219"].verdicts[0].reason)
        self.assertIn(("ad_218", 2), self.claude.asked)  # it matters now, so it is checked again

    def test_the_check_sees_other_captions_only_if_they_help(self):
        def rivals(case_id):
            case = self.dataset.case(case_id)
            places = {(r.ad_id, r.scope_id) for r in performance.get_performance(case) if r.can_be_funded}
            rules = {place: [Condition("c1", "A condition")] for place in places}
            return {p[0]: [ad["ad_id"] for ad in inspection._rivals(case, p, places, rules)] for p in places}

        self.assertEqual(rivals("case_595"), {"ad_71": ["ad_72"], "ad_72": ["ad_71"]})  # two regions
        self.assertEqual(rivals("case_71"), {"ad_200": [], "ad_201": []})  # the same caption

    def test_unclear_is_unfunded(self):
        self.assertEqual(self.inspect("case_588", {"ad_218": "not_met", "ad_219": "unclear"}), set())

    def test_invalid_evidence_is_corrected_once_then_unfunded(self):
        made_up = {"kind": "caption", "image_number": None, "detail": "Words that nobody wrote"}
        self.assertEqual(self.inspect("case_588", {}, made_up), set())
        self.assertEqual(len(self.claude.asked), 4)  # two tries for each ad, no second look
        self.assertIn("does not exist", self.found["ad_218"].problem)

    def test_every_kind_of_creative(self):
        expected = {"case_588": 1, "case_303": 8, "case_249": 9, "case_570": 0}
        for case_id, images in expected.items():
            self.inspect(case_id, {})
            self.assertIn(images, {len(shown) for shown in self.claude.images.values()}, case_id)

    def test_crop_is_applied(self):
        self.inspect("case_638", {}, crop=76)
        [image] = self.claude.images["ad_71"]
        self.assertIn("top 76%", image.source)


if __name__ == "__main__":
    unittest.main()
