"""Reads finished tests: which deliveries belong to each arm, what differed and what the result was."""

from .. import creative as C
from ..text import cap1, join, language
from .sentences import perf, sec


def analyzed(p, held_line=True):
    ids = [d["delivery_id"] for ln in p.lines for d in ln.d]
    tests = p.tools.comparisons(ids)
    by_d = {d["delivery_id"]: ln for ln in p.lines for d in ln.d}
    out = []
    for tid, rows in sorted(tests.items()):
        arms = {}
        for r in rows:
            ln = by_d.get(r["delivery_id"])
            if ln and ln not in arms.setdefault(r["arm_id"], []):
                arms[r["arm_id"]].append(ln)
        out.append((tid, rows, arms))
    return out


def ad_diff(a, b):
    """What really changed between two served ads, read from the catalog."""
    d = []
    ca, cb = (a.ad["ad_copy"] or "").strip(), (b.ad["ad_copy"] or "").strip()
    if ca != cb:
        la, lb = (language(x.ad["ad_copy"] or "", x.scope["language"]) for x in (a, b))
        if la != lb:
            d.append(f"copy language ({la} to {lb})")
        elif cb.endswith(ca):
            d.append("opening line added to the copy")
        else:
            d.append("ad copy")
    if a.ad["cta"] != b.ad["cta"]:
        d.append(f"button ({a.ad['cta'] or 'none'} to {b.ad['cta'] or 'none'})")
    if a.ad["media_path"] != b.ad["media_path"]:
        d.append("creative asset")
    wa, wb = C.served_window(a), C.served_window(b)
    if a.ad["media_path"] == b.ad["media_path"] and wa != wb and wa and wb:
        d.append("footage window shown")
    return d


def arm_text(p, ln, arm):
    n = f"{arm} ({ln.ad_id}" + (f", deliveries {join(d['delivery_id'] for d in ln.d)} pooled" if len(ln.d) > 1 else "") + ")"
    return f"{n}: {perf(p, ln)}; {sec(p, ln)}"


def add_analyzed(p, tid, rows, arms, lead="", varied=None, held_fixed=None):
    names = sorted(arms)
    a, b = arms[names[0]][0], arms[names[1]][0]
    diff = varied or ad_diff(a, b)
    raw = rows[0]["held_fixed"]
    if held_fixed is None:
        pool = [
            ("audience", "audience"),
            ("placement", "placement"),
            ("dates", "delivery dates"),
            ("media", "media asset"),
            ("offer", "offer"),
            ("destination", "destination"),
            ("original body copy", "original copy"),
            ("CTA", "button"),
            ("spend", "total arm spend"),
        ]
        held_fixed = [lab for key, lab in pool if key in raw]
        if any(x.startswith("button") for x in diff):
            held_fixed = [h for h in held_fixed if h != "button"]
        if "creative asset" in diff:
            held_fixed = [h for h in held_fixed if h != "media asset"]
    text = ". ".join(cap1(arm_text(p, arms[n][0], n)) for n in names) + "." + (" " + lead if lead else "")
    p.comps.append({"status": "analyzed", "comparison_id": tid, "arms": names, "varied": diff, "held_fixed": held_fixed, "finding": text})
    p.ref(tid, f"Completed comparison of {a.ad_id} and {b.ad_id}. What differed: {join(diff)}.")
    p.note("completed_comparison", comparison_id=tid, varied=diff)
    return a, b, diff


def lift(a, b):
    if not a.outcomes or b.outcomes is None:
        return None
    return 100.0 * (b.outcomes / b.spend) / (a.outcomes / a.spend) - 100


def lift_text(p, a, b):
    x = lift(a, b)
    if x is None:
        return ""
    if abs(x) < 0.5:
        return f"{cap1(b.ad_id)} bought about as many {p.evn} per dollar as {a.ad_id}"
    return f"{cap1(b.ad_id)} bought {round(abs(x))}% {'more' if x >= 0 else 'fewer'} {p.evn} per dollar than {a.ad_id}"
