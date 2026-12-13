"""Signed values, fixed blocks, booking options and priced tests."""

import math
import re

from ..metrics import EPS, r2
from ..text import cap1, count_word, day, join, pct, stated_date, usd
from .experiments import price_test, propose, slots
from .sentences import fund_sentence, funded_detail, leftover, loc, place, sec, standard_tail


def h_unit_value(p):
    p.kind = "signed_unit_value"
    vals = {u["ad"]: float(u["amount"]) for u in p.ask["unit_values"]}
    for ln in p.elig:
        ln.unit_value = vals.get(ln.ad_id, ln.unit_value)
    p.note("signed_contribution", per_unit=vals)
    p.fund()
    p.say += [fund_sentence(p)]
    for ln in sorted((x for x in p.elig if x.net is not None), key=lambda x: -(x.net / x.spend)):
        p.say.append(
            f"{cap1(ln.ad_id)}: {ln.outcomes} {p.evn} × {usd(ln.unit_value)} − {usd(ln.spend)} spend = {usd(ln.net)} net, or {usd(ln.net / ln.spend)} per dollar; {sec(p, ln)}."
        )
    p.say.append(leftover(p))


# ---- fixed bookings ----
def h_blocks(p):
    p.kind = "fixed_block"
    net = "full-budget alternatives" in p.q
    best = None
    inc = float(p.req["incentive_cost_usd"] or 0)
    rows = []
    for ln in p.elig:
        price = ln.cap
        proj = math.floor(price / ln.spend * ln.outcomes + EPS) if ln.outcomes is not None else None
        val = None
        if net:
            c = float(re.search(r"Contribution is \$([\d.]+) per", ln.limit["reason"])[1])
            val = None if proj is None else proj * (c - inc) - price
            ln.contribution = c
        fits = price <= p.budget + EPS and (ln.scope["max_spend_usd"] is None or price <= ln.scope["max_spend_usd"] + EPS)
        good = ln.ok is True and fits and proj and (not net or val > 0)
        score = (val if net else proj) or 0
        rows.append((ln, price, proj, val, good))
        p.note(
            "block_projection",
            ad_id=ln.ad_id,
            price=price,
            historical_spend=ln.spend,
            historical_outcomes=ln.outcomes,
            projected=proj,
            net_value=r2(val),
            eligible=bool(good),
        )
        p.metric_extra[id(ln)] = {"projection": proj, "price": price, "net": val}
        p.ref(
            ln.limit["limit_id"],
            (
                f"Signed {usd(price)} full booking for {ln.ad_id} with {usd(ln.contribution)} contribution per order."
                if net
                else f"Signed {usd(price)} complete block for {ln.ad_id}. It cannot be split."
            ),
        )
        if good and (best is None or score > best[0]):
            best = (score, ln, price)
    if best:
        p.alloc, p.left = [(best[1], best[2])], p.budget - best[2]
    p.say.append(
        f"Book the complete {usd(best[2])} block for {best[1].ad_id} in {loc(best[1])}."
        if best
        else f"Book neither option and keep {usd(p.budget)} open."
    )
    for ln, price, proj, val, good in rows:
        if net:
            p.say.append(
                f"{cap1(ln.ad_id)}: {usd(price)} ÷ {usd(ln.spend)} × {ln.outcomes} projects {proj} orders. At {usd(ln.contribution)} less the {usd(inc)} credit, that is {usd(val)} net; {sec(p, ln)}."
            )
        else:
            p.say.append(f"{cap1(ln.ad_id)}: {usd(price)} ÷ {usd(ln.spend)} × {ln.outcomes} projects {proj} {p.evn}; {sec(p, ln)}.")
    if p.left > EPS and best:
        p.say.append(f"The other {usd(p.left)} stays open because only one complete block may be booked.")
    if net and not best:
        p.say.append(
            "Neither booking pays back its media cost."
            if all((v or 0) <= 0 for _, _, _, v, _ in rows)
            else "No booking passes both checks."
        )


def h_options(p):
    p.kind = "fixed_options"
    q = p.q
    # every option is a list of (market, ad, price, planned outcomes, installs, expected uninstalls)
    alone = {
        m[1]: [(m[4], m[3], int(m[2]), int(m[5]), int(m[6]), int(m[7]))]
        for m in re.finditer(
            r"([A-Z][\w ]*?): spend \$(\d+) on (ad_\d+) in ([A-Z][\w ]*?) for (\d+) qualifying orders from (\d+) installs with (\d+) expected",
            q,
        )
    }
    name, buys, rates = re.search(r"([A-Z][\w -]*bundle): spend (.*?)\. The bundle projects (.*?)\.", q).groups()
    rates = {m[3]: (int(m[2]), int(m[1])) for m in re.finditer(r"(\d+)(?: uninstalls?)? from (\d+) ([A-Z][\w ]*?) installs", rates)}
    bundle = [(m[2], m[3], int(m[1]), int(m[4]), *rates[m[2]]) for m in re.finditer(r"\$(\d+) on ([A-Z][\w ]*?) (ad_\d+) for (\d+)", buys)]
    per_market = re.search(r"(\d+)% uninstall cap in every funded market", q)
    pm = float(per_market[1]) if per_market else None
    together, bundle_name = f"{['', 'one', 'two', 'three', 'four'][len(alone)]} standalone buys", name[0].lower() + name[1:]
    plans = {together: [c for v in alone.values() for c in v], bundle_name: bundle, **{f"{k} alone": v for k, v in alone.items()}}
    best, rows = None, []
    for name, cells in plans.items():
        cost, n = sum(c[2] for c in cells), sum(c[3] for c in cells)
        total = 100.0 * sum(c[5] for c in cells) / sum(c[4] for c in cells)
        local = {c[0]: 100.0 * c[5] / c[4] for c in cells}
        caps = all(
            c[2]
            <= next(
                min(x for x in (ln.cap, ln.scope["max_spend_usd"]) if x is not None)
                for ln in p.elig
                if ln.ad_id == c[1] and place(ln) == c[0]
            )
            for c in cells
        )
        ok = cost <= p.budget and total <= p.lim + EPS and (pm is None or all(v <= pm + EPS for v in local.values())) and caps
        rows.append((name, cost, n, total, local, ok))
        p.note(
            "booking_option",
            option=name,
            cost=cost,
            planned_orders=n,
            combined_rate=r2(total),
            market_rates={k: r2(v) for k, v in local.items()},
            within_caps=caps,
            eligible=ok,
        )
        if ok and (best is None or n > best[2]):
            best = (name, cost, n, cells, total)
    for reg, ad, cost, n, inst, un in best[3]:
        ln = next(x for x in p.elig if x.ad_id == ad and place(x) == reg)
        p.alloc.append((ln, float(cost)))
        p.metric_extra[id(ln)] = {"projection": n, "price": cost, "planned_rate": (un, inst)}
    p.left = p.budget - best[1]
    p.say.append(
        f"Book the {best[0]}: {join(f'{usd(c[2])} on {c[1]} in {c[0]}' for c in best[3])}. That plans {best[2]} fulfilled first app orders at a combined {pct(best[4])} uninstall rate, inside the {pct(p.lim)} limit."
    )
    for name, cost, n, total, local, ok in rows:
        if name != best[0] and name in (together, bundle_name):
            if ok:
                p.say.append(f"The {name} plans {n} orders for {usd(cost)}, which is fewer.")
            else:
                bad = [f"{k} at {pct(v)}" for k, v in local.items() if pm and v > pm]
                p.say.append(
                    f"The {name} would plan {n} orders, but {join(bad)} breaks the {pct(pm)} cap for each market."
                    if bad
                    else f"The {name} fails the combined limit at {pct(total)}."
                )
    if pm:
        p.say += [
            f"{name} also passes but plans only {n} orders."
            for name, _, n, _, _, ok in rows
            if ok and name.endswith(" alone") and n < best[2]
        ]
        p.say.append(f"{usd(p.left)} stays open because the options cannot be prorated.")
    p.keep_metrics = True


# ---- priced experiments ----
def h_priced(p):
    p.kind = "priced_test"
    p.fund()
    note = next(
        (ln.limit["reason"] for ln in p.elig if ln.limit and re.search(r"per arm|for each arm|Both slots", ln.limit["reason"])), None
    )
    note = note if note and ("test slot" in note or "per arm" in note or "Both slots" in note) else None
    region = p.ask.get("test_region")
    base = next(
        (ln for ln in p.funded() if (ln.scope["region"] == region if region else ln.limit and ln.limit["reason"] == note)), p.funded()[0]
    )
    rollout = p.budget - p.left
    p.say.append("Fund the rollout first. " + fund_sentence(p))
    p.say += funded_detail(p) + standard_tail(p, 2)
    comp = propose(p, base, visual=True)
    if note:
        p.ref(base.limit["limit_id"], "Signed test quote and timing in the in-force placement note.")
    if note and "Both slots" in note:
        slots(p, comp, note)
        return
    if note:
        per = float(re.search(r"\$(\d+) (?:for each arm|per arm)", note)[1])
        fee = re.search(r"setup is \$(\d+) once", note)
        fee = float(fee[1]) if fee else 0.0
        start, dl = stated_date(note, p.req["as_of"]), stated_date(p.q, p.req["as_of"])
        review = count_word(re.search(r"allow (\w+) (?:more )?days after delivery", note, re.I)[1])
        need = int(re.search(r"(?:book|takes) (\d+) (?:distinct|unique)", note)[1])
        av = int(re.search(r"(\d+) available per arm", note)[1])
        pd = int(re.search(r"(\d+) (?:assigned )?per arm (?:per|each) day", note)[1])
        price_test(p, comp, per, fee, start, need, pd, av, review, dl)
        c = comp
        p.say.append(
            f"The test needs {usd(c['estimated_cost_usd'])} for two {usd(per)} arms"
            + (f" and the {usd(fee)} setup" if fee else "")
            + f". {usd(p.left)} is left after the {usd(rollout)} rollout, so it "
            + ("fits the budget." if c["fits_budget"] else f"is {usd(c['shortfall_usd'])} short.")
        )
        p.say.append(
            f"It would start {day(start)}, deliver for {c['delivery_days']} day, review for {review} and report {day(c['result_date'])}, which "
            + (f"meets the {day(dl)} deadline." if c["fits_deadline"] else f"misses the {day(dl)} deadline.")
        )
        go = c["fits_budget"] and c["fits_deadline"] and c["sample_available"]
        p.say.append(
            "Run it as a separate buy."
            if go
            else "Do not book the test now."
            + (
                " Ask for a later review date or an earlier start."
                if not c["fits_deadline"]
                else " Ask for the missing amount before booking it."
            )
        )
        if "cannot be met" in p.q:
            p.say.append(
                f"If the {day(dl)} date slips, hold the test even if money is found, because a late result cannot inform the decision."
            )
        return
    per, fee = p.ask["per_arm"], p.ask.get("setup_fee")
    price_test(p, comp, float(per), float(fee or 0))
    c = comp
    p.say.append(
        f"The test needs {usd(c['estimated_cost_usd'])} for two {usd(float(per))} arms"
        + (f" and the {usd(float(fee))} setup" if fee else "")
        + f". {usd(p.left)} is left after the {usd(rollout)} rollout, so it "
        + (
            "fits. Run it as a separate buy."
            if c["fits_budget"]
            else f"is {usd(c['shortfall_usd'])} short. Hold the test until that money is added, and do not cut the rollout for it."
        )
    )
    p.say.append("No review date is given for the result, so timing still needs to be agreed.")
