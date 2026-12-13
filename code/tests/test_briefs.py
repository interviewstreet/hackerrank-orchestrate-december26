"""Tests for the brief tool and for conflicts between requests and briefs. No API calls."""

import tempfile
import unittest
from collections import Counter
from pathlib import Path

from agent import briefs, config, data


class BriefsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dataset = data.Dataset(config.Paths.dataset)
        cls.briefs = briefs.Briefs(cls.dataset.folder)
        cls.requests = {**cls.dataset.scored, **cls.dataset.samples}

    def conflicts(self, case_id):
        request = self.requests[case_id]
        return briefs.find_conflicts(request, self.briefs.get_brief(request["campaign_id"]))

    def test_thirty_different_briefs(self):
        self.assertEqual(len(self.briefs), 30)

    def test_every_request_has_its_brief(self):
        for request in self.requests.values():
            brief = self.briefs.get_brief(request["campaign_id"])
            self.assertEqual(brief.campaign_id, request["campaign_id"])

    def test_fields(self):
        brief = self.briefs.get_brief("campaign_03")
        self.assertEqual(brief.file, "starbucks.md")
        self.assertTrue(brief.about.startswith("Get adults with iPhones in Seattle and Boston"))
        self.assertEqual((brief.total_budget_usd, brief.testing_allowance_usd), (580, 280))
        self.assertEqual(brief.deadline_days, 2)
        self.assertEqual(brief.objective, "cost_per_outcome")

    def test_unknown_campaign_is_an_error(self):
        with self.assertRaisesRegex(briefs.BriefNotFound, "campaign_99"):
            self.briefs.get_brief("campaign_99")

    def test_incomplete_brief_is_an_error(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "broken.md"
            path.write_text("# Broken\n\n- **Campaign ID** `campaign_98`\n", encoding="utf-8")
            with self.assertRaisesRegex(data.DatasetError, "broken.md: missing"):
                briefs.parse_brief(path)

    def test_known_goal_conflicts(self):
        found = {case_id: self.conflicts(case_id) for case_id in self.requests}
        topics = Counter(conflict.topic for items in found.values() for conflict in items)
        self.assertEqual(topics, {"goal": 24})
        self.assertTrue(all(not found[case_id] for case_id in self.dataset.samples))

        [samsung] = found["case_54"]
        self.assertEqual(
            (samsung.request_says, samsung.brief_says), ("max_confirmed_outcomes", "cost_per_outcome")
        )
        [chagee] = found["case_59"]
        self.assertEqual(chagee.request_says, "net_value")

    def test_budget_and_deadline_conflicts_are_found(self):
        request = {
            **self.requests["case_49"],
            "budget_usd": "9999",
            "as_of": "2026-05-22",
            "decision_deadline": "2026-06-22",
        }
        brief = self.briefs.get_brief(request["campaign_id"])
        topics = [conflict.topic for conflict in briefs.find_conflicts(request, brief)]
        self.assertEqual(topics, ["budget", "deadline"])


if __name__ == "__main__":
    unittest.main()
