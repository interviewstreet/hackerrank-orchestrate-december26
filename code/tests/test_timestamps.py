"""Frame-verified intervals: narrowing overrunning citations, and leaving everything else alone."""
import shutil
import sys
import unittest
from pathlib import Path

CODE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(CODE), str(CODE / "evaluation")]
import timestamps  # noqa: E402
from agent import timing  # noqa: E402

CARD = {"proposed_change": "On the closing white card from 00:44.2 to 00:46.0, add a heading.",
        "reference": "00:44.2 - 00:46.0: only the Stripe logo.", "short_change": "a heading", "reason": "Today."}


class Reconcile(unittest.TestCase):
    def test_an_early_start_is_narrowed_in_every_field(self):
        fixed, changes = timing.reconcile("ad_107", CARD)
        self.assertEqual(fixed["proposed_change"], "On the closing white card from 00:45.1 to 00:46.0, add a heading.")
        self.assertEqual(fixed["reference"], "00:45.1 - 00:46.0: only the Stripe logo.")
        self.assertEqual(len(changes), 2)

    def test_both_ends_of_a_title_are_narrowed(self):
        fixed, _ = timing.reconcile("ad_194", {"reference": "00:08.8-00:12.0: title reads 'Quick Share'."})
        self.assertEqual(fixed["reference"], "00:09.1-00:11.3: title reads 'Quick Share'.")

    def test_a_cue_citing_the_whole_clip_is_narrowed_to_when_the_label_shows(self):
        fixed, _ = timing.reconcile("ad_194", {"proposed_change": "Keep the Quick Share label.",
                                               "reference": "00:07.8–00:12.0"})
        self.assertEqual(fixed["reference"], "00:09.1–00:11.3")

    def test_other_ads_and_other_elements_are_untouched(self):
        self.assertEqual(timing.reconcile("ad_41", CARD)[1], [])
        self.assertEqual(timing.reconcile("ad_194", {"reference": "00:08.8-00:12.0: a man speaks."})[1], [])

    def test_ranges_inside_apart_or_far_off_are_untouched(self):
        for text in ("00:09.1-00:10.7 Quick Share", "00:01.0-00:03.0 Quick Share", "00:00.0-00:15.0 Quick Share"):
            self.assertEqual(timing.reconcile("ad_194", {"reference": text})[1], [], text)

    def test_record_figures_are_not_rewritten(self):
        idea = {"reference": "Quick Share title.", "reason": "The segment from 00:08.0 to 00:12.0 drew 91 CTA clicks."}
        self.assertEqual(timing.reconcile("ad_194", idea)[0], idea)

    def test_it_is_stable(self):
        fixed = timing.reconcile("ad_107", CARD)[0]
        self.assertEqual(timing.reconcile("ad_107", fixed), (fixed, []))

    def test_clock_rounding_carries_into_minutes(self):
        self.assertEqual((timing.clock(45087), timing.clock(59960)), ("00:45.1", "01:00.0"))


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "needs ffmpeg")
class AgainstFootage(unittest.TestCase):
    def test_recorded_intervals_and_submitted_rows_agree_with_the_videos(self):
        output = CODE.parent / "output.csv"
        if not output.exists():
            self.skipTest("no output.csv")
        self.assertEqual(timestamps.check(output)["failures"], [])


if __name__ == "__main__":
    unittest.main()
