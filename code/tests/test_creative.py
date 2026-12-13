"""Tests for media preparation and creative checks. No API calls."""

import copy
import hashlib
import json
import re
import unittest

from agent import claude, config, creative, data, media


class CreativeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dataset = data.Dataset(config.Paths.dataset)

    def delivery(self, case_id, ad_id):
        return next(
            item for item in self.dataset.case(case_id).deliveries
            if item.ad["ad_id"] == ad_id and item.scope["eligible"]
        )  # fmt: skip

    def served(self, case_id, ad_id, **options):
        return media.served_media(self.dataset.folder, self.delivery(case_id, ad_id), **options)


class MediaTest(CreativeTest):
    def test_only_the_played_part_is_used(self):
        expected = {
            ("case_249", "ad_192"): (0, 3.9),
            ("case_249", "ad_193"): (0, 10.005),
            ("case_216", "ad_194"): (7.8, 12.0),
        }
        for (case_id, ad_id), window in expected.items():
            served = self.served(case_id, ad_id)
            self.assertEqual((served.window.start_s, served.window.end_s), window)
            times = [image.timestamp_s for image in served.images]
            self.assertEqual(times, sorted(times))
            self.assertTrue(window[0] <= times[0] and times[-1] < window[1])
            self.assertLess(window[1] - times[-1], 0.05)
            self.assertLessEqual(max(b - a for a, b in zip(times, times[1:])), 0.55)

    def test_partial_measurements_are_not_a_window(self):
        delivery = self.delivery("case_293", "ad_13")
        self.assertEqual(max(row["segment_end_ms"] for row in delivery.segments), 4000)
        self.assertEqual(self.served("case_293", "ad_13").window, media.Window(0, 10.005))

    def test_every_unmarked_opening_has_only_two_segments(self):
        """Guards the rule in `served_window`: a three-part cut must never be taken for a whole video."""
        for case_id in [*self.dataset.scored, *self.dataset.samples]:
            for item in self.dataset.case(case_id).deliveries:
                if len(item.segments) > 2:
                    length = media.video_length(self.dataset.folder / data.media_files(item.ad)[0])
                    window = media.served_window(item, length)
                    end = max(row["segment_end_ms"] for row in item.segments) / 1000
                    self.assertAlmostEqual(window.end_s, end, delta=0.02, msg=case_id)

    def test_image_tokens_follow_the_real_size(self):
        self.assertEqual({image.tokens for image in self.served("case_249", "ad_193").images}, {13 * 23})
        self.assertEqual(self.served("case_588", "ad_218").images[0].tokens, 22 * 22)
        self.assertEqual(self.served("case_457", "ad_71", crop_top_pct=76).images[0].tokens, 18 * 17)

    def test_crop(self):
        served = self.served("case_457", "ad_71", crop_top_pct=76)
        self.assertEqual(media.image_size(served.images[0].data), (480, 456))
        for percent in (0, 100):
            with self.assertRaises(media.MediaError):
                self.served("case_457", "ad_71", crop_top_pct=percent)

    def test_carousel_keeps_its_order_and_text_ad_has_no_image(self):
        sources = [image.source[-6:-4] for image in self.served("case_303", "ad_33").images]
        self.assertEqual(sources, [f"{number:02}" for number in range(1, 9)])
        self.assertEqual(self.served("case_570", "ad_12").images, [])

    def test_images_can_be_found_again_from_a_trace(self):
        for case_id, ad_id in (("case_249", "ad_192"), ("case_588", "ad_218")):
            for image in self.served(case_id, ad_id).images:
                saved = image.for_trace()
                path = self.dataset.folder / saved["source"]
                if saved["timestamp_s"] is None:
                    again = path.read_bytes()
                else:
                    length = media.video_length(path)
                    frames = media.video_frames(path, saved["source"], media.Window(saved["timestamp_s"] - 0.001, length))
                    again = frames[0].data
                self.assertEqual(hashlib.sha256(again).hexdigest(), saved["sha256"])


class CheckTest(CreativeTest):
    def setUp(self):
        self.item = self.delivery("case_249", "ad_192")
        self.media = self.served("case_249", "ad_192")
        self.conditions = [creative.Condition("c1", "The played portion must fit the slot.")]
        self.answer = {"answers": [{
            "condition_id": "c1",
            "evidence": [{"kind": "image", "image_number": 3, "detail": "A phone shows the app"}],
            "reason": "It fits", "result": "met",
        }]}  # fmt: skip

    def read(self, **evidence):
        answer = copy.deepcopy(self.answer)
        answer["answers"][0]["evidence"][0].update(evidence)
        return creative.read_verdicts(answer, self.item.ad, self.media, self.conditions)

    def test_evidence_gets_its_timestamp_from_code(self):
        [verdict] = self.read()
        self.assertEqual(verdict.evidence[0].timestamp_s, 1.0)
        self.assertTrue(creative.passes([verdict]))

    def test_exact_quotes_are_accepted(self):
        self.read(kind="caption", image_number=None, detail="choose a pickup time at a participating store")
        self.read(kind="button", image_number=None, detail="Learn More")
        self.read(kind="fact", image_number=None, detail="The played part lasts 3.9 s.")

    def test_answers_without_real_evidence_are_rejected(self):
        invalid = [
            {"image_number": None}, {"image_number": 0}, {"image_number": 99}, {"detail": " "},
            {"kind": "caption", "detail": "Free coffee today"},
            {"kind": "button", "detail": "Install Now"},
            {"kind": "fact", "detail": "The played part lasts 3 s."},
        ]  # fmt: skip
        for change in invalid:
            with self.subTest(change), self.assertRaises(claude.ClaudeError):
                self.read(**change)
        for answers in ([], self.answer["answers"] * 2, [{**self.answer["answers"][0], "evidence": []}]):
            with self.assertRaises(claude.ClaudeError):
                creative.read_verdicts({"answers": answers}, self.item.ad, self.media, self.conditions)

    def test_one_bad_result_stops_funding(self):
        [verdict] = self.read()
        results = {
            ("met", "met"): True,
            ("met", "unclear"): None,
            ("unclear", "not_met"): False,
        }
        for pair, expected in results.items():
            verdicts = [creative.Verdict(verdict.condition, result, "", verdict.evidence) for result in pair]
            self.assertIs(creative.passes(verdicts), expected)

    def test_claude_is_not_told_about_results(self):
        texts = [part for part in creative.check_content(self.item.ad, self.media, self.conditions) if isinstance(part, str)]
        self.assertNotIn("other ads", " ".join(texts))
        rival = creative.check_content(self.item.ad, self.media, self.conditions, [{"ad_copy": "Another caption"}])
        self.assertIn("Another caption", rival[-2])
        message = "\n".join(texts)
        self.assertNotIn(self.item.id, message)
        self.assertNotIn("$", message)
        numbers = set(re.findall(r"\d[\d.]*", message))
        private = {self.item.row["spend_usd"], self.item.row["clicks"], self.item.row["impressions"]}
        private |= {row["count"] for row in self.item.outcomes}
        self.assertFalse({str(value) for value in private} & numbers)

    def test_prompts_exist_and_schemas_are_strict(self):
        for name in ("creative_check", "creative_tags"):
            self.assertIn("never", creative._prompt(name))
        for schema in (creative.CHECK_SCHEMA, creative.TAGS_SCHEMA):
            text = json.dumps(schema)
            self.assertEqual(text.count('"type": "object"'), text.count('"additionalProperties": false'))


class TagsTest(unittest.TestCase):
    IMAGES = [claude.Image(b"", "image/jpeg", "a.mp4", time) for time in (0.0, 0.5)]

    def answer(self, **changes):
        empty = {name: [] for name in creative.TAG_FIELDS}
        return {**empty, "scenes": [{"detail": "One shot", "first_image": 1, "last_image": 2}], **changes}

    def test_tags_point_to_the_file_and_time(self):
        tags = creative.read_tags(self.answer(offer=[{"detail": "20% off", "image_numbers": [2]}]), self.IMAGES)
        self.assertEqual(tags["offer"][0]["seen_in"], [{"file": "a.mp4", "timestamp_s": 0.5}])
        self.assertEqual(tags["scenes"][0]["to"]["timestamp_s"], 0.5)

    def test_tags_without_evidence_are_rejected(self):
        for item in ({"detail": "x", "image_numbers": []}, {"detail": "x", "image_numbers": [3]}, {"detail": "", "image_numbers": [1]}):
            with self.assertRaises(claude.ClaudeError):
                creative.read_tags(self.answer(people=[item]), self.IMAGES)


if __name__ == "__main__":
    unittest.main()
