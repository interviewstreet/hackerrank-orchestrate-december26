"""Was the question answered, truthfully? Checks that evaluation/checks.py's arithmetic checks do not cover.

Written separately from agent/guard.py and reading the dataset only through checks.Records.
"""
from __future__ import annotations

import json
import re

_SPAN = re.compile(r"\b(\d{3,5})\s*(?:ms\s*)?(?:-|–|to|and)\s*(\d{3,5})\s*ms\b")
_PLAYS = re.compile(r"(?:\bplays?\b|\bplayed\b|\bplaying\b)[^.]{0,80}?\b(\d{3,5})\s*(?:ms\s*)?(?:-|–|to|and)\s*(\d{3,5})\s*ms",
                    re.I)
_OFFER = re.compile(r"\$\s?\d+|\d+\s?%|\b(?:meal deal|discount|cashback|coupon|sale|free)\b", re.I)
_EMPTY = "No creative change is recommended"


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9@#']+", (text or "").lower().replace("’", "'"))


def _grams(words: list[str], n: int) -> set[tuple]:
    return {tuple(words[i:i + n]) for i in range(len(words) - n + 1)}


def _craft(db, request: dict, rationale: str, cells: dict, ideas: list, campaign: list) -> list[str]:
    """Edits that are too short, incoherent, undo what was tested or ignore what the image shows."""
    problems = []
    copies = {a["ad_id"]: (a.get("ad_copy") or "").strip() for a in campaign}
    for rec in ideas:
        change, reason = rec.get("proposed_change", ""), rec.get("reason", "")
        copy = copies.get(rec.get("ad_variant_id"), "")
        first = re.split(r"(?<=[.?!])\s+|\n+", copy)[0]
        if re.search(r"\b(cut|trim|shorten)", change, re.I):
            for low, high in _SPAN.findall(change):
                if int(high) - int(low) < 3000:
                    problems.append(f"craft: a {(int(high) - int(low)) / 1000:.1f} s cut is too short for a message")
        moved = re.search(r"(?:Move(?: the sentence)?|Make) [‘'“](.+?)[’'”]\.? (?:to )?the first line", change)
        if moved and not first.startswith(moved.group(1)[:30]):
            if first.endswith("?"):
                problems.append("craft: puts a later sentence above the question it answers")
            added = [c for c in copies.values() if c and c != copy and copy.endswith(c)]
            if added:
                problems.append("craft: moves another sentence above the opening line that was tested")
        if first.endswith("?") and re.search(r"open the caption with [^.]*question", change, re.I):
            problems.append("craft: asks for a question opening the caption already has")
        if re.search(r"states its main point|structure of the peer opening", reason, re.I):
            problems.append("craft: names no concrete technique from the peer ad")

    # A signed note that rejects other-address artwork applies to every booking of the same photo.
    excluded = {db.ads[n["ad_id"]]["media_path"] for n in db.limits.values()
                if "another store address is excluded" in n["reason"] and n["reported_on"] <= request["as_of"]}
    for item in cells["allocations_json"]:
        if db.ads[item["ad_variant_id"]]["media_path"] in excluded and not re.search(r"top[- ]76%|76% crop", rationale
                + json.dumps(cells["creative_recommendations_json"])):
            problems.append(f"address: funds {item['ad_variant_id']} without saying the photo shows another address")
    if "either supplied caption" in request["question"] and "both supplied captions" not in rationale:
        problems.append("requirement: does not say what applies to either supplied caption")
    return problems


def check(db, request: dict, row: dict, cells: dict, brief: str) -> list[str]:
    problems: list[str] = []
    question, rationale = request["question"], row["rationale"]
    recs, comps = cells["creative_recommendations_json"], cells["comparisons_json"]
    ideas = [r for r in recs if r.get("element") != "signed placement cue"]
    cues = " ".join(r.get("proposed_change", "") for r in recs if r.get("element") == "signed placement cue").lower()
    for rec in ideas:
        for old in re.findall(r"\b(?:from|replace)\b[^‘'“\"]{0,60}[‘'“\"](.+?)[’'”\"]\s+(?:to|with)\b",
                              rec.get("proposed_change", ""), re.I):
            if old.strip(" .").lower() in cues:
                problems.append(f"creative: replaces '{old}', which a signed placement cue requires")
    campaign = [a for a in db.ads.values() if a["campaign_id"] == request["campaign_id"]]
    peers = [a for a in campaign if a.get("ad_source") == "peer"]
    own = " ".join([question, brief] + [f"{a.get('ad_copy') or ''} {a.get('cta') or ''} {a.get('brand') or ''}"
                                        for a in campaign if a.get("ad_source") != "peer"])
    peer_text = " ".join(f"{a.get('ad_copy') or ''} {a.get('cta') or ''}" for a in peers)

    for rec in ideas:
        change = rec.get("proposed_change", "")
        words = _words(change)
        # A. the request's own wording offered as an edit
        asked = _grams(_words(" ".join(s for s in re.split(r"(?<=[.?!])\s+", question)
                                       if re.match(r"(Can we|Count|Credit|Which|Use delivery)", s))), 6)
        typed = change
        for quoted in re.findall(r"(?<!\w)[‘'\"“](.{8,}?)[’'\"”](?!\w)", change):
            if any(quoted.rstrip(".") in (a.get("ad_copy") or "") for a in campaign if a.get("ad_source") != "peer"):
                typed = typed.replace(quoted, "")  # the client's own caption, quoted to keep it
        if re.search(r"engagement target|as requested by the client", change, re.I) or _grams(_words(typed), 6) & asked:
            problems.append("requirement: the creative change repeats the request instead of editing the ad")
        # B. competitor claims, endorsements, offers, product or partner names
        for peer in peers:
            brand = (peer.get("brand") or "").strip()
            if brand and re.search(rf"\b{re.escape(brand.split()[0])}\b", change, re.I) and brand not in own:
                problems.append(f"competitor: the change names the peer brand {brand}")
        copied = (_grams(words, 4) & _grams(_words(peer_text), 4)) - _grams(_words(own), 4)
        if copied:
            problems.append(f"competitor: the change copies peer wording '{' '.join(sorted(copied)[0])}'")
        borrowed = _grams(_words(peer_text), 3) - _grams(_words(own), 3)
        for quoted in re.findall(r"(?<!\w)[‘'\"“](.{8,}?)[’'\"”](?!\w)", change):
            said = _words(quoted)
            covered = {i + j for i in range(len(said) - 2) if tuple(said[i:i + 3]) in borrowed for j in range(3)}
            if covered and len(covered) * 2 >= len(said):
                problems.append(f"competitor: the change lifts the peer phrase '{quoted}'")
        names = set(re.findall(r"[@#]\w+|\b[A-Z][\w’']+(?:\s+[A-Z][\w’']+)+", peer_text))
        for name in names:
            if re.search(re.escape(name), change, re.I) and name.lower() not in own.lower():
                problems.append(f"competitor: the change uses the peer's name or claim '{name}'")
        for offer in _OFFER.findall(change):
            if offer.lower() not in own.lower():
                problems.append(f"competitor: the change states an offer the client has not: '{offer}'")

    # A signed clearance that locks the caption rules out editing it.
    for rec in ideas:
        notes = [n for (ad, scope_id), rows in db.notes_of.items() for n in rows
                 if ad == rec.get("ad_variant_id") and n["reported_on"] <= request["as_of"]
                 and any(s["scope_id"] == scope_id for s in db.by_case[request["case_id"]])]
        if "caption" in rec.get("element", "") and any(re.search(r"caption[^.]*unchanged", n["reason"]) for n in notes):
            problems.append(f"contradiction: edits the caption of {rec['ad_variant_id']}, which its signed clearance "
                            "requires unchanged")

    # C. what played, and what segments can show
    served = {}
    for scope in db.by_case[request["case_id"]]:
        for (ad, scope_id), rows in db.pair_deliveries.items():
            if scope_id == scope["scope_id"] and scope["eligible"]:
                ids = {d["delivery_id"] for d in rows if d["delivery_date"] <= request["as_of"]}
                parts = [s for s in db.segments.values()
                         if s["delivery_id"] in ids and s["reported_on"] <= request["as_of"]]
                if parts:
                    served[ad] = (min(s["segment_start_ms"] for s in parts), max(s["segment_end_ms"] for s in parts))
    for rec in ideas:
        window = served.get(rec.get("ad_variant_id"))
        text = f"{rec.get('proposed_change', '')} {rec.get('reason', '')}"
        if not window or not _SPAN.search(text):
            continue
        for low, high in _PLAYS.findall(rec.get("reason", "")):
            if (int(low), int(high)) != window and "within" not in rec.get("reason", "").lower():
                problems.append(f"served: states that {rec['ad_variant_id']} plays {low}-{high} ms; it served "
                                f"{window[0]}-{window[1]} ms")
        swap = re.search(r"\breplace\b[^.]*\bfootage from (\d{3,5})\s*(?:ms\s*)?(?:-|–|to|and)\s*(\d{3,5})",
                         rec.get("proposed_change", ""), re.I)
        if swap and window[0] <= int(swap[1]) and int(swap[2]) <= window[1]:
            problems.append(f"served: swaps in {swap[1]}-{swap[2]} ms, which the served clip already shows")
        if re.search(r"(?:lower|lowest|better)\s+cost[^.]*(?:portion|segment|video)|(?:portion|segment)[^.]*(?:lower|better) cost",
                     text, re.I):
            problems.append("served: credits a segment with cost performance that segments do not record")

    # D. unsound comparisons
    unsound = "not a fair comparison" in rationale
    if unsound and re.search(r"At equal spend of .*% more", rationale):
        problems.append("comparison: quotes an uplift figure from a comparison it calls unsound")
    reruns = [c for c in comps if c.get("status") == "proposed"]
    if unsound and re.search(r"rerun|different assignment|revise the comparison", question, re.I) and not reruns:
        problems.append("requirement: asks for a rerun design and none is proposed")
    excluded = {m for m in re.findall(r"(ad_\d+) in [^()]+?(?:\([^)]*\))? is left out because the delivered creative",
                                      rationale)}
    included = {a.get("ad_variant_id") for a in cells["allocations_json"]}
    for comp in reruns:
        for ad in excluded - included:
            if any(re.search(rf"\b{ad}\b", str(arm)) for arm in comp.get("arms", [])):
                problems.append(f"contradiction: proposes testing {ad}, which the same answer rules out on creative")

    # E and F. explicitly requested explanations
    if re.search(r"what evidence would change", question, re.I) and not re.search(r"would change", rationale, re.I):
        problems.append("requirement: does not say what evidence would change the decision")
    if re.search(r"wait for", question, re.I) and not re.search(r"\b[Ww]ait\b|[Nn]othing is pending", rationale):
        problems.append("requirement: does not say what to wait for")

    # G. a new brief addresses the named audience and rests on the client's results
    wanted = re.search(r"What should an? (.+?) see in the image", question)
    if wanted:
        text = " ".join(f"{r.get('proposed_change', '')} {r.get('reason', '')}" for r in ideas)
        audience = wanted.group(1).replace(" owner", "")
        if audience.lower() not in text.lower():
            problems.append(f"requirement: the brief does not address the {audience} audience")
        if not re.search(r"\$\d+(?:\.\d+)? (?:each|per)", text):
            problems.append("requirement: the brief cites no campaign result")

    problems += _craft(db, request, rationale, cells, ideas, campaign)

    # H. a requested creative answer left empty, in either wording
    if _EMPTY in rationale or any(r.get("element") == "no change" or "no single change could be supported"
                                  in r.get("proposed_change", "") for r in ideas):
        problems.append("requirement: a creative recommendation was required and none is given")
    return problems
