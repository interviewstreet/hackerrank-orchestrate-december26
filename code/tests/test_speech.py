"""Tests for the transcript checks, using outputs like the ones the tool really gave."""

import unittest

from agent import speech


def heard(text, start, end, confidence=0.95):
    return speech.Heard(start, end, [speech.Word(word, confidence) for word in text.split()])


class CheckTest(unittest.TestCase):
    def reasons(self, first, second):
        lines, rejected = speech.check(first, second)
        self.assertEqual(lines, [])
        return {item["reason"] for item in rejected}

    def test_speech_is_kept_even_if_split_differently(self):
        first = [heard("What changes?", 2, 3.3), heard("Now they come back with a demo.", 3.3, 6)]
        second = [heard("what changes now they come back with a demo", 2, 6)]
        lines, rejected = speech.check(first, second)
        self.assertEqual((len(lines), rejected), (2, []))

    def test_invented_sentences_are_dropped(self):
        music = "The New York Times is a production of the U.S. Department of State."
        other = "The U.S. Department of Health and Health is a production of Health."
        self.assertEqual(
            self.reasons([heard(music, 0, 5)], [heard(other, 0, 7)]), {"the two runs heard different words"}
        )
        mixed = [heard(other, 0, 7), heard(music, 7, 12), heard(other, 12, 19), heard(other, 19, 26)]
        self.assertEqual(
            self.reasons([heard(music, start, start + 5) for start in (0, 5, 10)], mixed),
            {"the two runs heard different words"},
        )
        same = [heard("Thank you.", 0, 25.5, 0.8)]
        self.assertEqual(self.reasons(same, same), {"too few words for its length"})
        same = [heard("I'll see you next time.", 0, 8, 0.47)]
        self.assertEqual(self.reasons(same, same), {"low confidence"})
        same = [heard("*music*", 0, 1)]
        self.assertEqual(self.reasons(same, same), {"a sound label, not speech"})

    def test_uncertain_words_are_marked(self):
        item = speech.Heard(0, 2, [speech.Word("No", 0.95), speech.Word("Capicola?", 0.55)])
        [line], _ = speech.check([item], [item])
        self.assertEqual(line.text, "No Capicola?[?]")

    def test_word_pieces_are_joined(self):
        pieces = [("[_BEG_]", 0.9), (" Quick", 0.9), (" Sh", 0.8), ("are", 0.5), (".", 0.1), (" -", 0.1)]
        output = {"transcription": [{
            "offsets": {"from": 0, "to": 1500}, "tokens": [{"text": text, "p": p} for text, p in pieces],
        }]}  # fmt: skip
        [item] = speech.read_output(output)
        self.assertEqual([(word.text, word.confidence) for word in item.words], [("Quick", 0.9), ("Share.", 0.5)])

    def test_only_the_played_part_is_returned(self):
        lines = [speech.Line(0, 2, "a"), speech.Line(2, 4, "b"), speech.Line(4, 6, "c")]
        script = speech.Transcript("a.mp4", lines, [])
        self.assertEqual([line.text for line in script.between(2, 4)], ["b"])


if __name__ == "__main__":
    unittest.main()
