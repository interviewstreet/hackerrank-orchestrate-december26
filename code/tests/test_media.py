"""How model descriptions become facts, and how the checks on a placement requirement combine."""

import unittest
from types import SimpleNamespace

from tests.fakes import line
from agent import describe, patterns
from agent.analyses import placements


def reply(*moments, **kw):
    return {
        "summary": "a red kettle",
        "printed_text": "",
        "address": "",
        "town": "",
        "address_place": "",
        "moments": [{"start": a, "end": b, "shows": s} for a, b, s in moments],
        **kw,
    }


class Records(unittest.TestCase):
    def test_clip_times_become_times_in_the_whole_video(self):
        got = describe.record(reply((0, 1.5, "a kettle"), (1.5, 9, "a cup.")), True, (8000, 12000))
        self.assertEqual(
            [(r["start_ms"], r["end_ms"], r["shows"]) for r in got["timeline"]], [(8000, 9500, "a kettle"), (9500, 12000, "a cup")]
        )

    def test_times_counted_from_the_whole_video_are_understood(self):
        got = describe.record(reply((8, 9.5, "a kettle"), (9.5, 12, "a cup")), True, (8000, 12000))
        self.assertEqual([r["start_ms"] for r in got["timeline"]], [8000, 9500])

    def test_an_empty_reply_is_not_a_fact(self):
        self.assertIsNone(describe.record([], True, None))
        self.assertIsNone(describe.record(reply(), True, None))

    def test_an_address_needs_its_town(self):
        self.assertNotIn("printed_address", describe.record(reply(address="1 High St"), False, None))
        self.assertEqual(
            describe.record(reply(address="1 High St", town="LEEDS"), False, None)["printed_address"],
            {"text": "1 High St", "town": "Leeds", "where": "the image"},
        )


class Combining(unittest.TestCase):
    """`votes` gives (viewers, description reader) for each ad."""

    def ok(self, *votes, pick=None, requirement="Show the kettle.", window=None, rivals=()):
        lines = [line(ad=f"ad_{i}") for i in range(len(votes))]
        for ln in lines:
            ln.ad = {"ad_id": ln.ad_id, "media_path": "", "ad_copy": "Hi.", "cta": ""}
        by = {ln.ad_id: v for ln, v in zip(lines, votes)}
        self.asked = []
        p = SimpleNamespace(
            looks=lambda ad, *_: (
                None if by[ad["ad_id"]][0] is None else {"meets": by[ad["ad_id"]][0], "seen": "x", "by": ["m"], "votes": {}}
            ),
            reads=lambda ad, *_: (
                None if by[ad["ad_id"]][1] is None else {"meets": by[ad["ad_id"]][1], "shown": "x", "moment": -1, "model": "m"}
            ),
            pick=lambda *a: self.asked.append(a) or (None if pick is None else {"ads": pick, "why": "x", "model": "m"}),
        )
        return [o["ok"] for o in placements.look(p, [(ln, requirement, window, rivals) for ln in lines])]

    def test_both_checks_have_to_agree(self):
        self.assertEqual(self.ok((True, True), (True, False)), [True, False])
        self.assertEqual(self.asked, [])

    def test_no_confirmed_ad_means_no_money(self):
        self.assertEqual(self.ok((True, False), (False, True)), [False, False])
        self.assertEqual(self.ok((None, None), (None, None)), [False, False])

    def test_a_comparison_settles_it(self):
        self.assertEqual(self.ok((True, False), (False, True), pick=["ad_1"]), [False, True])

    def test_two_ads_for_one_named_creative_are_compared(self):
        self.assertEqual(self.ok((True, True), (True, True), pick=["ad_0"], rivals=("other",)), [True, False])
        self.assertEqual(self.ok((True, True), (True, True)), [True, True])

    def test_a_clip_longer_than_the_slot_is_out_whatever_the_models_say(self):
        self.assertEqual(self.ok((True, True), requirement="A maximum 4-second video slot.", window=(0, 4001)), [False])
        self.assertEqual(self.ok((True, True), requirement="A maximum 4-second video slot.", window=(0, 4000)), [True])


class Notes(unittest.TestCase):
    def test_new_wording_about_the_creative_is_recognised(self):
        self.assertTrue(patterns.about_the_creative("The photo must show a blue teapot on a table."))
        self.assertFalse(patterns.about_the_creative("Current approved ceiling for this delivery line."))
        self.assertFalse(patterns.about_the_creative("The video test has a floor of $20 for each arm."))


if __name__ == "__main__":
    unittest.main()
