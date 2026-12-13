"""Rules that reject a drafted creative idea: it repeats the request, adopts a competitor's words, names, offers or
partners, misstates what played, or is missing. agent/advisor.py then drafts from the served creative.
"""
from __future__ import annotations

import re

from .data import Case, Pair, Store

_OFFER = re.compile(r"\$\s?\d+|\d+\s?%|\b(?:meal deal|discount|cashback|coupon|sale|free)\b", re.I)
_SPAN = re.compile(r"\b(\d{3,5})\s*(?:ms\s*)?(?:-|–|to|and)\s*(\d{3,5})\s*ms\b")
_PLAYS = re.compile(r"\bplay(?:s|ed|ing)?\b[^.]{0,80}?" + _SPAN.pattern, re.I)
_SWAP = re.compile(r"\breplace\b[^.]*\bfootage from " + _SPAN.pattern, re.I)
# No space just inside either mark and no new opening mark in between, so two quotes are never joined into one.
_QUOTED = re.compile(r"(?<!\w)[‘'\"“](?!\s)((?:(?!\s[‘'\"“]\S).){8,}?)(?<!\s)[’'\"”](?!\w)")
_ECHO = re.compile(r"engagement target|as requested by the client", re.I)


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9@#']+", (text or "").lower().replace("’", "'"))


def _grams(words: list[str], n: int) -> set[tuple]:
    return {tuple(words[i:i + n]) for i in range(len(words) - n + 1)}


def _ads(store: Store, case: Case, peer: bool) -> list[dict]:
    return [a for a in store.ads.values()
            if a["campaign_id"] == case.request["campaign_id"] and (a["ad_source"] == "peer") == peer]


def _visible(store: Store, pair: Pair, as_of: str) -> list[dict]:
    return [s for d in pair.delivery_ids for s in store.segments.get(d, []) if s["reported_on"] <= as_of]


def echoes_request(change: str, question: str) -> bool:
    asked = " ".join(s for s in re.split(r"(?<=[.?!])\s+", question)
                     if re.match(r"(Can we|Count|Credit|Which|Use delivery)", s))
    return bool(_ECHO.search(change) or _grams(_words(change), 6) & _grams(_words(asked), 6))


def _lifts_phrase(change: str, theirs: str, own: str) -> bool:
    """A quoted line at least half made of a peer's three-word run that the client never used."""
    borrowed = _grams(_words(theirs), 3) - _grams(_words(own), 3)
    for quoted in _QUOTED.findall(change):
        words = _words(quoted)
        covered = {i + j for i in range(len(words) - 2) if tuple(words[i:i + 3]) in borrowed for j in range(3)}
        if covered and len(covered) * 2 >= len(words):
            return True
    return False


def takes_from_competitor(store: Store, case: Case, change: str) -> bool:
    peers = _ads(store, case, True)
    own = " ".join([case.request["question"], store.brief(case.request["campaign_id"])]
                   + [f"{a['ad_copy'] or ''} {a['cta'] or ''} {a['brand'] or ''}" for a in _ads(store, case, False)])
    theirs = " ".join(f"{a['ad_copy'] or ''} {a['cta'] or ''}" for a in peers)
    for brand in {(a["brand"] or "").strip() for a in peers} - {""}:
        if re.search(rf"\b{re.escape(brand.split()[0])}\b", change, re.I) and brand not in own:
            return True
    if (_grams(_words(change), 4) & _grams(_words(theirs), 4)) - _grams(_words(own), 4):
        return True
    if _lifts_phrase(change, theirs, own):
        return True
    names = set(re.findall(r"[@#]\w+|\b[A-Z][\w’']+(?:\s+[A-Z][\w’']+)+", theirs))
    if any(re.search(re.escape(n), change, re.I) and n.lower() not in own.lower() for n in names):
        return True
    return any(o.lower() not in own.lower() for o in _OFFER.findall(change))


def misstates_video(store: Store, case: Case, lead: Pair, idea: dict) -> bool:
    segments = _visible(store, lead, case.request["as_of"])
    text = f"{idea['proposed_change']} {idea['reason']}"
    if not segments or not lead.window or not _SPAN.search(text):
        return False
    if any((int(a), int(b)) != lead.window for a, b in _PLAYS.findall(idea["reason"])):
        return True
    # Swapping in footage that the served clip already shows is not an edit.
    if any(lead.window[0] <= int(a) and int(b) <= lead.window[1] for a, b in _SWAP.findall(idea["proposed_change"])):
        return True
    return bool(re.search(r"(?:portion|segment|video)[^.]*(?:lower|better) cost|(?:lower|better) cost[^.]*"
                          r"(?:portion|segment|video)", text, re.I))


def rejected(store: Store, case: Case, lead: Pair, idea: dict | None) -> bool:
    """Whether the first draft must be replaced."""
    if case.spec["new_brief"] and re.search(r"What should an? (.+?) see", case.request["question"]):
        return True  # that brief must be built for the named audience and rest on the client's results
    if not idea:
        return True
    change = idea["proposed_change"]
    return (echoes_request(change, case.request["question"]) or takes_from_competitor(store, case, change)
            or misstates_video(store, case, lead, idea))
