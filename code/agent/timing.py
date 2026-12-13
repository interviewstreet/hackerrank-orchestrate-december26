"""Cited time ranges against frame-verified on-screen intervals (observations.json). No model calls.

A range about a recorded element that overruns its interval by a small slip is narrowed to the interval. Only elements
someone has checked frame by frame are covered: a scene cut alone does not show when a text or object appears.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

OBSERVATIONS = json.loads((Path(__file__).parent / "observations.json").read_text(encoding="utf-8"))
FIELDS = ("proposed_change", "short_change", "reference", "reason")
RANGE = re.compile(r"(\d\d):(\d\d(?:\.\d+)?)(\s*(?:-|–|—|to|and)\s*)(\d\d):(\d\d(?:\.\d+)?)")
SLIP_MS = 2000  # a larger disagreement is not a timing slip and is left for a person


def clock(ms: int) -> str:
    tenths = (ms + 50) // 100
    return f"{tenths // 600:02d}:{tenths % 600 / 10:04.1f}"


def ranges(text: str):
    """(match, start_ms, end_ms) for each time range, skipping figures quoted from delivery records."""
    for match in RANGE.finditer(text):
        sentence = text[text.rfind(". ", 0, match.start()) + 1:].split(". ")[0]
        if re.search(r"segment|clicks", sentence, re.I):
            continue
        a, b = (int(round((int(m) * 60 + float(s)) * 1000)) for m, s in
                ((match[1], match[2]), (match[4], match[5])))
        yield match, a, b


def overruns(a: int, b: int, seen: list[int]) -> bool:
    low, high = seen
    overlaps = a < high and b > low
    return overlaps and (a < low - 50 or b > high + 50) and low - a <= SLIP_MS and b - high <= SLIP_MS


def covering(ad_id: str, text: str) -> list[dict]:
    return [o for o in OBSERVATIONS if o["ad_id"] == ad_id and any(m in text.lower() for m in o["mentions"])]


def reconcile(ad_id: str, idea: dict) -> tuple[dict, list[dict]]:
    """The idea with overrunning ranges narrowed, and what was changed."""
    found = covering(ad_id, " ".join(str(idea.get(f) or "") for f in FIELDS))
    fixed, changes = dict(idea), []
    for field in FIELDS:
        text = fixed.get(field)
        if not isinstance(text, str):
            continue
        for seen in found:
            for match, a, b in reversed(list(ranges(text))):
                if not overruns(a, b, seen["visible_ms"]):
                    continue
                low, high = seen["visible_ms"]
                new = clock(max(a, low)) + match[3] + clock(min(b, high))
                changes.append({"field": field, "element": seen["element"], "was": match[0], "now": new})
                text = text[:match.start()] + new + text[match.end():]
        fixed[field] = text
    return fixed, changes
