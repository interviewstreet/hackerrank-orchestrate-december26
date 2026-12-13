"""Turns a finished plan into one output.csv row."""

import json

from .metrics import money, r2
from .text import cap1, day, event, limit_text, pct, usd

HEADER = [
    "case_id",
    "allocations_json",
    "unallocated_budget_usd",
    "decision_metrics_json",
    "creative_recommendations_json",
    "comparisons_json",
    "evidence_refs_json",
    "rationale",
]
GOAL = {"cost_per_outcome": "Lowest cost per", "maximize_outcomes": "Most", "net_value": "Most net value from"}


def num(x):
    return None if x is None else money(x)


def metric_entry(p, ln):
    obj = p.req["objective"]
    x = p.metric_extra.get(id(ln), {})
    val = ln.net if obj == "net_value" else ln.outcomes if obj.startswith("max") else ln.cpo
    entry = {
        "ad_variant_id": ln.ad_id,
        "scope": {"scope_id": ln.sid},
        "spend_usd": num(ln.spend),
        "qualifying_outcomes": ln.outcomes,
        "primary": {"name": obj, "unit": "count" if obj.startswith("max") else "USD", "value": num(val), "status": ln.primary_status},
    }
    if x.get("projection") is not None:
        n, price = x["projection"], x["price"]
        v = x.get("net") if obj == "net_value" else n if obj.startswith("max") else (price / n if n else None)
        entry["primary"].update(value=num(v), status="projected")
        entry["projected_spend_usd"], entry["projected_outcomes"] = num(price), n
    sec = {
        "name": p.req["secondary_metric"],
        "unit": "percent",
        "value": num(ln.rate),
        "numerator": ln.num,
        "denominator": ln.den,
        "status": ln.sec_status,
        "limit": num(ln.lim),
        "operator": ln.op,
        "meets_limit": ln.ok,
    }
    if "bounds" in x:
        lo, hi, spare, un, n, tot = x["bounds"]
        sec.update(
            value=None,
            numerator=n,
            denominator=tot,
            status="partial_window",
            meets_limit=True if hi <= ln.lim + 1e-9 else None,
            best_case_pct=num(lo),
            worst_case_pct=num(hi),
            unresolved=un,
            additional_failures_tolerated=spare,
        )
    if "planned_rate" in x:
        a, b = x["planned_rate"]
        entry["projected_secondary"] = {"value": num(100.0 * a / b), "numerator": a, "denominator": b}
    entry["secondary"] = sec
    if "check" in x:
        entry["additional_check"] = x["check"]
    return entry


def base_refs(p):
    r = p.req
    out = [
        {
            "source_id": r["case_id"],
            "detail": f"{GOAL.get(r['objective'], cap1(r['objective']))} {p.ev1 if r['objective'] == 'cost_per_outcome' else p.evn}. "
            f"The budget is {usd(p.budget)} and the evidence cutoff is {day(r['as_of'])}.",
        }
    ]

    def add(sid, detail):
        if sid and all(o["source_id"] != sid for o in out):
            out.append({"source_id": sid, "detail": detail})

    funded = p.funded()
    for ln in p.elig:
        s = ln.scope
        add(
            s["scope_id"],
            f"Eligible placement in {s['region']}."
            + (f" Spend cap {usd(s['max_spend_usd'])}." if s["max_spend_usd"] is not None else " No separate placement cap."),
        )
    for ln in p.elig:
        for o in ln.outs:
            if o:
                add(
                    o["report_id"],
                    f"{ln.scope['region']} qualifying outcome report for {ln.ad_id}: "
                    + (
                        f"{o['count']} {event(r['success_event'], o['count'])}."
                        if o["count"] is not None
                        else "still under review" + (f", expected {day(o['settles_on'])}." if o["settles_on"] else ".")
                    ),
                )
        for c in ln.secs:
            if not c:
                continue
            if c["numerator"] is None:
                add(
                    c["report_id"],
                    f"{cap1(p.mx)} for {ln.ad_id} is {'pending' if c['settles_on'] else 'not available'}."
                    + (f" Expected {day(c['settles_on'])}." if c["settles_on"] else ""),
                )
            else:
                add(
                    c["report_id"],
                    f"{cap1(p.mx)} for {ln.ad_id} was {c['numerator']} of {c['denominator']}"
                    + (f" over {c['window_days']} days." if c.get("window_days") else "."),
                )
    for ln in p.elig:
        if ln.limit and ln.limit["max_spend_usd"] is not None and (ln in funded or ln.cap == 0):
            add(
                ln.limit["limit_id"],
                f"Spend limit for {ln.ad_id} in {ln.scope['region']} is {usd(ln.cap)}, effective {day(ln.limit['effective_on'])}.",
            )
    for ln in p.elig:
        if ln in funded:
            for d in ln.d:
                add(
                    d["delivery_id"],
                    f"{cap1(ln.ad_id)} ran in {ln.scope['region']} on {day(d['delivery_date'])} and spent {usd(d['spend_usd'])}.",
                )
    for ln in p.out:
        o = ln.outs[0]
        if o and o["count"] is not None:
            s = ln.scope
            add(
                ln.sid,
                f"{s['region']} {s['device']} {s['os']} placement is not eligible for this request, so its {o['count']} {event(r['success_event'], o['count'])} from {ln.ad_id} are context only.",
            )
            add(o["report_id"], f"Ineligible {s['region']} result for {ln.ad_id}: {o['count']}.")
    for x in p.refs:
        add(x["source_id"], x["detail"])
    return out


def rationale(p):
    seen, out = set(), []
    for s in p.say:
        s = (s or "").strip()
        if s and s not in seen:
            seen.add(s)
            out.append(s if s.endswith((".", "!", "?", "”")) else s + ".")
    return " ".join(out)


def dumps(x):
    return json.dumps(x, ensure_ascii=False, separators=(",", ":"))


def row(p):
    alloc = [{"ad_variant_id": ln.ad_id, "scope": {"scope_id": ln.sid}, "allocation_usd": num(a)} for ln, a in p.alloc]
    return {
        "case_id": p.req["case_id"],
        "allocations_json": dumps(alloc),
        "unallocated_budget_usd": str(num(p.left)),
        "decision_metrics_json": dumps([metric_entry(p, ln) for ln in p.elig]),
        "creative_recommendations_json": dumps(p.recs),
        "comparisons_json": dumps(p.comps),
        "evidence_refs_json": dumps(base_refs(p)),
        "rationale": rationale(p),
    }


__all__ = ["HEADER", "row", "rationale", "pct", "limit_text", "r2"]
