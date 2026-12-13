"""The one screen every creative candidate passes: first drafts, advisor drafts, repairs and the fallback.

Numerical and offer claims, served-window timing, competitor and tested-wording rules, and whether what the
request asked for is actually there. A candidate with any problem is not used.
"""
from __future__ import annotations

import re

from . import guard, verify
from .data import Case, Pair, Store

MIN_CUT_MS = 3000
FALLBACK = "no change"
_EMOJI = re.compile("[\U0001F300-\U0001FAFF☀-➿]")
_FILLER = set("a an and at be by for from in into is it its of on or our the their this to up we with you your now "
              "here today see get".split())
_SPAN = re.compile(r"\b(\d+(?:\.\d+)?)\s*(?:ms\s*)?(?:-|–|to|and)\s*(\d+(?:\.\d+)?)\s*(ms|s|seconds)\b")
_CUT = re.compile(r"\b(cut|trim|shorten|plays? only|keeps? only)", re.I)
_REPLACED = re.compile(r"\b(?:from|replace)\b[^‘'“\"]{0,60}[‘'“\"](.+?)[’'”\"]\s+(?:to|with)\b", re.I)
_MUST_OPEN = re.compile(r"visible before (?:introducing|showing)|must (?:open|begin|start) (?:with|on)", re.I)
_AUDIENCE = re.compile(r"What should an? (.+?) see in the image")


def client_material(store: Store, case: Case) -> str:
    campaign = case.request["campaign_id"]
    ads = [a for a in store.ads.values() if a["campaign_id"] == campaign and a["ad_source"] != "peer"]
    return " ".join([case.request["question"], store.brief(campaign)]
                    + [f"{a['ad_copy'] or ''} {a['cta'] or ''} {a['brand'] or ''}" for a in ads])


def sources(store: Store, case: Case, lead: Pair, peer: str | None) -> dict[str, str]:
    """Source ID to the text it holds: what a claim about this ad may rest on."""
    request = case.request
    found = {"request": request["question"], f"brief:{request['campaign_id']}": store.brief(request["campaign_id"])}
    for ad_id in (lead.ad_id, peer):
        if ad_id:
            ad = store.ads[ad_id]
            found[ad_id] = f"caption: {ad['ad_copy'] or ''} | button: {ad['cta'] or ''} | media: {ad['media_path'] or ''}"
    for delivery_id in lead.delivery_ids:
        for part in store.segments.get(delivery_id, []):
            if part["reported_on"] <= request["as_of"]:
                found[part["segment_report_id"]] = (
                    f"{part['segment_start_ms']}-{part['segment_end_ms']} ms, {part['playbacks_at_start']} starts, "
                    f"{part['cta_clicks']} CTA clicks")
    for note in store.limits.get(lead.scope_id, []):
        if note["ad_id"] == lead.ad_id and note["reported_on"] <= request["as_of"]:
            found[note["limit_id"]] = note["reason"]
    return found


def check(store: Store, case: Case, lead: Pair, peer: str | None, idea: dict, constraints: dict) -> list[str]:
    """Why this candidate cannot be used; empty when it can."""
    change = str(idea.get("proposed_change") or "").strip()
    element = str(idea.get("element") or "").lower()
    reason = str(idea.get("reason") or "")
    ad = store.ads[lead.ad_id]
    copy = (ad["ad_copy"] or "").strip()
    first = re.split(r"(?<=[.?!])\s+|\n+", copy)[0]
    brief_case = case.spec["new_brief"]
    problems = []

    if element == FALLBACK:
        return ["requirement: no supported change was found, so the creative request is unanswered"]
    if len(change) < 20 or not reason.strip() or not str(idea.get("short_change") or "").strip():
        problems.append("requirement: the change, its short form and its reason must be specific and non-empty")

    # Numbers, offers, timestamps and media type, against every source the candidate may rest on.
    known = " ".join(sources(store, case, lead, peer).values()) + " " + " ".join(map(str, lead.window or ()))
    for segment in re.findall(r"\b(\d+)\b", known):
        known += f" {int(segment) / 1000:g}" if len(segment) >= 4 else ""
    current = re.match(r"Today: (.*?[.?!])(?:\s|$)", reason)
    problems += ["factual: " + p for p in verify.problems(
        {**idea, "current": idea.get("current") or (current.group(1) if current else "")},
        media_paths=ad["media_path"], window=lead.window, sources=known, current_copy=copy,
        client_text=client_material(store, case))]

    written = change  # the client's own caption, quoted to keep or reuse it, is not the request's wording
    for quoted in guard._QUOTED.findall(change):
        if quoted.rstrip(".") in copy:
            written = written.replace(quoted, "")
    if guard.echoes_request(written, case.request["question"]):
        problems.append("requirement: repeats the request instead of editing the ad")
    if guard.takes_from_competitor(store, case, change):
        problems.append("factual: uses a competitor's words, names or offer")
    if guard.misstates_video(store, case, lead, {"proposed_change": change, "reason": reason}):
        problems.append("factual: misstates what played or what segments can show")
    if constraints.get("caption_locked") and "caption" in element:
        problems.append("factual: the signed clearance requires the caption unchanged")
    own = set(guard._words(client_material(store, case)))
    existing = " ".join(guard._words(str(idea.get("existing") or "")))  # what the creative shows now
    for quoted in guard._QUOTED.findall(change):
        if existing and " ".join(guard._words(quoted)) in existing:
            continue
        unknown = [w for w in guard._words(quoted) if w not in own and w not in _FILLER]
        if len(unknown) > 1:
            problems.append(f"factual: quoted text '{quoted}' adds words the client never used: {', '.join(unknown)}")
    if _EMOJI.search(change) and not (peer and _EMOJI.search((store.ads[peer]["ad_copy"] or "")[:40])):
        problems.append("factual: adds an emoji with no source for it")

    # Clock times anywhere in the text, not only in the reference, must fall inside what played.
    if lead.window and ".mp4" in (ad["media_path"] or ""):
        for minutes, seconds in verify._STAMP.findall(f"{change} {reason}"):
            at = (int(minutes) * 60 + float(seconds)) * 1000
            if not lead.window[0] - 100 <= at <= lead.window[1] + 100:
                problems.append(f"temporal: the time {minutes}:{seconds} is outside the served window")

    cue = " ".join(guard._words(str(constraints.get("signed_cue_to_keep") or "")))
    for old in _REPLACED.findall(change):
        if cue and " ".join(guard._words(old)) in cue:
            problems.append(f"requirement: replaces '{old}', which the signed clearance requires; keep it and change "
                            "something else")

    opening = _MUST_OPEN.search(str(constraints.get("_condition") or ""))

    # What played: cuts must be served footage and long enough to say something.
    spans = []
    if _CUT.search(change):
        for low, high, unit in _SPAN.findall(change):
            scale = 1 if unit == "ms" else 1000
            spans.append((float(low) * scale, float(high) * scale))
    if isinstance(idea.get("cut_window_ms"), list) and len(idea["cut_window_ms"]) == 2:
        spans.append(tuple(idea["cut_window_ms"]))
    if opening and lead.window and any(low > lead.window[0] + 250 for low, _ in spans):
        problems.append("requirement: the signed clearance requires the opening to be seen first; do not cut it")
    for low, high in spans:
        if not lead.window or low < lead.window[0] - 50 or high > lead.window[1] + 50:
            problems.append(f"temporal: {low:.0f}-{high:.0f} ms is outside the served window {lead.window}")
        elif high - low < MIN_CUT_MS:
            problems.append(f"temporal: a {(high - low) / 1000:.1f} s cut is too short to carry the message")

    # Coherence and what was already tested.
    moved = re.search(r"(?:Move(?: the sentence)?|Make) [‘'“](.+?)[’'”]\.? (?:to )?the first line", change)
    if moved and first.endswith("?") and not first.startswith(moved.group(1)[:30]):
        problems.append("requirement: puts a later sentence above the question it answers")
    if "caption" in element and first.endswith("?") and re.search(
            r"\b(open|start|lead)\w*\b[^.]*\bquestion\b", change, re.I):
        problems.append("requirement: the caption already opens with a question")
    line = constraints.get("tested_line")
    if line and "caption" in element and not re.search(r"\bkeep\b[^.]*\bfirst\b", change, re.I):
        problems.append(f"requirement: the tested opening line must stay first: {line}")

    # What the request asked for.
    if peer:
        borrowed = str(idea.get("peer_detail") or "")
        peer_words = set(guard._words(store.ads[peer]["ad_copy"] or "")) - own
        cited = f"{idea.get('reference', '')} {reason} {change}"
        if not (len(borrowed) >= 15 or "peer" in cited.lower() or peer_words & set(guard._words(cited))):
            problems.append("requirement: no technique from the peer ad is named")
        if re.search(r"main point|structure of the", f"{change} {borrowed} {reason}", re.I):
            problems.append("requirement: the borrowed technique is too generic to act on")
    audience = _AUDIENCE.search(case.request["question"])
    if brief_case and audience:
        if audience.group(1).replace(" owner", "").lower() not in f"{change} {reason}".lower():
            problems.append(f"requirement: the brief does not address the {audience.group(1)}")
    return problems


def unanswered(case: Case, rationale: str, recommendations: list, comparisons: list, needs_creative: bool) -> list[str]:
    """What the request asked for that the assembled response does not contain."""
    question = case.request["question"]
    missing = []
    ideas = [r for r in recommendations if r["element"] != "signed placement cue"]
    if needs_creative and not any(r["element"] != FALLBACK for r in recommendations):
        missing.append("unanswered: a creative recommendation is required and none passed the screen")
    elif any(r["element"] == FALLBACK for r in ideas):
        missing.append("unanswered: the creative request fell back to no change")
    if re.search(r"what evidence would change", question, re.I) and "would change" not in rationale:
        missing.append("unanswered: what evidence would change the decision")
    if re.search(r"wait for", question, re.I) and not re.search(r"\b[Ww]ait\b|[Nn]othing is pending", rationale):
        missing.append("unanswered: what to wait for")
    if ("not a fair comparison" in rationale and re.search(r"rerun|different assignment|revise the comparison",
                                                          question, re.I)
            and not any(c.get("status") == "proposed" for c in comparisons)):
        missing.append("unanswered: the requested rerun design")
    if "either supplied caption" in question and "both supplied captions" not in rationale:
        missing.append("unanswered: what applies to either supplied caption")
    return missing
