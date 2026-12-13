"""The evaluator's unsupported-claim checks must fire on fabricated statements."""
import csv
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "code" / "evaluation"))
sys.path.insert(0, str(ROOT / "code"))

import checks  # noqa: E402
from agent import verify  # noqa: E402


class EvaluatorCatchesFabrication(unittest.TestCase):
    """Takes a published worked answer and damages it in one way at a time."""

    @classmethod
    def setUpClass(cls):
        cls.db = checks.Records()
        cls.requests = {r["case_id"]: r for r in checks.requests("sample_marketing_requests.csv")}
        with open(ROOT / "dataset" / "sample_output.csv", encoding="utf-8-sig", newline="") as handle:
            cls.rows = {r["case_id"]: r for r in csv.DictReader(handle)}

    def problems(self, **change):
        row = {**self.rows["case_01"], **change}
        return " | ".join(checks.check(self.db, self.requests["case_01"], row))

    def test_published_answer_is_clean(self):
        self.assertEqual(self.problems(), "")

    def test_invented_figure(self):
        rec = json.loads(self.rows["case_01"]["creative_recommendations_json"])
        rec[0]["reason"] = "This lifts orders by 47 percent."
        self.assertIn("figures 47", self.problems(creative_recommendations_json=json.dumps(rec)))

    def test_timestamp_outside_the_served_video(self):
        rec = json.loads(self.rows["case_01"]["creative_recommendations_json"])
        rec[0]["reference"] = "01:45"
        self.assertIn("outside what", self.problems(creative_recommendations_json=json.dumps(rec)))

    def test_rationale_contradicts_allocation(self):
        self.assertIn("allocation does not", self.problems(rationale="Put $999 on ad_12 in Boston."))


class DraftValidator(unittest.TestCase):
    def check(self, **idea):
        base = {"element": "first caption line", "current": "", "proposed_change": "Lead with the pickup step.",
                "reference": "", "reason": "Clearer."}
        return verify.problems({**base, **idea}, media_paths="media/a.jpg", window=None,
                               sources="Order in the app and pick up", current_copy="Order in the app and pick up")

    def test_clean_draft(self):
        self.assertEqual(self.check(), [])

    def test_record_ids_are_not_figures_and_peer_offers_are_refused(self):
        self.assertEqual(self.check(reason="Borrowed from ad_95."), [])
        found = verify.problems({"element": "caption", "proposed_change": "Take up to 40% off."}, media_paths="",
                                window=None, sources="Peer copy: 40% off", current_copy="", client_text="Order today")
        self.assertIn("never copy a peer", found[0])

    def test_still_image_has_no_video_and_copy_is_not_new(self):
        self.assertTrue(self.check(current="The video opens on a cup."))
        self.assertTrue(self.check(proposed_change="Add “Order in the app and pick up” at the top."))




class DraftReferenceRules(unittest.TestCase):
    def problems(self, change, current):
        return verify.problems({"proposed_change": change, "current": current, "reason": "", "element": "clip"},
                               media_paths="a.mp4", window=None, sources="523 3700 5200 1667", current_copy="")

    def test_report_numbers_are_rejected(self):
        self.assertTrue(any("segment or arm number" in p for p in self.problems("Switch to video segment 523.", "")))

    def test_proposing_what_already_plays_is_rejected(self):
        found = self.problems("Use 3700 to 5200 ms.", "Plays 3700 to 5200 ms.")
        self.assertTrue(any("changes nothing" in p for p in found))
        self.assertEqual([], self.problems("Use 3700 to 5200 ms.", "Plays 1667 to 3700 ms."))

    def test_adding_a_portion_that_already_plays_is_rejected(self):
        found = self.problems("Extend playback to include 9147 to 10789 ms.", "Plays 7800 to 12000 ms.")
        self.assertTrue(any("already plays" in p for p in found))


if __name__ == "__main__":
    unittest.main()
