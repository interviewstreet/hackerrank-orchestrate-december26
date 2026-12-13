"""Writes down what is said in the videos, on this computer, with whisper.cpp.

The tool invents sentences when it hears only music, sometimes with high confidence.
So each video is transcribed twice with different settings, and a sentence is kept only
if both runs agree, the confidence is good and the speaking speed is possible.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
import threading
from dataclasses import asdict, dataclass
from difflib import SequenceMatcher
from pathlib import Path

from . import config
from .media import MediaError, _run, file_hash

MIN_AGREEMENT = 0.8  # share of the words that the second run also heard
MIN_CONFIDENCE = 0.7  # average over the sentence
MIN_WORDS_PER_SECOND = 0.5
CERTAIN_WORD = 0.6  # words below this are marked with [?]
RUNS = (("-l", "auto"), ("-l", "en", "-sns"))


@dataclass(frozen=True)
class Word:
    text: str
    confidence: float


@dataclass(frozen=True)
class Heard:
    """One sentence as the tool heard it, before any check."""

    start_s: float
    end_s: float
    words: list[Word]

    @property
    def text(self) -> str:
        return " ".join(word.text for word in self.words)

    @property
    def confidence(self) -> float:
        return sum(word.confidence for word in self.words) / len(self.words)


@dataclass(frozen=True)
class Line:
    """A checked sentence. Words marked [?] may be wrong and must not be quoted."""

    start_s: float
    end_s: float
    text: str


@dataclass(frozen=True)
class Transcript:
    file: str
    lines: list[Line]
    rejected: list[dict[str, str]]

    def between(self, start_s: float, end_s: float) -> list[Line]:
        """Return the lines that viewers could hear in part of the video."""
        return [line for line in self.lines if line.start_s < end_s and line.end_s > start_s]


def _plain(text: str) -> str:
    return re.sub(r"[^\w']", "", text.lower())


def read_output(output: dict) -> list[Heard]:
    """Join the tool's word pieces into words. A piece that starts with a space starts a word."""
    heard = []
    for part in output["transcription"]:
        pieces: list[tuple[str, float]] = []
        for token in part["tokens"]:
            text, confidence = token["text"], token["p"]
            if text.startswith("[_"):
                continue  # a timing mark, not a word
            if pieces and not text.startswith(" "):
                before, lowest = pieces[-1]
                # Punctuation says nothing about how well the word was heard.
                pieces[-1] = (before + text, min(lowest, confidence) if _plain(text) else lowest)
            else:
                pieces.append((text, confidence))
        words = [Word(text.strip(), confidence) for text, confidence in pieces if _plain(text)]
        if words:
            heard.append(Heard(part["offsets"]["from"] / 1000, part["offsets"]["to"] / 1000, words))
    return heard


def check(first: list[Heard], second: list[Heard]) -> tuple[list[Line], list[dict[str, str]]]:
    """Keep the sentences that pass every check, and say why the others were dropped."""
    ours = [_plain(word.text) for item in first for word in item.words]
    theirs = [_plain(word.text) for item in second for word in item.words]
    matcher = SequenceMatcher(None, ours, theirs, autojunk=False)
    # On music, both runs repeat invented sentences, so some of them match by chance.
    same_overall = matcher.ratio() >= MIN_AGREEMENT
    agreed: set[int] = set()
    for block in matcher.get_matching_blocks():
        agreed.update(range(block.a, block.a + block.size))

    lines, rejected, position = [], [], 0
    for item in first:
        count = len(item.words)
        shared = sum(index in agreed for index in range(position, position + count)) / count
        position += count
        reason = None
        if {_plain(word.text) for word in item.words} == {"music"}:
            reason = "a sound label, not speech"
        elif not same_overall or shared < MIN_AGREEMENT:
            reason = "the two runs heard different words"
        elif item.confidence < MIN_CONFIDENCE:
            reason = "low confidence"
        elif count / max(item.end_s - item.start_s, 0.1) < MIN_WORDS_PER_SECOND:
            reason = "too few words for its length"
        if reason:
            rejected.append({"text": item.text, "reason": reason})
            continue
        marked = [word.text if word.confidence >= CERTAIN_WORD else f"{word.text}[?]" for word in item.words]
        lines.append(Line(item.start_s, item.end_s, " ".join(marked)))
    return lines, rejected


_LISTENING = threading.Lock()  # two cases may need the same transcript at the same time


def transcribe(dataset: Path, file: str) -> Transcript:
    """Return the checked transcript of a video. It is made once, then reused."""
    path = dataset / file
    saved = config.TRANSCRIPTS_DIR / f"{file_hash(path)[:16]}.json"
    with _LISTENING:
        if not saved.is_file():
            if not config.SPEECH_MODEL.is_file():
                raise MediaError(f"The speech model is missing: {config.SPEECH_MODEL}. See README.md.")
            with tempfile.TemporaryDirectory() as folder:
                sound = Path(folder) / "sound.wav"
                _run("ffmpeg", "-v", "error", "-i", path, "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", sound)
                runs = []
                for number, options in enumerate(RUNS):
                    out = Path(folder) / f"run{number}"
                    _run("whisper-cli", "-m", config.SPEECH_MODEL, "-f", sound, *options, "-ojf", "-of", out, "-np")
                    text = out.with_suffix(".json").read_text(encoding="utf-8", errors="replace")
                    runs.append([asdict(item) for item in read_output(json.loads(text))])
            saved.parent.mkdir(parents=True, exist_ok=True)
            temporary = saved.with_suffix(".tmp")
            temporary.write_text(json.dumps({"file": file, "runs": runs}, ensure_ascii=False, indent=1), encoding="utf-8")
            os.replace(temporary, saved)

    runs = [
        [Heard(item["start_s"], item["end_s"], [Word(**word) for word in item["words"]]) for item in run]
        for run in json.loads(saved.read_text(encoding="utf-8"))["runs"]
    ]
    lines, rejected = check(*runs)
    return Transcript(file, lines, rejected)
