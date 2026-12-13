"""Sentences shared by several analyses. Every figure comes from an evidence line."""

from ..metrics import EPS
from ..text import cap1, day, event, join, pct, usd


def perf(p, ln):
    """Primary result in words."""
    if p.req["objective"] == "net_value" and ln.net is not None:
        return f"{usd(ln.net)} net on {usd(ln.spend)} of spend ({ln.outcomes} {event(p.req['success_event'], ln.outcomes)})"
    if ln.outcomes == 0:
        return f"a settled count of zero {p.evn} on {usd(ln.spend)}"
    if ln.outcomes is None:
        return f"no settled count of {p.evn}"
    return f"{ln.outcomes} {event(p.req['success_event'], ln.outcomes)} on {usd(ln.spend)}, or {usd(ln.cpo)} each"


def sec(p, ln, short=False):
    if ln.rate is None:
        d = due(ln)
        return f"its {p.mx} is still pending" + (f" until {day(d)}" if d else "")
    v = {True: "passes", False: "misses"}[ln.ok]
    return (
        f"{pct(ln.rate)} {p.mx}"
        if short
        else f"{ln.num} of {ln.den} ({pct(ln.rate)}) {v} the {pct(p.lim)} {p.mx} {'limit' if p.op == '<=' else 'floor'}"
    )


def due(ln):
    for s in ln.secs:
        if s and s["numerator"] is None and s["settles_on"]:
            return s["settles_on"]
    return None


def out_due(ln):
    for o in ln.outs:
        if o and o["count"] is None and o["settles_on"]:
            return o["settles_on"]
    return None


def place(ln):
    return ln.scope["region"]


def loc(ln):
    """Region with its article, for running text."""
    r = ln.scope["region"]
    return "the " + r if r in ("Northeast", "Midwest", "West Coast", "Pacific", "West Midlands", "United States", "Twin Cities") else r


def fund_sentence(p):
    if not p.alloc:
        return f"Fund nothing today and keep the full {usd(p.budget)} open."
    if len(p.alloc) == 1 and p.left <= EPS:
        ln, a = p.alloc[0]
        return f"Put the full {usd(a)} on {ln.ad_id} in {loc(ln)}."
    return "Spend " + join(f"{usd(a)} on {ln.ad_id} in {loc(ln)}" for ln, a in p.alloc) + "."


def verdict(p, ln):
    """Secondary result in words for an ad that passes."""
    same = abs(ln.rate - p.lim) < EPS
    word = (
        (f"exactly at the {pct(p.lim)} limit" if same else f"under the {pct(p.lim)} limit")
        if p.op == "<="
        else (f"exactly at the {pct(p.lim)} floor" if same else f"above the {pct(p.lim)} floor")
    )
    return f"its {pct(ln.rate)} {p.mx} ({ln.num} of {ln.den}) is {word}"


def funded_detail(p, named=False):
    out = []
    if len(p.alloc) > 1:
        strict = all(abs(ln.rate - p.lim) > EPS for ln in p.funded())
        for ln, _ in p.alloc:
            n = f"{ln.outcomes} {event(p.req['success_event'], ln.outcomes)}"
            got = (
                f"returned {usd(ln.net)} net from {n}"
                if p.req["objective"] == "net_value" and ln.net is not None
                else f"produced {n} at {usd(ln.cpo)} each"
            )
            out.append(f"In {loc(ln)}, {ln.ad_id} {got} with a {pct(ln.rate)} {p.mx} ({ln.num} of {ln.den}).")
        word = ("under" if p.op == "<=" else "above") if strict else "within"
        out.append(f"{'Both' if len(p.alloc) == 2 else 'All'} are {word} the {pct(p.lim)} {'limit' if p.op == '<=' else 'floor'}.")
        return out
    for ln, _ in p.alloc:
        who = "It" if len(p.alloc) == 1 and not named else cap1(ln.ad_id)
        n = f"{ln.outcomes} {event(p.req['success_event'], ln.outcomes)}"
        got = (
            f"returned {usd(ln.net)} net from {n} on {usd(ln.spend)} of spend"
            if p.req["objective"] == "net_value" and ln.net is not None
            else f"produced {n} at {usd(ln.cpo)} each"
        )
        out.append(f"{who} {got}, and {verdict(p, ln)}.")
    return out


def rejected(p, ln):
    """Why an eligible line got no money."""
    if ln in p.why:
        return p.why[ln]
    many = len({x.sid for x in p.elig}) > 1
    tag = cap1(ln.ad_id) + (f" in {loc(ln)}" if many else "")
    if ln.cap == 0 or ln.scope["max_spend_usd"] == 0:
        return f"{tag} has no spend room today."
    if ln.outcomes is None:
        d = out_due(ln)
        return f"{tag} has no settled count yet" + (f"; it is due {day(d)}" if d else "") + "."
    if ln.ok is None:
        return f"{tag} waits because {sec(p, ln)}."
    if ln.ok is False:
        return f"{tag} is out because {sec(p, ln)}."
    if ln.outcomes == 0:
        return f"{tag} settled at zero {p.evn}."
    top = p.funded()[0] if p.alloc else None
    if ln.net is not None and p.req["objective"] == "net_value":
        return f"{tag} returned less per dollar ({usd(ln.net / ln.spend)}" + (f" against {usd(top.net / top.spend)})." if top else ").")
    if top and abs(ln.cpo - top.cpo) < 0.005:
        return f"{tag} costs the same per {p.ev1} but has the weaker {p.mx} at {pct(ln.rate)}."
    return f"{tag} also passes but costs more at {usd(ln.cpo)} per {p.ev1}."


def leftover(p):
    if p.left <= EPS or not p.alloc:
        return None
    return f"The other {usd(p.left)} stays open because nothing else that qualifies has room."


def standard_tail(p, limit=3):
    f = set(map(id, p.funded()))
    out = [rejected(p, ln) for ln in p.elig if id(ln) not in f]
    dry = [ln for ln in p.elig if id(ln) not in f and ln not in p.why and (ln.cap == 0 or ln.scope["max_spend_usd"] == 0)]
    if len(dry) > 1:
        out = [x for x in out if not (x or "").endswith("has no spend room today.")]
        where = dict.fromkeys(f"{ln.scope['region']} {ln.scope['device']} {ln.scope['os']}" for ln in dry)
        out.append(f"{join(where)} {'has' if len(where) == 1 else 'have'} no spend room today.")
    return out[:limit]
