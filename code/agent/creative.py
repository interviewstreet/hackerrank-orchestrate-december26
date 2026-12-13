"""What an ad shows. The descriptions come from the models in describe.py and are looked up here by file and served clip."""

import re

from . import llm
from .text import clock

STORE = llm.LIBRARY / "media_facts.json"
FACTS = llm.load(STORE, {})
MIN_VISIBLE_MS = 500


def media_key(ad):
    return "\n".join(p for p in (ad.get("media_path") or "").split("\n") if p) or None


def facts_key(ad, window=None):
    k = media_key(ad)
    return f"{k}@{window[0]}-{window[1]}" if k and window else k


def facts(ad, window=None):
    """The description of the served clip if there is one, else of the whole file. None for a text-only ad."""
    k = media_key(ad)
    if not k:
        return None
    video = k.endswith(".mp4")
    return (
        FACTS.get(facts_key(ad, window))
        or FACTS.get(k)
        or {
            "kind": "video" if video else "image",
            "summary": "media that has not been described yet",
            "printed_text": "",
            **({"timeline": []} if video else {}),
        }
    )


def printed_address(ad):
    """{"text", "town", "where"} of an address printed on the artwork, or None."""
    return (facts(ad) or {}).get("printed_address")


def served_window(line):
    if not line.segments:
        return None
    return line.segments[0]["segment_start_ms"], max(s["segment_end_ms"] for s in line.segments)


def moments(ad, window=None):
    """The timeline rows that a viewer of the served clip could see."""
    a, b = window or (0, 10**9)
    return [r for r in (facts(ad, window) or {}).get("timeline", []) if min(b, r["end_ms"]) - max(a, r["start_ms"]) >= MIN_VISIBLE_MS]


def first_line(ad):
    c = (ad["ad_copy"] or "").strip().split("\n")[0]
    m = re.match(r"(.+?[.?!।])(\s|$)", c)
    return m[1] if m else c


def describe(ad, window=None):
    f = facts(ad, window)
    if f is None:
        return "text-only ad"
    rows = moments(ad, window)
    return rows[0]["shows"] if rows else f["summary"]


def stamp(row, window=None):
    a, b = window or (0, 10**9)
    return f"{clock(max(a, row['start_ms']))}–{clock(min(b, row['end_ms']))}"
