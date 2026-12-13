"""Cases where counts, rosters or rates need reconciling before they can be used."""

import math
import re

from ..evidence import POOL_BLOCKERS
from .. import creative as C, ideate
from ..metrics import EPS
from ..text import cap1, day, join, language, pct, step, usd
from .comparisons import add_analyzed, analyzed, arm_text, lift_text
from .experiments import held, rule
from .sentences import due, fund_sentence, funded_detail, leftover, out_due, perf, place, rejected, sec, standard_tail


# ---- audited pilots, possibly contaminated ----
def h_pooling(p):
    p.kind = "assignment_audit"
    tests = analyzed(p)
    tid, rows, arms = tests[0]
    notes = " ".join(r["assignment_method"] for r in rows)
    dirty = any(b in notes for b in POOL_BLOCKERS)
    names = sorted(arms)
    a, b = arms[names[0]][0], arms[names[1]][0]
    for ln in p.elig:
        if dirty and ln.ad_id == b.ad_id:
            p.why[ln] = f"{cap1(ln.ad_id)} does not move forward, because its delivery broke the random assignment."
    if dirty:
        p.keep = lambda ln: ln.ad_id != b.ad_id
    p.fund()
    line = C.first_line(b.ad)
    crop = next((ln.limit for ln in p.elig if ln.limit and re.search(r"top \d+% of its height", ln.limit["reason"])), None)
    if dirty:
        cause = next(
            (s.strip() for s in re.split(r"(?<=\.)\s", notes) if any(k in s for k in POOL_BLOCKERS) and "Refill delivery under" not in s),
            "The refill delivery sat outside the assigned roster.",
        )
        total = sum(x.outcomes or 0 for x in arms[names[1]])
        spend = sum(x.spend for x in arms[names[1]])
        text = f"{cap1(arm_text(p, a, names[0]))}. " + " ".join(
            f"{names[1]} {join(d['delivery_id'] for d in x.d)}: {perf(p, x)}; {sec(p, x)}." for x in arms[names[1]]
        )
        p.comps.append(
            {
                "status": "analyzed",
                "comparison_id": tid,
                "arms": names,
                "varied": ["opening line", "audience assignment"],
                "held_fixed": ["media", "original copy", "offer", "button", "market", "channel", "dates"],
                "finding": text + f" Do not pool the treatment deliveries. {cause} The opening line gets no credit from this test.",
            }
        )
        p.ref(tid, "Assignment audit. " + cause)
        p.say.append(fund_sentence(p))
        p.say.append(
            f"Do not credit or promote the new opening. The reported {total} {p.evn} on {usd(spend)} mix an assigned block with a later block outside the assigned audience, so they cannot be pooled."
        )
        p.say.append(cause)
        p.say += funded_detail(p, named=True)
    else:
        win = b in p.funded()
        pend = b.ok is None or b.outcomes is None
        lead = ("Both treatment deliveries stayed on the original roster, so they can be pooled. " if len(b.d) > 1 else "") + (
            "The readout is not settled, so the edit cannot be credited yet."
            if pend
            else "Only the opening line changed, so this cohort’s difference can be credited to it."
        )
        add_analyzed(
            p,
            tid,
            rows,
            arms,
            lead,
            varied=["opening line added to the copy"],
            held_fixed=["media", "original copy", "offer", "button", "market", "channel", "dates", "assignment roster", "audit window"],
        )
        p.say.append(fund_sentence(p))
        if pend:
            d = out_due(b) or due(b)
            p.say.append(
                f"The edit is not ready: {b.ad_id} has no settled {'count' if b.outcomes is None else p.mx} yet"
                + (f". It is due {day(d)}." if d else ".")
            )
        else:
            p.say.append(
                f"{lift_text(p, a, b)}. " + (lead if len(b.d) > 1 else "The assignment audit is clean and only the opening line changed.")
            )
        p.say += funded_detail(p, named=True)
        if not win and not pend:
            p.say.append(f"{cap1(b.ad_id)} cannot ship: {sec(p, b)}." if b.ok is False else rejected(p, b))
            if b.ok is False:
                p.say.append("The better sales result still describes the edit, but the limit decides what goes live.")
    p.ref(b.ad_id, f"Edited version opens with “{line}”")
    if crop:
        top, shown = re.search(r"top (\d+%) of its height", crop["reason"])[1], p.funded()[0] if p.alloc else a
        f, town, printed = shown.ad_id, place(shown), C.printed_address(shown.ad)
        p.ref(crop["limit_id"], f"Only the top {top} of the storefront image is cleared, with the {town} caption and button unchanged.")
        p.recs.append(
            {
                "ad_variant_id": f,
                "element": "storefront image crop",
                "proposed_change": f"Show only the top {top} of the image height. Keep the supplied {town} caption and the {shown.ad['cta']} button.",
                "reference": (
                    f"The cut removes the printed address “{printed['text']}” from the lower part of the image"
                    if printed
                    else f"The signed note clears only the top {top}"
                ),
                "reason": "Artwork showing another store’s address is not cleared.",
                "source_id": crop["limit_id"],
            }
        )
        why = f"which removes the printed {printed['town']} address" if printed else "as the signed note requires"
        p.say.append(f"Show only the top {top} of the storefront image, {why}. Both past arms ran the full image.")
    need_test = dirty or not (b in p.funded())
    if need_test:
        fix = (
            "Assign each eligible person once before delivery, block audience expansion, and count both arms over the same window."
            if dirty
            else ("Hold the original assignment and wait for the open reviews." if b.ok is None or b.outcomes is None else None)
        )
        if b.ok is False:
            g = p.idea(
                "copy",
                a.ad,
                aim=f"The tested opening line “{line}” sold more but its {p.mx} missed the {pct(p.lim)} limit. Write a different opening line that should improve the {p.mx}.",
            )
            p.recs.append(
                {
                    "ad_variant_id": a.ad_id,
                    "element": "opening line",
                    "proposed_change": f"Test the line “{g['line']}” in place of the line that missed the limit.",
                    "reference": f"{b.ad_id} first line: “{line}”",
                    "reason": g["why"],
                    "source_id": b.ad_id,
                }
            )
            p.note(
                "proposed_test",
                ad_id=a.ad_id,
                varied=["opening line"],
                idea_by=g["by"],
                critic=g["critic"],
                **({"call": g["call"]} if "call" in g else {}),
            )
            p.idea_line = ideate.sentence(g, a.ad_id)
            arms2, var = [f"Current {a.ad_id} copy", f"{a.ad_id} with the new opening line"], ["opening line"]
        else:
            p.recs.append(
                {
                    "ad_variant_id": b.ad_id,
                    "element": "opening line",
                    "proposed_change": f"Keep “{line}” as the test line and do not roll it out yet.",
                    "reference": f"{b.ad_id} first line: “{line}”",
                    "reason": "The line has not had a clean, settled readout.",
                    "source_id": b.ad_id,
                }
            )
            arms2, var = [f"{a.ad_id} original opening", f"{b.ad_id} with the added opening line"], ["opening line"]
        if dirty or b.ok is False:
            p.comps.append(
                {
                    "status": "proposed",
                    "comparison_id": None,
                    "arms": arms2,
                    "varied": var,
                    "held_fixed": held(p, a.ad, a, ["one fixed assignment roster"]),
                    "decision_rule": (fix + " " if fix else "") + rule(p),
                }
            )
            p.say.append(
                "Rerun it as a fresh randomized test with one fixed roster and no audience expansion."
                if dirty
                else f"Next, test an opening line aimed at the {p.mx}."
            )
        elif fix:
            p.say.append(fix)
    else:
        p.recs.append(
            {
                "ad_variant_id": b.ad_id,
                "element": "opening line",
                "proposed_change": f"Keep the opening line “{line}” in the next {place(b)} booking.",
                "reference": f"{b.ad_id} first line: “{line}”",
                "reason": "It was the only change in a clean randomized test.",
                "source_id": b.ad_id,
            }
        )
        p.say.append(f"Carry forward the opening line for this {place(b)} audience only. No rerun is needed to use it here.")
    p.say.append(leftover(p))


def h_audit(p):
    p.kind = "audited_share"
    extra = "live-mode" in p.q.lower()
    if extra:
        bad = set()
        for ln in p.elig:
            m = [s for s in ln.all_sec if s["metric"] == "live_mode_misrouting_rate"]
            s = max(m, key=lambda r: r["reported_on"]) if m else None
            n = s["numerator"] if s else None
            ln.misroutes = (n, s["denominator"]) if s else None
            if n != 0:
                bad.add(id(ln))
            if s:
                p.ref(s["report_id"], f"Live-mode misroutes for {ln.ad_id}: {n} of {s['denominator']}.")
            p.metric_extra.setdefault(id(ln), {})["check"] = {
                "name": "live_mode_misroutes",
                "value": n,
                "denominator": s["denominator"] if s else None,
                "required": 0,
                "meets_requirement": None if n is None else n == 0,
            }
            p.note("zero_live_mode_misroutes", ad_id=ln.ad_id, misroutes=n)
        p.keep = lambda ln: id(ln) not in bad
    p.fund()
    p.say += [fund_sentence(p)] + funded_detail(p)
    if not p.alloc:
        for ln in p.elig:
            p.say.append(
                f"{cap1(ln.ad_id)}: {sec(p, ln)}"
                + (
                    f", although it had {ln.misroutes[0]} live-mode misroutes in {ln.misroutes[1]} reviews."
                    if extra and ln.misroutes
                    else "."
                )
            )
    for ln in p.elig:
        if p.alloc and ln not in p.funded():
            cheaper = ln.cpo and p.funded()[0].cpo and ln.cpo < p.funded()[0].cpo
            p.say.append(
                f"{cap1(ln.ad_id)} "
                + (f"is cheaper at {usd(ln.cpo)} per {p.ev1}, but " if cheaper else "")
                + (sec(p, ln) if cheaper else f"does not qualify: {sec(p, ln)}" if ln.ok is not True else f"costs more at {usd(ln.cpo)}")
                + "."
            )
    if extra and p.alloc:
        n = p.funded()[0].misroutes
        p.say.append(f"The separate live-mode review also shows {n[0]} misroutes in {n[1]} checks.")
    p.say.append(leftover(p))


# ---- one-off requests ----
def h_reconcile(p):
    p.kind = "signed_reconciliation"
    p.fund()
    p.say += [fund_sentence(p)] + funded_detail(p) + standard_tail(p, 2)
    for ln in p.elig:
        rows = sorted((o for o in ln.all_out if o["event"] == p.req["success_event"]), key=lambda o: o["reported_on"])
        used = ln.outs[0]
        for o in rows:
            if o is used:
                continue
            ops = (o["measurement_definition"] or "").startswith("Operational")
            p.ref(
                o["report_id"],
                f"{'Operational dashboard export' if ops else 'Earlier signed snapshot'} for {ln.ad_id}: {o['count']}. Not used for the plan.",
            )
            p.say.append(
                f"For {ln.ad_id}, the {'dashboard’s newer ' + str(o['count']) + ' shows demand only' if ops else 'earlier signed count of ' + str(o['count']) + ' was replaced'}; the latest signed seven-day count is {used['count']}."
            )
    p.say.append(leftover(p))


def h_discrepancy(p):
    p.kind = "reported_discrepancy"
    p.fund()
    fun = next(f for ln in p.elig for f in ln.funnel if f)
    p.say.append(f"The counts disagree because {step(fun['event'])} are an early step, while the final result counts only signed {p.evn}.")
    for ln in p.elig:
        rows = [o for o in ln.all_out if o["event"] == p.req["success_event"]]
        used, f = ln.outs[0], ln.funnel[0]
        if not used or not f:
            continue
        old = [o for o in rows if o is not used]
        for o in old:
            p.ref(o["report_id"], f"Cumulative snapshot for {ln.ad_id}: {o['count']}. Replaced by the signed review.")
            m = re.search(r"Exclusions include (.*?)\.", used["measurement_definition"] or "")
            p.say.append(
                f"For {ln.ad_id}, {f['count']:,} {step(f['event'])} led to a first count of {o['count']}, and the signed review cut that to {used['count']}."
                + (f" Exclusions included {m[1]}." if m else "")
            )
        if not old:
            p.say.append(f"For {ln.ad_id}, {f['count']:,} became {used['count']}.")
        p.ref(f["report_id"], f"{f['count']:,} {step(f['event'])} for {ln.ad_id}. An early step, not the qualifying result.")
    p.say += [fund_sentence(p)] + funded_detail(p) + standard_tail(p, 2) + [leftover(p)]


def h_bounds(p):
    p.kind = "bounded_rate"
    tot = int(re.search(r"fixed (\d+)-checkout cohort", p.q)[1])
    adj = int(re.search(r"cohort: (\d+) have been adjudicated", p.q)[1])
    n = int(re.search(r"handoff records (\d+) misroutes among", p.q)[1])
    un = tot - adj
    lo, hi = 100.0 * n / tot, 100.0 * (n + un) / tot
    spare = math.floor(p.lim / 100 * tot + EPS) - n
    tests = analyzed(p)
    es = next(ln for ln in p.elig if ln.rate is None)
    passes = hi <= p.lim + EPS
    tongue = language(es.ad["ad_copy"] or "", es.scope["language"])
    if passes:
        es.ok = True
    p.metric_extra[id(es)] = {"bounds": (lo, hi, spare, un, n, tot)}
    p.note(
        "bounded_secondary",
        ad_id=es.ad_id,
        best_case_pct=lo,
        worst_case_pct=hi,
        limit=p.lim,
        additional_misroutes_tolerated=spare,
        unresolved=un,
        passes=passes,
    )
    p.fund()
    for tid, rows, arms in tests:
        if len(arms) > 1:
            a, b, _ = add_analyzed(
                p,
                tid,
                rows,
                arms,
                f"The {tongue} {p.mx} is bounded between {pct(lo)} and {pct(hi)} until the last {un} checkouts are resolved.",
            )
    p.say.append(fund_sentence(p))
    p.say.append(
        f"The {tongue} {es.ad_id} has {n} known misroute{'' if n == 1 else 's'} and {un} open checkouts out of {tot}, so its rate is {pct(lo)} at best and {pct(hi)} at worst against the {pct(p.lim)} limit."
    )
    p.say.append(
        f"It can take at most {spare} more misroute{'s' if spare != 1 else ''}, and "
        + (f"only {un} remain open, so it passes even in the worst case." if passes else f"{un} are still open, so the worst case fails.")
    )
    f = p.funded()[0] if p.alloc else None
    if f is es:
        es.ok = None
        p.say.append(f"It produced {perf(p, es)}, against {usd(a.cpo)} each for {a.ad_id}.")
    elif f:
        p.say += funded_detail(p, named=True)
        p.say.append(f"{cap1(es.ad_id)} is cheaper at {usd(es.cpo)} per {p.ev1} but cannot be approved on today’s evidence.")
    p.say.append(
        "A corrected audit that raises the known misroutes or the open count would reverse this."
        if passes
        else f"A final audit that finds {f'no more than {spare} more misroute' + ('s' if spare != 1 else '') if spare >= 0 else 'fewer misroutes'} would put {es.ad_id} at or under {pct(p.lim)} and change the choice."
    )
