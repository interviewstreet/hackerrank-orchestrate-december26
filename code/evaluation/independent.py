"""Second opinion on a finished run, from the raw request and raw data only.

    python code/evaluation/independent.py output.csv [--report code/evaluation/results/independent.json]

It imports nothing from the agent package and reads neither the traces nor the parsed rules. Rules are found by
pairing numbers with nearby words instead of by sentence patterns; limits are applied to the output; optimality is
tested by trying to move money rather than by filling in priority order. It shares two things with production that
no checker can avoid: the column meanings of the dataset and the words that mark a note as a proposal or a
dashboard figure. It was written by the same author, so shared misreadings of the business rules remain possible.

Findings are of three kinds: violation (the output breaks a rule or misstates a figure), disagreement (the
verifier reads a condition differently or cannot explain a figure in the request) and abstention (no money was
allocated and a person has to look).
"""
from __future__ import annotations

import argparse
import collections
import csv
import itertools
import json
import math
import re
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "dataset"
CENT = 0.011
UNSETTLED_MARKS = ("Operational dashboard", "Dashboard placeholder", "Planning deck", "Provisional browser-session")
PROPOSAL_MARKS = ("Next booking proposal", "Next-cycle finance", "Next roster refresh")


def _query(database: str, sql: str, *args) -> list[dict]:
    connection = sqlite3.connect(f"file:{(DATA / database).as_posix()}?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in connection.execute(sql, args)]
    finally:
        connection.close()


class Raw:
    def __init__(self):
        def group(database, table, key):
            found = collections.defaultdict(list)
            for row in _query(database, f"SELECT * FROM {table}"):
                found[row[key]].append(row)
            return found

        self.scopes = group("case_scopes.sqlite", "case_scopes", "case_id")
        self.deliveries = group("delivery_report.sqlite", "delivery_report", "scope_id")
        self.outcomes = group("outcome_reports.sqlite", "outcome_reports", "delivery_id")
        self.secondary = group("secondary_reports.sqlite", "secondary_reports", "delivery_id")
        self.limits = group("ad_limits.sqlite", "ad_limits", "scope_id")
        # When each citable row became known.
        self.dated = {}
        for database, table, key, columns in (
                ("delivery_report.sqlite", "delivery_report", "delivery_id", ("delivery_date",)),
                ("outcome_reports.sqlite", "outcome_reports", "report_id", ("reported_on",)),
                ("secondary_reports.sqlite", "secondary_reports", "report_id", ("reported_on",)),
                ("video_segment_metrics.sqlite", "video_segment_metrics", "segment_report_id", ("reported_on",)),
                ("ab_tests.sqlite", "ab_tests", "comparison_id", ("reported_on",)),
                ("ad_limits.sqlite", "ad_limits", "limit_id", ("effective_on", "reported_on"))):
            for row in _query(database, f"SELECT * FROM {table}"):
                self.dated[row[key]] = max(row[c] for c in columns)
        self.copy = {r["ad_id"]: r["ad_copy"] or "" for r in _query("ads.sqlite", "SELECT * FROM ads")}


def requests(name: str) -> dict:
    with open(DATA / name, encoding="utf-8-sig", newline="") as handle:
        return {r["case_id"]: r for r in csv.DictReader(handle)}


def _money(text: str) -> float:
    return float(text.replace(",", ""))


def _near(question: str, figure: re.Match, words: str, reach: int = 90) -> bool:
    """Whether one of the words appears in the same sentence within reach of the figure."""
    left = re.split(r"[.?!]\s", question[max(0, figure.start() - reach):figure.start()])[-1]
    right = re.split(r"[.?!](?:\s|$)", question[figure.end():figure.end() + reach])[0]
    return bool(re.search(words, f"{left} {figure.group(0)} {right}", re.I))


def obligations(request: dict) -> tuple[dict, list[str]]:
    """Rules read from the question, and the figures no rule or field explains."""
    q, as_of = request["question"], request["as_of"]
    budget, limit = _money(request["budget_usd"]), float(request["secondary_limit_pct"])
    found: dict = {}
    unexplained: list[str] = []

    lowered = q.lower()
    if "shared cap" in lowered:
        dated = [(d, _money(v)) for d, v in re.findall(r"(\d{4}-\d\d-\d\d)\D{1,15}?\$([\d,.]*\d)", q)
                 if d <= as_of]
        covered = re.search(r"cap[^.]*?\b(ad_\d+)\b[^.]*?\b(ad_\d+)\b", q, re.I)
        if dated and covered:
            found["shared_cap"] = (set(covered.groups()), max(dated)[1])
    values = {}
    for sentence in re.split(r"(?<=[.?!])\s+(?=[A-Z])", q):
        published = re.search(r"\d{4}-\d\d-\d\d", sentence)
        if "contribution terms" in sentence and published and published.group(0) <= as_of:
            values.update({ad: _money(v) for v, ad in re.findall(r"\$([\d,.]*\d)[^$]*?\b(ad_\d+)", sentence)})
    if values:
        found["values"] = values
    number = re.search(r"at least (\d+)[^.$%]{0,30}?\b(?:outcomes|results|conversions)\b", lowered)
    if number:
        found["min_outcomes"] = int(number.group(1))
    if re.search(r"complete block|full-budget alternatives|partial blocks", lowered):
        found["single_booking"] = True
    if "fixed booking options" in lowered:
        found["bundle"] = True
    market = re.search(r"(\d+(?:\.\d+)?)%[^.]{0,40}\bevery funded market", lowered)
    if market:
        found["per_market_cap"] = float(market.group(1))
    if re.search(r"require zero[^.]*misroutes|both safety checks", lowered):
        found["zero_misroutes"] = True
    cohort = re.search(r"(\d+) have been adjudicated and (\w+) are unresolved", q)
    if cohort:
        seen = re.search(r"records (\d+) misroutes", q)
        size = re.search(r"(\d+)-checkout cohort", q)
        words = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5}
        count = words.get(cohort.group(2)) or (int(cohort.group(2)) if cohort.group(2).isdigit() else None)
        if seen and size and count:
            found["worst_case"] = (int(size.group(1)), int(seen.group(1)) + count)

    for figure in re.finditer(r"\$\s?([\d,]*\.?\d+)|\b(\d[\d,]*(?:\.\d+)?)\s?dollars\b", q):
        amount = _money(figure.group(1) or figure.group(2))
        if (amount == budget or _near(q, figure, r"shared cap|contribution|per qualifying|per arm|each arm|setup fee|"
                                              r"spend \$|bundle|spend\b[^.]* on ad_|per \$\d+ of observed")):
            if _near(q, figure, r"\b(?:left|available|to commit|on hand)\b") and amount != budget \
                    and "shared cap" not in lowered:
                unexplained.append(f"stated money ${amount:g} differs from the budget field ${budget:g}")
            continue
        unexplained.append(f"{figure.group(0)} is not the budget and no rule explains it")
    for figure in re.finditer(r"\b(\d+(?:\.\d+)?)\s?(?:%|percent\b)", q):
        value = float(figure.group(1))
        if value != limit and not _near(q, figure, r"crop|top \d+%|crop condition|every funded market"):
            unexplained.append(f"{figure.group(0)} is not the secondary limit and no rule explains it")
    return found, unexplained


def placements(raw: Raw, request: dict, rules: dict) -> dict:
    """Every ad and scope the request may fund, with figures pooled up to the cutoff."""
    as_of, event, metric = request["as_of"], request["success_event"], request["secondary_metric"]
    result = {}
    for scope in raw.scopes[request["case_id"]]:
        if not scope["eligible"]:
            continue
        by_ad = collections.defaultdict(list)
        for row in raw.deliveries[scope["scope_id"]]:
            if row["delivery_date"] <= as_of:
                by_ad[row["ad_id"]].append(row)
        for ad, rows in by_ad.items():
            counts, pairs, check_rows = [], [], []
            for row in rows:
                settled = [o for o in raw.outcomes[row["delivery_id"]] if o["event"] == event and o["reported_on"] <= as_of
                           and not (o["measurement_definition"] or "").startswith(UNSETTLED_MARKS)]
                last = max(settled, key=lambda o: (o["reported_on"], o["report_id"]), default=None)
                counts.append(None if last is None else last["count"])
                reports = [s for s in raw.secondary[row["delivery_id"]] if s["metric"] == metric and s["reported_on"] <= as_of]
                report = max(reports, key=lambda s: (s["reported_on"], s["report_id"]), default=None)
                check_rows.append(report)
                pairs.append(None if report is None or report["numerator"] is None
                             else (report["numerator"], report["denominator"]))
            spend = sum(r["spend_usd"] for r in rows)
            outcomes = None if None in counts else sum(counts)
            top, bottom = (None, None) if None in pairs else (sum(p[0] for p in pairs), sum(p[1] for p in pairs))
            pending = any(r is not None and r["numerator"] is None for r in check_rows)
            if pending and "worst_case" in rules and re.search("[áéíóúñ¿¡]", raw.copy.get(ad, "")):
                bottom, top = rules["worst_case"]
            notes = [n for n in raw.limits[scope["scope_id"]] if n["ad_id"] == ad and n["effective_on"] <= as_of
                     and n["reported_on"] <= as_of and not n["reason"].startswith(PROPOSAL_MARKS)]
            ceilings = [n for n in notes if not re.search(r"indivisible booking|booking quote|^Signed account finance", n["reason"])]
            quotes = [n for n in notes if re.search(r"indivisible booking|booking quote|^Signed account finance", n["reason"])]
            current = max(ceilings, default=None, key=lambda n: (n["effective_on"],
                                                                 n["reason"].startswith(("Signed", "Current")), n["limit_id"]))
            ceiling = math.inf
            if current:
                if current["max_spend_usd"] is not None:
                    ceiling = current["max_spend_usd"]
                if current["remaining_capacity"] is not None and outcomes:
                    ceiling = min(ceiling, math.floor(current["remaining_capacity"] * spend / outcomes * 100) / 100)
                if current["remaining_capacity"] == 0:
                    ceiling = 0
            result[(ad, scope["scope_id"])] = {
                "ad": ad, "scope": scope["scope_id"], "region": scope["region"], "spend": spend, "outcomes": outcomes,
                "rate": None if top is None or not bottom else 100 * top / bottom, "ceiling": ceiling, "quotes": quotes,
                "scope_cap": math.inf if scope["max_spend_usd"] is None else scope["max_spend_usd"],
                "deliveries": [r["delivery_id"] for r in rows]}
    return result


def _passes_limit(rate: float | None, request: dict) -> bool:
    if rate is None:
        return False
    limit = float(request["secondary_limit_pct"])
    return rate <= limit + 1e-9 if request["secondary_operator"] == "<=" else rate >= limit - 1e-9


def _net_per_outcome(request: dict, rules: dict, p: dict) -> float | None:
    incentive = float(request["incentive_cost_usd"] or 0)
    for note in p["quotes"]:
        told = re.search(r"Contribution is \$([\d.]+)", note["reason"])
        if told:
            return float(told.group(1)) - incentive
    value = rules.get("values", {}).get(p["ad"]) if "values" in rules else (
        float(request["outcome_value_usd"]) if request["outcome_value_usd"] else None)
    return None if value is None else value - incentive


def _fundable(request: dict, rules: dict, p: dict) -> str | None:
    if p["scope_cap"] == 0 or p["ceiling"] == 0:
        return "has no room"
    if not p["outcomes"]:
        return "has no settled outcomes"
    if not _passes_limit(p["rate"], request):
        return "fails or lacks the secondary limit"
    if p["outcomes"] < rules.get("min_outcomes", 0):
        return "has fewer outcomes than the request requires"
    return None


def _zero_misroutes(raw: Raw, request: dict, p: dict) -> bool:
    for delivery in p["deliveries"]:
        latest: dict = {}
        for row in raw.secondary[delivery]:
            if "live_mode" in row["metric"] and row["metric"] != request["secondary_metric"] and row["reported_on"] <= request["as_of"]:
                if row["metric"] not in latest or row["reported_on"] >= latest[row["metric"]]["reported_on"]:
                    latest[row["metric"]] = row
        if not latest or any(r["numerator"] != 0 for r in latest.values()):
            return False
    return True


def _quote(p: dict, finance: bool) -> float | None:
    notes = [n for n in p["quotes"] if n["reason"].startswith("Signed account finance" if finance else "Signed")]
    if not finance:
        notes = [n for n in notes if not n["reason"].startswith("Signed account finance")]
    latest = max(notes, default=None, key=lambda n: (n["effective_on"], n["limit_id"]))
    return latest["max_spend_usd"] if latest else None


def check_case(raw: Raw, request: dict, row: dict) -> list[dict]:
    findings: list[dict] = []

    def report(kind: str, code: str, detail: str) -> None:
        findings.append({"kind": kind, "code": code, "detail": detail})

    allocations = json.loads(row["allocations_json"])
    budget = _money(request["budget_usd"])
    paid = {(a["ad_variant_id"], a["scope"]["scope_id"]): float(a["allocation_usd"]) for a in allocations}
    total = sum(paid.values())
    if total > budget + CENT:
        report("violation", "over_budget", f"${total:g} of ${budget:g}")
    if abs(budget - total - float(row["unallocated_budget_usd"])) > CENT:
        report("violation", "unallocated_wrong", f"states {row['unallocated_budget_usd']}, is {budget - total:g}")

    for ref in json.loads(row["evidence_refs_json"]):
        if raw.dated.get(ref["source_id"], "") > request["as_of"]:
            report("violation", "evidence_after_cutoff", f"{ref['source_id']} dated {raw.dated[ref['source_id']]}")

    rules, unexplained = obligations(request)
    if not allocations and row["rationale"].startswith("Manual review required"):
        report("abstention", "manual_review", row["rationale"][:200])
        return findings
    for item in unexplained:
        report("disagreement", "unexplained_figure", item)

    options = placements(raw, request, rules)
    for metric in json.loads(row["decision_metrics_json"]):
        p = options.get((metric["ad_variant_id"], metric["scope"]["scope_id"]))
        if not p:
            report("violation", "metric_for_ineligible", f"{metric['ad_variant_id']} {metric['scope']['scope_id']}")
            continue
        if "spend_usd" in metric and abs(metric["spend_usd"] - p["spend"]) > CENT:
            report("violation", "spend_misstated", f"{p['ad']}: {metric['spend_usd']} vs {p['spend']:.2f}")
        if "qualifying_outcomes" in metric and metric["qualifying_outcomes"] != p["outcomes"]:
            report("violation", "outcomes_misstated", f"{p['ad']}: {metric.get('qualifying_outcomes')} vs {p['outcomes']}")
        primary = metric.get("primary") or {}
        value, name = primary.get("value"), primary.get("name")
        if value is not None and p["outcomes"]:
            per = _net_per_outcome(request, rules, p)
            expected = {"cost_per_outcome": p["spend"] / p["outcomes"], "max_confirmed_outcomes": p["outcomes"],
                        "confirmed_outcomes": p["outcomes"],
                        "net_value": None if per is None else p["outcomes"] * per - p["spend"]}.get(name)
            if expected is not None and "projection" not in metric and abs(value - expected) > 0.0051:
                report("violation", "primary_misstated", f"{p['ad']}: {name} {value} vs {expected:.4f}")
            elif name not in ("cost_per_outcome", "max_confirmed_outcomes", "confirmed_outcomes", "net_value"):
                report("disagreement", "unknown_primary_metric", str(name))
        stated = (metric.get("secondary") or {}).get("value")
        if stated is not None and p["rate"] is not None and abs(stated - p["rate"]) > 0.0051:
            report("violation", "secondary_misstated", f"{p['ad']}: {stated} vs {p['rate']:.4f}")
        claimed = (metric.get("secondary") or {}).get("meets_limit")
        if claimed is not None and p["rate"] is not None and claimed != _passes_limit(p["rate"], request):
            report("violation", "limit_verdict_wrong", f"{p['ad']}: states {claimed}")

    if rules.get("bundle"):
        _check_bundle(request, paid, options, report)
        return findings

    single = rules.get("single_booking")
    finance = single and "full-budget" in request["question"]
    for key, usd in paid.items():
        p = options.get(key)
        if p is None:
            report("violation", "ineligible_placement", f"{key[0]} in {key[1]}")
            continue
        why = _fundable(request, rules, p)
        if why:
            report("violation", "unfundable_placement", f"{p['ad']} {why}")
        if rules.get("zero_misroutes") and not _zero_misroutes(raw, request, p):
            report("violation", "safety_check_not_clean", p["ad"])
        if not single and usd > p["ceiling"] + CENT:
            report("violation", "above_ad_ceiling", f"{p['ad']}: ${usd:g} over ${p['ceiling']:g}")
    by_scope: dict = collections.defaultdict(float)
    for (ad, scope), usd in paid.items():
        by_scope[scope] += usd
    for scope, usd in by_scope.items():
        cap = next((p["scope_cap"] for p in options.values() if p["scope"] == scope), math.inf)
        if usd > cap + CENT:
            report("violation", "above_scope_cap", f"{scope}: ${usd:g} over ${cap:g}")
    shared_ads, shared_usd = rules.get("shared_cap", (set(), math.inf))
    if sum(u for (ad, _), u in paid.items() if ad in shared_ads) > shared_usd + CENT:
        report("violation", "above_shared_cap", f"over ${shared_usd:g}")

    creative_blocked = {a for a in re.findall(r"(ad_\d+)[^.;]*?(?:creative|artwork|render)[^.;]*?(?:does not|fails)", row["rationale"])}
    if single:
        _check_single(request, rules, paid, options, finance, budget, report, creative_blocked, raw)
    else:
        _check_priority(raw, request, rules, paid, options, budget, report, creative_blocked, row)
    return findings


def _value_rank(request: dict, rules: dict, p: dict) -> tuple | None:
    """Smaller is better; None when the objective rules the placement out."""
    if request["objective"] == "net_value":
        value = _net_per_outcome(request, rules, p)
        if value is None or p["outcomes"] * value - p["spend"] <= 0:
            return None
        return (-(p["outcomes"] * value - p["spend"]) / p["spend"],)
    if request["objective"] == "max_confirmed_outcomes":
        return (-p["outcomes"], p["spend"] / p["outcomes"])
    return (p["spend"] / p["outcomes"],)


def _cleared(row: dict, p: dict) -> bool:
    """Whether the output itself gives no creative reason for leaving this placement out."""
    text = row["rationale"]
    return not any(p["ad"] in s and re.search(r"creative|artwork|image|render|caption|clearance|sign-off|requirement|"
                                              r"condition", s, re.I) for s in re.split(r"(?<=[.])\s+", text))


def _check_priority(raw, request, rules, paid, options, budget, report, blocked, row) -> None:
    """Try to move a dollar to a better placement; if it fits, the split was not in priority order."""
    ranked = {k: _value_rank(request, rules, p) for k, p in options.items()
              if not _fundable(request, rules, p) and (not rules.get("zero_misroutes") or _zero_misroutes(raw, request, p))}
    for key, usd in paid.items():
        if key in options and ranked.get(key) is None and request["objective"] == "net_value":
            report("violation", "negative_value_funded", key[0])
    shared_ads, shared_usd = rules.get("shared_cap", (set(), math.inf))
    donors = [None] + [k for k in paid if ranked.get(k)]
    for better, rank in ranked.items():
        if rank is None or not _cleared(row, options[better]):
            continue
        p = options[better]
        for donor in donors:
            if donor is None and budget - sum(paid.values()) <= CENT:
                continue
            if donor is not None and (donor == better or ranked[donor] <= rank):
                continue
            freed_scope = donor is not None and donor[1] == better[1]
            freed_shared = donor is not None and donor[0] in shared_ads
            in_scope = sum(u for k, u in paid.items() if k[1] == better[1])
            room = min(p["ceiling"] - paid.get(better, 0.0),
                       p["scope_cap"] - in_scope + (paid[donor] if freed_scope else 0.0))
            if better[0] in shared_ads:
                used = sum(u for k, u in paid.items() if k[0] in shared_ads)
                room = min(room, shared_usd - used + (paid[donor] if freed_shared else 0.0))
            if room > CENT:
                report("violation", "better_use_of_money", f"{'unspent money' if donor is None else donor[0]} could "
                       f"go to {better[0]} in {better[1]} (room ${room:.2f})")
                break


def _check_single(request, rules, paid, options, finance, budget, report, blocked, raw) -> None:
    if len(paid) > 1:
        report("violation", "more_than_one_booking", str(sorted(paid)))
    offers = {}
    for key, p in options.items():
        price = _quote(p, finance)
        if price is None or _fundable(request, rules, p) or price > min(budget, p["scope_cap"]) + CENT:
            continue
        projected = math.floor(p["outcomes"] * price / p["spend"] + 1e-9)
        if finance:
            value = _net_per_outcome(request, rules, p)
            score = None if value is None else projected * value - price
            if score is None or score <= 0:
                continue
        else:
            score = projected
        offers[key] = (score, price)
    for key, usd in paid.items():
        if key not in offers:
            report("violation", "booking_not_available", f"{key[0]} in {key[1]}")
        elif abs(usd - offers[key][1]) > CENT:
            report("violation", "booking_price_wrong", f"{key[0]}: ${usd:g} vs quoted ${offers[key][1]:g}")
        else:
            beaten = [k for k, (s, _) in offers.items() if s > offers[key][0] + 1e-9]
            if beaten:
                report("disagreement", "higher_booking_not_taken", f"{beaten[0][0]} scores above {key[0]}")
    if not paid and offers:
        report("disagreement", "booking_available_but_none_taken", str(sorted(offers))[:160])


def _check_bundle(request, paid, options, report) -> None:
    q, limit = request["question"], float(request["secondary_limit_pct"])
    single = {}
    for name, ad, market, orders, installs, bad in re.findall(
            r"(\w+ \w+): spend \$\d+ on (ad_\d+) in (\w+) for (\d+) qualifying orders from (\d+) installs with (\d+)", q):
        usd = int(re.search(rf"{name}: spend \$(\d+)", q).group(1))
        single[name] = [(ad, market, usd, int(orders), int(installs), int(bad))]
    pack = re.search(r"bundle: spend \$(\d+) on (\w+) (ad_\d+) for (\d+) qualifying orders and \$(\d+) on (\w+) (ad_\d+) for (\d+)", q)
    risk = re.search(r"projects (\d+) uninstall from (\d+) \w+ installs and (\d+) from (\d+)", q)
    if pack and risk:
        g, r = pack.groups(), list(map(int, risk.groups()))
        single["pack"] = [(g[2], g[1], int(g[0]), int(g[3]), r[1], r[0]), (g[6], g[5], int(g[4]), int(g[7]), r[3], r[2])]
    budget = _money(request["budget_usd"])
    market_cap = re.search(r"(\d+(?:\.\d+)?)% uninstall cap in every funded market", q)
    feasible = {}
    for size in range(1, len(single) + 1):
        for chosen in itertools.combinations(single.values(), size):
            legs = [leg for option in chosen for leg in option]
            if len({(a, m) for a, m, *_ in legs}) != len(legs):
                continue
            spend = sum(leg[2] for leg in legs)
            ok = spend <= budget and 100 * sum(x[5] for x in legs) / sum(x[4] for x in legs) <= limit + 1e-9
            for market in {leg[1] for leg in legs}:
                here = [leg for leg in legs if leg[1] == market]
                for leg in here:
                    p = next((v for v in options.values() if v["ad"] == leg[0] and v["region"] == market), None)
                    ok = ok and p is not None and sum(x[2] for x in here) <= min(p["scope_cap"], p["ceiling"]) + CENT
                if market_cap:
                    ok = ok and 100 * sum(x[5] for x in here) / sum(x[4] for x in here) <= float(market_cap.group(1))
            if ok:
                split = {(a, next(v["scope"] for v in options.values() if v["ad"] == a and v["region"] == m)): float(u)
                         for a, m, u, *_ in legs}
                feasible[tuple(sorted(split.items()))] = (sum(x[3] for x in legs), -spend)
    chosen = tuple(sorted(paid.items()))
    if paid and chosen not in feasible:
        report("violation", "bundle_not_feasible", str(chosen)[:160])
    elif feasible and (not paid or feasible[chosen] < max(feasible.values())):
        report("violation", "bundle_not_best", str(max(feasible, key=feasible.get))[:160])


def check(output: Path, names=("marketing_requests.csv", "sample_marketing_requests.csv")) -> dict:
    csv.field_size_limit(10**8)
    raw, found = Raw(), {}
    for name in names:
        found.update(requests(name))
    labels = Path(__file__).parent / "heldout" / "clearance_labels.json"
    failing = {ad for ad, v in json.loads(labels.read_text(encoding="utf-8"))["labels"].items() if v["verdict"] == "fail"} \
        if labels.exists() else set()
    cases, totals = {}, collections.Counter()
    with open(output, encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            findings = check_case(raw, found[row["case_id"]], row)
            findings += [{"kind": "violation", "code": "funded_creative_labelled_failing", "detail": a["ad_variant_id"]}
                         for a in json.loads(row["allocations_json"]) if a["ad_variant_id"] in failing]
            totals["cases"] += 1
            for kind in {f["kind"] for f in findings}:
                totals[f"cases_with_{kind}"] += 1
            if findings:
                cases[row["case_id"]] = findings
    codes = collections.Counter(f"{f['kind']}:{f['code']}" for items in cases.values() for f in items)
    return {"totals": dict(totals), "codes": dict(codes.most_common()), "cases": cases}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("output")
    parser.add_argument("--report")
    args = parser.parse_args()
    result = check(Path(args.output))
    if args.report:
        Path(args.report).write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"totals": result["totals"], "codes": result["codes"]}, indent=1))


if __name__ == "__main__":
    main()
