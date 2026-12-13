"""Metric reconstruction. Rates are always computed from counts, never from quoted percentages."""

EPS = 1e-9


def r2(x):
    return None if x is None else round(x + 0.0, 2)


def money(x):
    x = r2(x)
    return int(x) if x == int(x) else x


def passes(op, rate, limit):
    if rate is None:
        return None
    return rate <= limit + EPS if op == "<=" else rate >= limit - EPS


def pick_outcome(rows, event):
    """Latest signed qualifying report by the cutoff. Operational dashboard exports never replace a signed count."""
    rows = [
        r
        for r in rows
        if r["event"] == event
        and not (r["measurement_definition"] or "").startswith(("Operational dashboard", "Planning deck", "Provisional"))
    ]
    if not rows:
        return None
    return max(rows, key=lambda r: (r["reported_on"], int(r["report_id"].split("_")[1])))


def pick_secondary(rows, metric):
    rows = [r for r in rows if r["metric"] == metric]
    if not rows:
        return None
    return max(rows, key=lambda r: (r["reported_on"], int(r["report_id"].split("_")[1])))
