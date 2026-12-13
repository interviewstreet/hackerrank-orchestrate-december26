"""Budget allocation: greedy by outcomes (or net value) per historical dollar, inside every cap."""


def scope_room(scope, budget):
    cap = scope["max_spend_usd"]
    return budget if cap is None else cap


def allocate(lines, budget, shared_cap=None, shared_ads=(), keep=lambda ln: True, trace=None):
    left, shared = budget, shared_cap
    room, adroom, out = {}, {}, []
    cands = [
        ln
        for ln in lines
        if ln.scope["eligible"] == 1 and ln.ok is True and ln.outcomes and ln.per_dollar is not None and ln.per_dollar > 0 and keep(ln)
    ]
    cands.sort(key=lambda ln: (-ln.per_dollar, ln.rate if ln.op == "<=" else -ln.rate, ln.ad_id))
    for ln in cands:
        room.setdefault(ln.sid, scope_room(ln.scope, budget))
        key = (ln.sid, ln.ad_id)
        if key in adroom:
            continue
        adroom[key] = ln.cap if ln.cap is not None else budget
        amt = min(left, room[ln.sid], adroom[key])
        if shared is not None and (not shared_ads or ln.ad_id in shared_ads):
            amt = min(amt, shared)
        if trace is not None:
            trace.append(
                {
                    "step": "allocate",
                    "scope_id": ln.sid,
                    "ad_id": ln.ad_id,
                    "per_dollar": round(ln.per_dollar, 4),
                    "ad_cap": ln.cap,
                    "scope_room": room[ln.sid],
                    "budget_left": left,
                    "amount": max(amt, 0),
                }
            )
        if amt <= 0:
            continue
        left -= amt
        room[ln.sid] -= amt
        if shared is not None and (not shared_ads or ln.ad_id in shared_ads):
            shared -= amt
        out.append((ln, amt))
    return out, left
