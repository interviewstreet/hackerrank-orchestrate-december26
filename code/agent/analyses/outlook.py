"""What would change the plan, worked out from the records. The line goes after the explanation, so choosing sentences cannot drop it."""

import math

from ..metrics import EPS, passes
from ..text import cap1, day, pct, usd
from .sentences import due, loc, out_due

SMALL = 20  # a funded ad with fewer settled results than this is called an early read
BOOKINGS = {"fixed_block", "fixed_options", "priced_test"}  # the amount is set by a booking, so a higher cap would not release money


def tipping_point(ln):
    """(count, rate) at which the secondary metric would break the limit on today's base."""
    n = math.floor(ln.lim * ln.den / 100 + EPS) + 1 if ln.op == "<=" else math.ceil(ln.lim * ln.den / 100 - EPS) - 1
    return n, 100 * n / ln.den


def recovered(p, ln):
    n = math.floor(ln.lim * ln.den / 100 + EPS) if ln.op == "<=" else math.ceil(ln.lim * ln.den / 100 - EPS)
    return f"its {p.mx} {'fell' if ln.op == '<=' else 'rose'} to {n} of {ln.den} from {ln.num}, {within(p)}"


def has_room(ln):
    return ln.cap != 0 and ln.scope["max_spend_usd"] != 0


def limit_word(p):
    return f"{pct(p.lim)} {'limit' if p.op == '<=' else 'floor'}"


def within(p):
    return f"{'inside' if p.op == '<=' else 'at or above'} the {limit_word(p)}"


def tag(p, ln):
    return ln.ad_id + (f" in {loc(ln)}" if len({x.sid for x in p.elig}) > 1 else "")


def awaited(p, ln):
    """What a report that has not settled would need to show."""
    d = out_due(ln) if ln.outcomes is None else due(ln)
    need = p.ask.get("minimum_outcomes")
    if ln.outcomes is not None:
        good = f"a {p.mx} {within(p)}"
    elif need:
        good = f"at least {need} {p.evn}"
    elif p.left > EPS or ln.unit_value is not None:
        good = f"settled {p.evn}"
    else:
        good = f"{p.evn} at less than {usd(max(x.cpo for x in p.funded()))} each"
    return f"its report{f' due {day(d)}' if d else ''} shows {good}"


def waiting(ln):
    return ln.outcomes is None or ln.ok is None


def open_money(p, others):
    """What would put the remaining money to work."""
    for ln in others:
        if waiting(ln):
            return f"{tag(p, ln)} could earn money too if {awaited(p, ln)}"
    for ln in others:
        if ln.ok is False and ln.outcomes and ln.per_dollar and ln.per_dollar > 0:
            return f"{tag(p, ln)} could earn money too if {recovered(p, ln)}"
    if p.kind in BOOKINGS or p.ask.get("shared_caps"):
        return None
    for ln, a in p.alloc:
        rooms = [r for r in (ln.cap, ln.scope["max_spend_usd"]) if r is not None]
        if rooms and abs(a - min(rooms)) < EPS:
            return f"the open {usd(p.left)} could go to {tag(p, ln)} if a new signed approval raised its {usd(a)} cap"
    return None


def rival(p, others):
    """The unfunded ad closest to winning the money, and what it would take."""
    last = min(p.funded(), key=lambda ln: ln.per_dollar)
    for ln in others:
        if waiting(ln) and (ln.per_dollar is None or ln.per_dollar > last.per_dollar):
            return f"{tag(p, ln)} could win money if {awaited(p, ln)}"
    for ln in sorted(
        (x for x in others if x.outcomes and x.per_dollar and x.per_dollar > 0 and x.ok is not None), key=lambda x: -x.per_dollar
    ):
        if ln.ok is False and ln.per_dollar > last.per_dollar:
            return f"{tag(p, ln)} would win money if {recovered(p, ln)}"
        if ln.ok and ln.per_dollar < last.per_dollar:
            if ln.unit_value is not None:
                return f"{tag(p, ln)} would be the better buy if {tag(p, last)} fell below {usd(ln.net / ln.spend)} net per dollar"
            if abs(ln.cpo - last.cpo) >= 0.005:
                return f"{tag(p, ln)} would be the better buy if {tag(p, last)} rose above {usd(ln.cpo)} per {p.ev1}"
    return None


def margin(p):
    """How close the funded ad with the thinnest margin is to losing its money. Returns (gap in counted results, text)."""
    rows = []
    for ln in p.funded():
        if ln.den and ln.num is not None:
            n, rate = tipping_point(ln)
            if 0 <= n <= ln.den and not passes(ln.op, rate, ln.lim):
                rows.append((abs(n - ln.num) / ln.den, abs(n - ln.num), n, rate, ln))
    if not rows:
        return None
    _, gap, n, rate, ln = min(rows, key=lambda r: r[0])
    more = "more" if ln.op == "<=" else "fewer"
    if gap == 1:
        return (
            gap,
            f"{tag(p, ln)} is close to its {limit_word(p)}: one {more} result counted in its {p.mx} would make it {n} of {ln.den} ({pct(rate)}), and it should then stop",
        )
    return (
        gap,
        f"{tag(p, ln)} should stop if its {p.mx} {'reached' if ln.op == '<=' else 'dropped to'} {n} of {ln.den}, {'over' if ln.op == '<=' else 'under'} the {limit_word(p)}, against {ln.num} today",
    )


def change_line(p):
    """One or two triggers, the strongest first. Empty when nothing was funded, because those drafts already say what is missing."""
    if not p.alloc:
        return ""
    funded = set(map(id, p.funded()))
    others = [
        ln
        for ln in p.elig
        if id(ln) not in funded and has_room(ln) and (p.keep(ln) and ln not in p.why or waiting(ln) and p.kind == "minimum_outcomes")
    ]
    near = margin(p)
    first = open_money(p, others) if p.left > EPS else rival(p, others)
    said = [first] if first else []
    if near and (near[0] == 1 or not said):
        said.append(near[1])
    out = "What would change this plan: " + "; ".join(said) + "." if said else ""
    few = [ln for ln in p.funded() if ln.outcomes < SMALL]
    if few:
        ln = min(few, key=lambda x: x.outcomes)
        out += (
            f" {cap1(tag(p, ln))} has only {ln.outcomes} settled result{'s' if ln.outcomes != 1 else ''}, so treat this as an early read."
        )
    return out.strip()
