"""Designs a future test: one change, what stays fixed, what it costs and when it can report."""

import math
import re
from datetime import date, timedelta

from .. import creative as C, ideate
from ..metrics import EPS, r2
from ..text import count_word, day, limit_text, stated_date, usd
from .sentences import place


def held(p, ad, ln, extra=()):
    base = [
        "footage" if ad["media_path"] and ad["media_path"].endswith(".mp4") else ("image" if ad["media_path"] else "text-only format"),
        "rest of the copy",
        f"{ad['cta']} button" if ad["cta"] else "no button",
        "offer",
        "destination",
        f"{place(ln)} audience",
        f"{ln.scope['platform']} placement",
        "dates",
        "spend per arm",
    ]
    return base + list(extra)


def rule(p, b="the new version"):
    return (
        f"Randomize the eligible audience evenly. Switch to {b} only if it lowers cost per {p.ev1} and its {p.mx} stays "
        f"{limit_text(p.op, p.lim)} after both arms settle. Keep the current version if the result is unclear."
    )


def end(t):
    """Close a sentence once, also when it ends inside a quotation."""
    return t if t.endswith((".”", "?”", "!”", ".")) else t + "."


def lower(t):
    """Lower-case a leading article so a description can sit inside a sentence."""
    return t[0].lower() + t[1:] if t.split(" ", 1)[0] in ("A", "An", "The", "One", "Two", "Four", "Nested") else t


def propose(p, ln, visual=False, aim=None):
    """One single-variable test on an ad. The model writes the idea, and everything else is held fixed here."""
    ad = ln.ad
    g = p.idea("test" if visual else "copy", ad, aim=aim)
    element, cur = g["element"], C.first_line(ad)
    if element == ideate.COPY:
        rec = {
            "proposed_change": ideate.first_line_change(g),
            "reference": f"Current first line: “{cur}”" if cur else "The ad has no body copy today.",
        }
        arms, hold = [f"Current {ad['ad_id']} copy", f"{ad['ad_id']} with the new first line"], held(p, ad, ln)
        p.ref(ad["ad_id"], f"Current first line reads “{cur}”" if cur else "The ad runs without body copy")
    else:
        rows = ideate.scenes(p.tools.s, ad) if C.facts(ad)["kind"] == "video" else []
        src, row = rows[g["scene"]] if 0 <= g["scene"] < len(rows) else (None, None)
        rec = {
            "proposed_change": g["change"],
            "reference": (
                (f"{src}, " if src != ad["ad_id"] else "") + f"{C.clock(row['start_ms'])}–{C.clock(row['end_ms'])}, {row['shows']}"
                if row
                else C.describe(ad)
            ),
        }
        arms = [f"Current {ad['ad_id']} {element}", f"{ad['ad_id']} with the new {element}"]
        hold = ["copy"] + [("rest of the " + h if h in ("footage", "image") else h) for h in held(p, ad, ln) if h != "rest of the copy"]
        if row:
            p.ref(src, f"The footage shows {row['shows']} at {C.clock(row['start_ms'])}.")
        p.ref(ad["ad_id"], f"Current creative: {C.describe(ad)}")
    p.recs.append({"ad_variant_id": ad["ad_id"], "element": element, **rec, "reason": g["why"], "source_id": ad["ad_id"]})
    p.idea_line = ideate.sentence(g, ad["ad_id"])
    comp = {"status": "proposed", "comparison_id": None, "arms": arms, "varied": [element], "held_fixed": hold, "decision_rule": rule(p)}
    p.comps.append(comp)
    p.note(
        "proposed_test",
        ad_id=ad["ad_id"],
        varied=[element],
        idea_by=g["by"],
        critic=g["critic"],
        **({"call": g["call"]} if "call" in g else {}),
    )
    return comp


def price_test(p, comp, per_arm, fee=0.0, start=None, need=None, per_day=None, avail=None, review=None, deadline=None):
    cost = 2 * per_arm + fee
    comp["estimated_cost_usd"], comp["available_for_test_usd"] = r2(cost), r2(p.left)
    comp["media_per_arm_usd"] = r2(per_arm)
    if fee:
        comp["setup_fee_usd"] = r2(fee)
    comp["fits_budget"] = cost <= p.left + EPS
    if not comp["fits_budget"]:
        comp["shortfall_usd"] = r2(cost - p.left)
    if need:
        days = math.ceil(need / per_day)
        done = date.fromisoformat(start) + timedelta(days=days + review)
        comp["sample_per_arm"], comp["available_per_arm"] = need, avail
        comp["sample_available"] = avail >= need
        comp["start_date"], comp["delivery_days"], comp["review_days"], comp["result_date"] = start, days, review, done.isoformat()
        comp["fits_deadline"] = done <= date.fromisoformat(deadline)
    p.note(
        "test_feasibility",
        **{k: v for k, v in comp.items() if k not in ("arms", "varied", "held_fixed", "decision_rule", "status", "comparison_id")},
    )
    return comp


def slots(p, comp, note):
    s = re.search(
        r"Standard costs \$(\d+) total, needs (\d+) assigned users per arm, has (\d+) available per arm in total, and delivers (\d+) per arm per day",
        note,
    )
    a = re.search(
        r"Accelerated costs \$(\d+) total, needs (\d+) per arm, can deliver (\d+) per arm per day, and has (\d+) approved unique users per arm",
        note,
    )
    opts = [("Standard", int(s[1]), int(s[2]), int(s[3]), int(s[4])), ("Accelerated", int(a[1]), int(a[2]), int(a[4]), int(a[3]))]
    start, dl = stated_date(note, p.req["as_of"]), stated_date(p.q, p.req["as_of"])
    review = count_word(re.search(r"allow (\w+) (?:more )?days after delivery", note, re.I)[1])
    res = []
    for n, cost, need, av, pd in opts:
        days = math.ceil(need / pd)
        done = (date.fromisoformat(start) + timedelta(days=days + review)).isoformat()
        o = {
            "slot": n,
            "estimated_cost_usd": cost,
            "sample_per_arm": need,
            "available_per_arm": av,
            "sample_available": av >= need,
            "delivery_days": days,
            "review_days": review,
            "result_date": done,
            "fits_budget": cost <= p.left + EPS,
            "fits_deadline": done <= dl,
        }
        res.append(o)
        p.note("slot_feasibility", **o)
    ok = [o for o in res if o["fits_budget"] and o["fits_deadline"] and o["sample_available"]]
    pick = max(ok, key=lambda o: o["sample_per_arm"]) if ok else None
    best = pick or res[1]
    comp.update({k: v for k, v in best.items()})
    comp["available_for_test_usd"], comp["start_date"] = r2(p.left), start
    comp["slot_options"] = res
    old = next((o for ln in p.elig for o in ln.other_limits if "Provisional accelerated" in o["reason"]), None)
    if old:
        p.ref(old["limit_id"], "Older accelerated quote of $19 with 28 people per arm. It was replaced after the roster was deduplicated.")
    st, ac = res
    p.say.append(
        f"{usd(p.left)} is left for a test. The Standard slot costs {usd(st['estimated_cost_usd'])} for {st['sample_per_arm']} people per arm but reports {day(st['result_date'])}, after the {day(dl)} readout."
    )
    if pick:
        p.say.append(
            f"The Accelerated slot costs {usd(ac['estimated_cost_usd'])}, needs {ac['sample_per_arm']} per arm, has {ac['available_per_arm']} approved, and reports {day(ac['result_date'])}. Book that one."
        )
    else:
        p.say.append(
            f"The Accelerated slot would report {day(ac['result_date'])}, but it needs {ac['sample_per_arm']} people per arm and the approved roster has {ac['available_per_arm']}. Book neither slot."
        )
        p.say.append(
            f"The test becomes possible with {ac['sample_per_arm'] - ac['available_per_arm']} more approved people per arm in the Accelerated slot, or with a readout moved to {day(st['result_date'])} for the Standard slot."
        )
