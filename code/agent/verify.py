"""Checks a drafted recommendation against what the sources actually contain, before it is used."""
from __future__ import annotations

import re

_QUOTED = re.compile(r"[“\"]([^“”\"]{6,})[”\"]|‘([^‘’]{6,})’")
_STAMP = re.compile(r"\b(\d\d):(\d\d(?:\.\d+)?)\b")
_MOTION = re.compile(r"\b(video|footage|clip)\b", re.I)
_VISUAL = re.compile(r"\b(video|footage|clip|image|photo|artwork|visual|scene)\b", re.I)


def _norm(text: str) -> str:
    return re.sub(r"\W+", " ", text.lower()).strip()


_OFFER = re.compile(r"\d+(?:\.\d+)?\s?%|\$\s?\d+|\b(?:discount|sale|cashback|coupon|free)\b", re.I)


def _figures(text: str) -> set[str]:
    """Numbers claimed in prose; record IDs and timestamps are references, not figures."""
    return set(re.findall(r"\d+", _STAMP.sub(" ", re.sub(r"[a-z-]+_\d+", " ", text))))


def quotes(text: str) -> list[str]:
    return [a or b for a, b in _QUOTED.findall(text or "")]


def problems(idea: dict, *, media_paths: str, window, sources: str, current_copy: str,
             client_text: str | None = None) -> list[str]:
    """`sources` is every text the drafter was given. Quotes of on-screen text in media cannot be checked here."""
    found: list[str] = []
    paths = [p for p in (media_paths or "").split("\n") if p.strip()]
    is_video = any(p.lower().endswith(".mp4") for p in paths)
    current = str(idea.get("current", ""))
    change = str(idea.get("proposed_change", ""))

    if re.search(r"(ad|video-segment|delivery)[-_]\d+", str(idea.get("element", ""))):
        found.append("element must be a plain name, not a record ID")
    prose = f"{change} {idea.get('reason', '')} {current}"
    if re.search(r"\b(segment|arm)\s+#?\d+", prose, re.I):
        found.append("refer to a portion of video by its times, never by a segment or arm number")
    proposed_times = set(re.findall(r"\b\d{4,}\b", change))
    if proposed_times and proposed_times == set(re.findall(r"\b\d{4,}\b", current)):
        found.append("proposes the portion of video that already plays, which changes nothing")
    now, then = ([int(n) for n in re.findall(r"\b\d{4,}\b", text)] for text in (current, change))
    if (len(now) >= 2 and len(then) >= 2 and re.search(r"\b(extend|include|add)\b", change, re.I)
            and min(now[:2]) <= min(then[-2:]) and max(then[-2:]) <= max(now[:2])):
        found.append("proposes adding a portion of video that already plays")
    new_figures = _figures(f"{change} {idea.get('reason', '')} {current}") - set(re.findall(r"\d+", sources))
    if new_figures:
        found.append(f"figures not present in the sources: {', '.join(sorted(new_figures))}")
    if client_text is not None:
        written = " ".join(str(idea.get(k, "")) for k in ("proposed_change", "headline", "scene", "cta"))
        client = re.sub(r"\s+", "", client_text.lower())
        borrowed = [o for o in _OFFER.findall(written)
                    if not re.search(rf"(?<![\d.]){re.escape(re.sub(chr(32), '', o.lower()))}", client)]
        if borrowed:
            found.append(f"offers the client has not stated: {', '.join(borrowed)}; never copy a peer's offer or price")
    if not paths and _VISUAL.search(current) and not re.search(r"\b(no|without|not)\b", current, re.I):
        found.append("the ad is text only, so the current state cannot describe an image or video")
    if paths and not is_video and (_MOTION.search(current) or _STAMP.search(f"{current} {idea.get('reference', '')}")):
        found.append("the ad is a still image, so it has no video or timestamps")
    if is_video and window:
        for minutes, seconds in _STAMP.findall(str(idea.get("reference", ""))):
            at = (int(minutes) * 60 + float(seconds)) * 1000
            if not window[0] - 100 <= at <= window[1] + 100:
                found.append(f"timestamp {minutes}:{seconds} is outside the portion that played")
    if not paths:
        haystack = _norm(sources)
        for quote in quotes(current):
            if _norm(quote) not in haystack:
                found.append(f"quoted as existing but not found in the sources: {quote[:60]}")
    # Keeping wording, or putting caption words on screen, is not adding words the ad already shows there.
    keeps = change.startswith("Keep") or re.search(r"screen|overlay|image|video|frame",
                                                   str(idea.get("element", "")), re.I)
    for quote in [] if keeps else quotes(change):
        if len(_norm(quote)) > 11 and _norm(quote) in _norm(current_copy):
            found.append(f"proposes adding wording the ad already shows: {quote[:60]}")
    return found
