"""Turns raw records into one evidence line per (scope, ad), pooling only audited multi-delivery arms."""

from .metrics import passes, pick_outcome, pick_secondary

POOL_BLOCKERS = (
    "never used the first-install assignment roster",
    "cannot clear household overlap",
    "No cross-list receipt",
    "unlinked roster",
    "Refill delivery",
)


class Line:
    def __init__(self, scope, ad, deliveries):
        self.scope, self.ad, self.d = scope, ad, deliveries
        self.sid, self.ad_id = scope["scope_id"], ad["ad_id"]
        self.spend = sum(d["spend_usd"] for d in deliveries)
        self.cap = None  # usable cap for this ad in this scope (None = no separate ad cap)
        self.limit = None  # ad_limits row in force
        self.other_limits = []
        self.unit_value = None
        self.notes = []

    def settle(self, tools, req):
        ev, met = req["success_event"], req["secondary_metric"]
        self.outs, self.secs, self.funnel, self.all_out, self.all_sec = [], [], [], [], []
        for d in self.d:
            o, s = tools.outcomes(d["delivery_id"]), tools.secondary(d["delivery_id"])
            self.all_out += o
            self.all_sec += s
            self.outs.append(pick_outcome(o, ev))
            self.secs.append(pick_secondary(s, met))
            f = [r for r in o if r["stage"] == "funnel" and not (r["measurement_definition"] or "")]
            self.funnel.append(f[0] if f else next((r for r in o if r["stage"] == "funnel"), None))
        self.segments = [g for d in self.d for g in tools.segments(d["delivery_id"])]
        known = all(o and o["count"] is not None for o in self.outs)
        self.outcomes = sum(o["count"] for o in self.outs) if known else None
        self.primary_status = "confirmed" if known else ("pending" if any(o for o in self.outs) else "unavailable")
        sknown = all(s and s["numerator"] is not None for s in self.secs)
        self.num = sum(s["numerator"] for s in self.secs) if sknown else None
        self.den = (
            sum(s["denominator"] for s in self.secs) if all(self.secs) and all(s["denominator"] is not None for s in self.secs) else None
        )
        self.rate = 100.0 * self.num / self.den if sknown and self.den else None
        self.sec_status = (
            "confirmed" if self.rate is not None else ("pending" if any(s and s["settles_on"] for s in self.secs) else "unavailable")
        )
        self.op, self.lim = req["secondary_operator"], float(req["secondary_limit_pct"])
        self.ok = passes(self.op, self.rate, self.lim)
        v = self.unit_value
        if v is None and req["outcome_value_usd"]:
            v = float(req["outcome_value_usd"]) - float(req["incentive_cost_usd"] or 0)
        self.unit_value = v
        return self

    @property
    def cpo(self):
        return self.spend / self.outcomes if self.outcomes else None

    @property
    def net(self):
        return None if self.outcomes is None or self.unit_value is None else self.outcomes * self.unit_value - self.spend

    @property
    def per_dollar(self):
        """Ranking key: outcomes (or net value) per historical dollar. Higher is better."""
        if self.outcomes is None or not self.spend:
            return None
        if self.unit_value is not None:
            return self.net / self.spend
        return self.outcomes / self.spend


def build_lines(tools, req, trace):
    lines, scopes = [], tools.scopes()
    for s in scopes:
        dels = tools.deliveries(s["scope_id"])
        current, other = tools.limits(s["scope_id"])
        groups = {}
        for d in dels:
            groups.setdefault(d["ad_id"], []).append(d)
        for ad_id, ds in groups.items():
            poolable = True
            if len(ds) > 1:
                notes = " ".join(
                    r["assignment_method"] for rows in tools.comparisons([d["delivery_id"] for d in ds]).values() for r in rows
                )
                poolable = bool(notes) and not any(b in notes for b in POOL_BLOCKERS)
                trace.append({"step": "pooling", "ad_id": ad_id, "deliveries": [d["delivery_id"] for d in ds], "pooled": poolable})
            for part in [ds] if poolable else [[d] for d in ds]:
                ln = Line(s, tools.ad(ad_id), part)
                ln.limit = current.get(ad_id)
                ln.other_limits = [r for r in other if r["ad_id"] == ad_id]
                if ln.limit:
                    ln.cap = ln.limit["max_spend_usd"]
                    if ln.limit["remaining_capacity"] == 0:
                        ln.cap = 0.0
                lines.append(ln)
    return scopes, lines
