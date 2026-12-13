"""Whether the creative that was served meets a placement requirement."""

import re

from .. import creative as C, guard
from ..text import cap1, join, language, usd
from .comparisons import ad_diff, add_analyzed, analyzed, lift_text
from .experiments import end, lower, propose
from .sentences import fund_sentence, funded_detail, leftover, loc, perf, rejected, sec, standard_tail


def cue_check(p, ln, cue):
    """A cue names one of the client's creatives, so the viewer also gets the copy of the other candidates."""
    return ln.ad, cue, None, tuple(sorted({x.ad["ad_copy"] or "" for x in p.elig if x.ad_id != ln.ad_id}))


def look(p, asks):
    """Which ads meet the requirement. `asks` is [(line, requirement, window, rivals)].

    Two checks have to agree before money can go to an ad: the models that viewed the media with the requirement in hand, and a
    model that read a description written without it. When that leaves no ad, or more than one for a cue that names a single
    creative, a stronger model compares the ads side by side. If it cannot be asked, an unconfirmed ad stays out.
    """
    out = []
    for ln, requirement, window, rivals in asks:
        seen, read = p.looks(ln.ad, requirement, window, rivals), p.reads(ln.ad, requirement, window, rivals)
        most = re.search(r"maximum (\d+)-second", requirement)
        long = bool(most and window and window[1] - window[0] > 1000 * int(most[1]))
        how = {"decided_by": "viewers and description reader" if seen and read else "nothing, because a check is missing"}
        if seen:
            how.update(viewed_by=seen["by"], votes=seen["votes"], vision_meets=seen["meets"], seen=seen["seen"])
        if read:
            how.update(read_by=read["model"], description_meets=read["meets"], shown=read["shown"])
        if seen and read:
            how["checks_agree"] = seen["meets"] == read["meets"]
        out.append(
            {
                "ln": ln,
                "window": window,
                "long": long,
                "read": read,
                "how": how,
                "ok": bool(seen and read and seen["meets"] and read["meets"]) and not long,
            }
        )
    good = sum(o["ok"] for o in out)
    if len(out) > 1 and (good == 0 or good > 1 and asks[0][3]):
        pick = p.pick([(o["ln"].ad, o["window"]) for o in out], asks[0][1], bool(asks[0][3]))
        if pick:
            for o in out:
                o["ok"] = o["ln"].ad_id in pick["ads"] and not o["long"]
                o["how"].update(decided_by="side-by-side comparison", compared_by=pick["model"], why=pick["why"])
    for o in out:
        rows = C.moments(o["ln"].ad, o["window"])
        n = o["read"]["moment"] if o["read"] else -1
        full = (C.facts(o["ln"].ad, o["window"]) or {}).get("timeline", [])
        o["row"] = full[n] if 0 <= n < len(full) and full[n] in rows else None
        o["shown"] = o["read"]["shown"] if o["read"] else C.describe(o["ln"].ad, o["window"])
    return out


def pilot_case(p):
    return "comparison actually establish" in p.q or any(
        "pilot audit" in r["assignment_method"] for _, rows, _ in analyzed(p) for r in rows
    )


def looks_needed(p, intent):
    """The (ad, requirement, window) checks this case will ask the vision models."""
    if intent == "placement_cue" and p.ask.get("required_cue"):
        return [cue_check(p, ln, p.ask["required_cue"]) for ln in p.elig]
    if intent == "placement_handoff":
        pilot = pilot_case(p)
        return [(ln.ad, signed_requirement(ln.limit["reason"]), C.served_window(ln) if pilot else None) for ln in p.elig if ln.limit]
    return []


def signed_requirement(t):
    t = re.sub(
        r"^(Cross-check this unit against the same placement sign-off|Signed trafficking handoff for both trial variants in this placement)\. ",
        "",
        t,
    )
    for cut in (" The approved package uses", " Apply the limit to the footage", " Check the media as served"):
        t = t.split(cut)[0]
    return guard.quotable(t.strip())


def h_cue(p):
    p.kind = "placement_cue"
    cue = p.ask["required_cue"]
    ok = {}
    for o in look(p, [(ln, cue, None, cue_check(p, ln, cue)[3]) for ln in p.elig]):
        ln, good = o["ln"], o["ok"]
        ok[id(ln)] = good
        p.note("placement_cue", cue=cue, ad_id=ln.ad_id, meets=good, **o["how"])
        if not good:
            p.why[ln] = (
                f"{cap1(ln.ad_id)} in {loc(ln)} does not use the approved creative, so it cannot run here even though {sec(p, ln)}."
                if ln.ok
                else None
            )
    p.keep = lambda ln: ok[id(ln)]
    p.fund()
    ln = p.funded()[0] if p.alloc else next((x for x in p.elig if ok[id(x)]), None)
    p.say += [fund_sentence(p)] + funded_detail(p)
    if ln is None:
        return unconfirmed(p, cue)
    ad = ln.ad
    shown = C.describe(ad)
    f = C.facts(ad)
    line = C.first_line(ad)
    txt = " / ".join((ad["ad_copy"] or "").split("\n")) if f is None else line
    p.recs.append(
        {
            "ad_variant_id": ad["ad_id"],
            "element": "approved creative",
            "proposed_change": f"Keep as shipped: “{txt}”"
            + ("" if f is None else f" with {shown[0].lower() + shown[1:] if f['kind'] == 'video' else 'this image: ' + shown}"),
            "reference": (f"{C.stamp(f['timeline'][0])}, " if f and f.get("timeline") else "") + f"copy “{line}”",
            "reason": f"The placement requires {cue}.",
            "source_id": ad["ad_id"],
        }
    )
    p.ref(ad["ad_id"], f"Meets the cue “{cue}”. {shown if f else 'Text reads “' + txt + '”'}")
    p.say.append(f"Keep the {cue} visible, because the placement depends on it.")
    printed = C.printed_address(ad)
    if printed and loc(ln).lower() not in printed["text"].lower():
        p.recs.append(
            {
                "ad_variant_id": ad["ad_id"],
                "element": "address printed on the image",
                "proposed_change": "Replace or crop out the printed address before any new version ships.",
                "reference": f"{cap1(printed['where'])} reads “{printed['text']}”",
                "reason": f"This placement is in {loc(ln)}, so the two locations conflict.",
                "source_id": ad["ad_id"],
            }
        )
        p.say.append(
            f"Have the client confirm the image first: its printed address is in {printed['town']}, while the ad runs for {loc(ln)}."
        )
    propose(p, ln)
    q = p.ask["creative_question"]
    p.say.append(f"On “{q}” there is no finished test yet, so try it as one change with the approved cue held fixed.")
    p.say += [s for s in standard_tail(p, 2) if s] + [leftover(p)]


def unconfirmed(p, requirement):
    """No ad could be confirmed, so nothing runs and a person has to look."""
    p.say.append(
        f"No ad has been confirmed to show what the placement requires: “{requirement.strip().rstrip('.')}.” Have a person check the creatives before any money goes in."
    )
    p.ref(p.elig[0].ad_id, "The creative has not been confirmed against the placement requirement.")


# ---- signed placement handoff ----
def h_handoff(p):
    pilot = pilot_case(p)
    p.kind = "placement_handoff"
    got = {}
    for o in look(p, [(ln, signed_requirement(ln.limit["reason"]), C.served_window(ln) if pilot else None, ()) for ln in p.elig]):
        got[id(o["ln"])] = o
        p.note(
            "placement_requirement",
            requirement=signed_requirement(o["ln"].limit["reason"]),
            ad_id=o["ln"].ad_id,
            served_window_ms=o["window"],
            too_long=o["long"],
            meets=o["ok"],
            **o["how"],
        )
    p.keep = lambda ln: got[id(ln)]["ok"]
    ready = next((ln for ln in p.elig if got[id(ln)]["ok"]), None)
    other = next((ln for ln in p.elig if not got[id(ln)]["ok"]), None)
    p.fund()
    if ready is None:
        p.say.append(fund_sentence(p))
        return unconfirmed(p, signed_requirement(p.elig[0].limit["reason"]))
    ad, won = ready.ad, got[id(ready)]
    req_text = signed_requirement(ready.limit["reason"])
    shown, row, w = lower(won["shown"]), won["row"], won["window"]
    stamp = C.stamp(row, w) if row else None
    p.say.append(fund_sentence(p) if p.alloc else f"Reserve nothing today and keep {usd(p.budget)} open.")
    p.say.append(f"The signed note in force requires: {req_text}")
    vis = f"{cap1(ready.ad_id)} meets it" + (f" at {stamp}" if stamp else "") + end(f" with {shown}")
    p.say.append(vis)
    p.say += funded_detail(p, named=True) if p.alloc else [rejected(p, ready)]
    if other:
        lost = got[id(other)]
        ow, rs = lost["window"], lost["shown"]
        cheaper = other.cpo and ready.cpo and other.cpo < ready.cpo - 0.005
        p.why[other] = (
            f"{cap1(other.ad_id)} does not meet the requirement"
            + (f", so its lower {usd(other.cpo)} per {p.ev1} cannot win this slot" if cheaper else "")
            + (
                f". It ran {C.clock(ow[0])}–{C.clock(ow[1])}, which is too long for the slot."
                if lost["long"]
                else end((". It ran " if pilot else ". It shows ") + lower(rs))
            )
        )
        p.say.append(p.why[other])
        p.ref(other.ad_id, end(f"Does not meet the current placement note. It shows {lower(rs)}"))
        if other.limit:
            p.ref(other.limit["limit_id"], f"Same signed requirement applied to {other.ad_id}.")
    p.ref(ready.limit["limit_id"], "In-force placement note: " + req_text)
    p.ref(ad["ad_id"], end(f"Meets the note. It shows {shown}" + (f" at {stamp}" if stamp else "")))
    for ln in p.elig:
        for s in ln.segments:
            p.ref(s["segment_report_id"], f"{ln.ad_id} served {C.clock(s['segment_start_ms'])}–{C.clock(s['segment_end_ms'])}.")
    seg = next((s for s in ready.segments if row and s["segment_start_ms"] < row["end_ms"] and s["segment_end_ms"] > row["start_ms"]), None)
    p.recs.append(
        {
            "ad_variant_id": ad["ad_id"],
            "element": "approved cue",
            "proposed_change": f"Keep {shown}" + ("." if "button" in shown else ", and leave the delivered caption and button unchanged."),
            "reference": f"{stamp}, {shown}" if stamp else cap1(shown),
            "reason": "The signed placement note requires it.",
            "source_id": seg["segment_report_id"] if seg else ad["ad_id"],
        }
    )
    if pilot:
        for tid, trows, arms in analyzed(p):
            if len(arms) < 2:
                continue
            a, b = arms[sorted(arms)[0]][0], arms[sorted(arms)[1]][0]
            diff = ad_diff(a, b)
            wins = (
                "The result covers the served presentations as whole packages"
                + (
                    f", because the {join(diff)} {'both' if len(diff) == 2 else 'all'} changed"
                    if len(diff) > 1
                    else f". Only the {diff[0]} changed" if diff else ""
                )
                + "."
            )
            add_analyzed(p, tid, trows, arms, wins)
            p.say.append(f"{lift_text(p, a, b)} in the randomized pilot. {wins}")
    if pilot or "later" in p.q or "refresh" in p.q or "test" in p.q:
        vis_ok = not pilot and "video segment report" in p.q
        if propose(p, ready, visual=vis_ok) and not pilot and p.alloc:
            pass


def h_crop(p):
    """The account allows an image only if it prints the right address or none. A signed crop may remove a wrong one."""
    p.kind = "address_check"
    crop = re.search(r"display only the top (\d+%) of the image", p.q)
    img = p.elig[0]
    printed, town = C.printed_address(img.ad), loc(img)
    wrong = bool(printed) and town.lower() not in printed["text"].lower()
    if wrong and not crop:
        p.keep = lambda ln: False
    p.fund()
    for tid, rows, arms in analyzed(p):
        if len(arms) > 1:
            a, b, diff = add_analyzed(p, tid, rows, arms)
            what = diff[0].split(" (")[0]
            p.comps[-1]["finding"] += (
                f" The storefront image was the same in both arms, so the test isolates the {what} for this {town} cohort."
                if len(diff) == 1
                else " Several things changed, so the result covers the whole ad."
            )
    new = language(b.ad["ad_copy"] or "", b.scope["language"])
    p.note("image_address", address=printed and printed["text"], matches_location=not wrong, crop_removes_address=bool(crop))
    p.ref(
        img.ad_id,
        (
            f"The storefront image prints “{printed['text']}”" + (f", which is not in {town}." if wrong else ".")
            if printed
            else "The storefront image prints no address."
        ),
    )
    p.ref(b.ad_id, f"{new} version of the caption on the same storefront image.")
    if not wrong or crop:
        p.say += [fund_sentence(p) + (f" Use the signed top-{crop[1]} crop." if wrong else "")] + funded_detail(p)
        if wrong:
            p.say.append(
                f"The full image prints a {printed['town']} address in {printed['where']}. The crop removes it, and the copy names the {town} parlour."
            )
            ad = p.funded()[0].ad
            p.recs.append(
                {
                    "ad_variant_id": ad["ad_id"],
                    "element": "storefront image crop",
                    "proposed_change": f"Show only the top {crop[1]} of the image. Keep the copy and the {ad['cta']} button unchanged.",
                    "reference": f"Address line “{printed['text']}” in {printed['where']}",
                    "reason": "The rollout ad may not show another store’s address.",
                    "source_id": ad["ad_id"],
                }
            )
    else:
        p.say.append(
            f"Nothing can go live, so keep the full {usd(p.budget)} open. The image must run in full, and it prints a {printed['town']} address instead of the {town} parlour."
        )
        for ln in p.elig:
            p.why[ln] = None
        p.recs.append(
            {
                "ad_variant_id": b.ad_id,
                "element": "storefront image",
                "proposed_change": f"After the production lock ends, supply art with the {town} address or no address. Keep the {new} copy.",
                "reference": f"Address line “{printed['text']}” in {printed['where']}",
                "reason": "The address fails the account’s location rule.",
                "source_id": b.ad_id,
            }
        )
    if len(diff) == 1:
        p.say.append(
            f"The test isolates the {'language' if what == 'copy language' else what}: {lift_text(p, a, b)} with the image, offer and button the same."
            + ("" if p.alloc else f" {cap1(b.ad_id)} had {perf(p, b)} across its pooled deliveries, and {sec(p, b)}.")
        )
    else:
        p.say.append(f"{lift_text(p, a, b)}, but {join(diff)} changed together.")
