"""Defects found by reading every recommendation: each rule is general and has one example."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent import quality  # noqa: E402

IKEA = "Check your dresser model before you request IKEA’s free wall-anchoring kit."


def faults(change, caption=IKEA, element="caption", reason=""):
    return quality.faults({"element": element, "proposed_change": change, "reason": reason}, caption, "Learn More")


class Regressions(unittest.TestCase):
    def test_dropping_the_eligibility_check(self):
        self.assertTrue(faults("Change the caption to: Request IKEA’s free wall-anchoring kit for your dresser."))

    def test_dropping_the_offer(self):
        self.assertTrue(faults("Change the caption to ‘Check delivery to your PIN code in the app.’",
                               "Check delivery to your PIN code and review the first-order offer."))

    def test_removing_what_performed_best(self):
        self.assertTrue(faults("Replace the smoothie shot with grocery bags.", element="middle segment",
                               reason="This segment generated the highest number of CTA clicks."))

    def test_one_word_swap(self):
        self.assertTrue(faults("Change the caption to ‘See your dresser model before you request IKEA’s free "
                               "wall-anchoring kit.’"))

    def test_adding_a_prop_nothing_shows(self):
        self.assertTrue(faults("Add shopping bags to the image.", element="image"))

    def test_reorder_keeps_names_and_words(self):
        change = quality.reorder("ad_x", IKEA)["proposed_change"]
        self.assertIn("‘Before you request IKEA’s free wall-anchoring kit, check your dresser model.’", change)

    def test_reorder_never_leads_with_a_footage_direction(self):
        change = quality.reorder("ad_x", "Check both destinations.\nSchedule a test post\nOpen on the calendar")
        self.assertNotIn("Open on", change["proposed_change"])

    def test_no_reorder_for_a_single_short_line(self):
        self.assertIsNone(quality.reorder("ad_x", "Order today."))

    def test_rewrite_reason_describes_the_rewrite(self):
        second = {"element": "button label", "proposed_change": "Change the button label to ‘Get guide’."}
        reason = quality.describe_rewrite({}, second, ["the button already says this"], "x", "Learn More")
        self.assertIn("‘Get guide’", reason)
        self.assertIn("‘Learn More’", reason)


if __name__ == "__main__":
    unittest.main()
