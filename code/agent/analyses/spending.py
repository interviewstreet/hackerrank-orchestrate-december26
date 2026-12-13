"""Where today's money goes: direct splits, breakdowns, decks, current capacity, minimums and shared caps."""

from ..metrics import EPS
from ..text import cap1, day, event, join, usd
from .experiments import propose
from .sentences import due, fund_sentence, funded_detail, leftover, loc, out_due, standard_tail


def h_general(p):
    p.fund()
    p.say += [fund_sentence(p)] + funded_detail(p) + standard_tail(p) + [leftover(p)]


def h_breakdown(p):
    p.kind = "breakdown"
    p.fund()
    top = p.funded()[0] if p.alloc else None
    p.say += [fund_sentence(p)] + funded_detail(p)
    cells = lambda s: f"{s['region']} {s['device']} {s['os']}"
    ok = join(dict.fromkeys(cells(ln.scope) for ln in p.elig))
    no = [ln for ln in p.out if ln.outcomes is not None]
    differ = [
        f
        for f in ("region", "device", "os", "audience", "language", "age_band", "platform", "channel")
        if len({ln.scope[f] for ln in p.lines}) > 1
    ]
    p.say.append(
        f"The breakdown that matters is {join({'region': 'market', 'os': 'operating system', 'age_band': 'age band'}.get(f, f) for f in differ) or 'placement'}, because only {ok} {'is' if len({ln.sid for ln in p.elig}) == 1 else 'are'} approved."
    )
    if no:
        b = min(no, key=lambda ln: ln.cpo or 9e9)
        cheaper = top and b.cpo and top.cpo and b.cpo < top.cpo
        p.say.append(
            f"{cells(b.scope)} is not approved"
            + (
                f", so its cheaper {usd(b.cpo)} per {p.ev1} cannot support this spend."
                if cheaper
                else f", and its {usd(b.cpo)} per {p.ev1} should not be averaged in." if b.cpo else "."
            )
        )
    p.say += standard_tail(p, 2) + [leftover(p)]


def h_commit(p):
    p.kind = "minimum_outcomes"
    n = int(p.ask["minimum_outcomes"])
    p.keep = lambda ln: ln.outcomes is not None and ln.outcomes >= n
    for ln in p.elig:
        if ln.outcomes is not None and ln.outcomes < n:
            p.why[ln] = (
                f"{cap1(ln.ad_id)} in {loc(ln)} has {ln.outcomes} confirmed {event(p.req['success_event'], ln.outcomes)}, below the minimum of {n}."
            )
        elif ln.outcomes is None:
            d = out_due(ln)
            p.why[ln] = f"{cap1(ln.ad_id)} in {loc(ln)} has no settled count, so it cannot meet the minimum of {n}" + (
                f". Its report is due {day(d)}." if d else "."
            )
    p.note("minimum_confirmed_outcomes", minimum=n, results={ln.ad_id + "@" + ln.sid: ln.outcomes for ln in p.elig})
    p.fund()
    full = p.left <= EPS
    p.say.append(
        (
            f"Yes, the full {usd(p.budget)} can go today. "
            if full
            else f"Commit {usd(p.budget - p.left)} of the {usd(p.budget)} today. " if p.alloc else "Not today. "
        )
        + fund_sentence(p)
    )
    p.say += funded_detail(p)
    for ln in p.funded():
        if any(o["count"] is None for o in ln.all_out if o["event"] == p.req["success_event"]):
            p.say.append(f"The final count for {ln.ad_id} replaced its earlier open review and clears the {n}-outcome minimum.")
    p.say += standard_tail(p) + [leftover(p)]
    pend = [ln for ln in p.elig if ln.outcomes is None or ln.ok is None]
    if pend and p.left > EPS:
        ln = pend[0]
        d = out_due(ln) or due(ln)
        if d:
            dl = p.req["decision_deadline"]
            p.say.append(
                f"Recheck {ln.ad_id} when its report lands on {day(d)}, "
                + (f"before the {day(dl)} deadline." if d <= dl else f"which is after the {day(dl)} deadline.")
            )


def h_deck(p):
    p.kind = "planning_deck"
    p.fund()
    p.say += [fund_sentence(p)] + funded_detail(p)
    for ln in p.lines:
        for o in ln.all_out:
            if o["event"] == "planning_deck_credited_outcomes":
                real = [x for x in p.elig if x.outcomes == o["count"]]
                own = ln.outcomes
                p.ref(o["report_id"], f"Planning label credits {o['count']} outcomes to {ln.ad_id}. It is not a qualifying count.")
                p.say.append(
                    f"The deck credits {o['count']} {p.evn} to {ln.ad_id}, but the delivery records show "
                    + (
                        f"that count belongs to {real[0].ad_id}; {ln.ad_id} has {own}."
                        if real and real[0] is not ln
                        else f"{own} for {ln.ad_id}."
                    )
                )
    p.say += standard_tail(p) + [leftover(p)]


def h_capacity(p):
    p.kind = "current_capacity"
    p.fund()
    p.say += [("The usable amount today is " + usd(p.budget - p.left) + ". " if p.alloc else "") + fund_sentence(p)] + funded_detail(p)
    for ln in p.elig:
        if not ln.limit:
            continue
        p.ref(
            ln.limit["limit_id"], f"Cap in force for {ln.ad_id} in {loc(ln)} is {usd(ln.cap)}, effective {day(ln.limit['effective_on'])}."
        )
        old = [o for o in ln.other_limits if o["effective_on"] <= p.req["as_of"]]
        nxt = [o for o in ln.other_limits if o["effective_on"] > p.req["as_of"]]
        if old:
            o = max(old, key=lambda r: r["effective_on"])
            p.say.append(
                f"The earlier provisional {usd(o['max_spend_usd'])} for {ln.ad_id} in {loc(ln)} was "
                + (
                    f"confirmed on {day(ln.limit['effective_on'])}"
                    if o["max_spend_usd"] == ln.cap
                    else f"cut to {usd(ln.cap)} on {day(ln.limit['effective_on'])}"
                )
                + ", and that room cannot move to another market."
            )
        if nxt:
            o = min(nxt, key=lambda r: r["effective_on"])
            p.ref(
                o["limit_id"],
                f"Next release of {usd(o['max_spend_usd'])} for {ln.ad_id} starts {day(o['effective_on'])}, after the cutoff.",
            )
            p.say.append(f"The next {usd(o['max_spend_usd'])} release starts {day(o['effective_on'])}, so it cannot be used now.")
        if ln.cap == 0:
            p.why[ln] = None
    p.say += [s for s in standard_tail(p) if s] + [leftover(p)]


def h_shared(p):
    p.kind = "shared_cap"
    ads = tuple(p.ask["shared_ads"])
    caps = [(c["date"], float(c["amount"])) for c in p.ask["shared_caps"]]
    live = max((c for c in caps if c[0] <= p.req["as_of"]), key=lambda c: c[0])
    p.note("shared_cap", published=caps, in_force=live, ads=list(ads))
    p.fund(shared_cap=live[1], shared_ads=ads)
    p.say.append(f"{usd(p.budget - p.left)} can go into next week. " + fund_sentence(p))
    p.say += funded_detail(p)
    p.say.append(
        f"The shared cap for {ads[0]} and {ads[1]} is {usd(live[1])} from {day(live[0])}, replacing the older {usd(min(caps)[1])}."
    )
    p.say += standard_tail(p, 2)
    if p.left > EPS:
        p.say.append(
            f"The remaining {usd(p.left)} stays open because the shared cap is used up."
            if sum(a for _, a in p.alloc) >= live[1] - EPS
            else leftover(p)
        )
    draft(p, second=ads)


def h_split(p):
    p.kind = "draft_question"
    p.fund()
    p.say += [fund_sentence(p)] + funded_detail(p) + standard_tail(p, 2) + [leftover(p)]
    draft(p)


def draft(p, second=None):
    q = p.ask["creative_question"]
    cand = p.funded()
    ln = cand[0] if cand else p.elig[0]
    if second:
        rest = [x for x in p.elig if x.ad_id in second and x.ad_id != ln.ad_id]
        ln = rest[0] if rest else ln
    propose(p, ln, visual=True)
    p.say.append(
        f"The test of “{q}” is still awaiting approval, so it takes no money and does not change today’s split. Run it later on {ln.ad_id} with one change."
    )
