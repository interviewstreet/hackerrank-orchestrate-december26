"""Independent re-derivation of the constraints from the raw files.

Deliberately imports nothing from the agent package, so a retrieval or arithmetic
mistake there is not repeated here.
"""
from __future__ import annotations

import csv
import json
import re
import sqlite3
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "dataset"
STATUSES = {"confirmed", "pending", "unavailable", "partial_window", "projected"}
NON_SETTLED = ("Operational dashboard", "Dashboard placeholder", "Planning deck", "Provisional browser-session")
NOT_A_CEILING = ("Next booking proposal", "Next-cycle finance", "Next roster refresh", "Signed account finance terms")
EPS = 0.011


try:
    import requirements_check
except ImportError:  # imported as a package
    from . import requirements_check


class Records:
    def __init__(self):
        def read(name, table):
            with sqlite3.connect(f"file:{(DATA / name).as_posix()}?mode=ro", uri=True) as db:
                db.row_factory = sqlite3.Row
                return [dict(r) for r in db.execute(f"SELECT * FROM {table}")]

        self.scopes = {r["scope_id"]: r for r in read("case_scopes.sqlite", "case_scopes")}
        self.deliveries = {r["delivery_id"]: r for r in read("delivery_report.sqlite", "delivery_report")}
        self.outcomes = {r["report_id"]: r for r in read("outcome_reports.sqlite", "outcome_reports")}
        self.secondary = {r["report_id"]: r for r in read("secondary_reports.sqlite", "secondary_reports")}
        self.limits = {r["limit_id"]: r for r in read("ad_limits.sqlite", "ad_limits")}
        self.tests = defaultdict(list)
        for r in read("ab_tests.sqlite", "ab_tests"):
            self.tests[r["comparison_id"]].append(r)
        self.segments = {r["segment_report_id"]: r for r in read("video_segment_metrics.sqlite", "video_segment_metrics")}
        self.ads = {r["ad_id"]: r for r in read("ads.sqlite", "ads")}

        self.by_case = defaultdict(list)
        for scope in self.scopes.values():
            self.by_case[scope["case_id"]].append(scope)
        self.pair_deliveries = defaultdict(list)
        for d in self.deliveries.values():
            self.pair_deliveries[(d["ad_id"], d["scope_id"])].append(d)
        self.outcomes_of = defaultdict(list)
        for r in self.outcomes.values():
            self.outcomes_of[r["delivery_id"]].append(r)
        self.secondary_of = defaultdict(list)
        for r in self.secondary.values():
            self.secondary_of[r["delivery_id"]].append(r)
        self.notes_of = defaultdict(list)
        for r in self.limits.values():
            self.notes_of[(r["ad_id"], r["scope_id"])].append(r)


def requests(name="marketing_requests.csv"):
    with open(DATA / name, encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def facts(db: Records, request: dict) -> dict:
    """Spend, outcomes, secondary result and ceiling for every eligible ad and scope."""
    as_of = request["as_of"]
    out = {}
    for scope in db.by_case[request["case_id"]]:
        if not scope["eligible"]:
            continue
        for (ad, scope_id), rows in db.pair_deliveries.items():
            if scope_id != scope["scope_id"]:
                continue
            rows = [d for d in rows if d["delivery_date"] <= as_of]
            if not rows:
                continue
            spend = sum(d["spend_usd"] for d in rows)
            counts, checks = [], []
            for d in rows:
                seen = [r for r in db.outcomes_of[d["delivery_id"]]
                        if r["event"] == request["success_event"] and r["reported_on"] <= as_of
                        and not (r["measurement_definition"] or "").startswith(NON_SETTLED)]
                counts.append(sorted(seen, key=lambda r: (r["reported_on"], r["report_id"]))[-1]["count"]
                              if seen else "missing")
                seen = [r for r in db.secondary_of[d["delivery_id"]]
                        if r["metric"] == request["secondary_metric"] and r["reported_on"] <= as_of]
                checks.append(sorted(seen, key=lambda r: (r["reported_on"], r["report_id"]))[-1] if seen else None)
            outcomes = None if any(c is None or c == "missing" for c in counts) else sum(counts)
            if outcomes is not None:
                primary_status = "confirmed"
            else:
                primary_status = "pending" if None in counts else "unavailable"
            rate, secondary_status = None, "unavailable"
            if all(c is not None and c["numerator"] is not None for c in checks):
                den = sum(c["denominator"] for c in checks)
                if den:
                    rate, secondary_status = 100 * sum(c["numerator"] for c in checks) / den, "confirmed"
            elif any(c is not None and c["numerator"] is None for c in checks):
                secondary_status = "pending"
            notes = [n for n in db.notes_of[(ad, scope_id)]
                     if n["effective_on"] <= as_of and n["reported_on"] <= as_of
                     and not n["reason"].startswith(NOT_A_CEILING)
                     and "indivisible booking" not in n["reason"] and "booking quote" not in n["reason"]]
            note = max(notes, key=lambda n: (n["effective_on"], n["reason"].startswith(("Signed", "Current")),
                                             n["limit_id"]), default=None)
            ceiling = float("inf")
            if note:
                if note["max_spend_usd"] is not None:
                    ceiling = note["max_spend_usd"]
                if note["remaining_capacity"] is not None and outcomes:
                    ceiling = min(ceiling, note["remaining_capacity"] * spend / outcomes)
                if note["remaining_capacity"] == 0:
                    ceiling = 0
            out[(ad, scope_id)] = {"spend": spend, "outcomes": outcomes, "primary_status": primary_status,
                                   "rate": rate, "secondary_status": secondary_status, "ceiling": ceiling,
                                   "note_max": note and note["max_spend_usd"],
                                   "note_capacity": note and note["remaining_capacity"],
                                   "scope_cap": float("inf") if scope["max_spend_usd"] is None else scope["max_spend_usd"]}
    return out


def _passes(request, rate):
    limit = float(request["secondary_limit_pct"])
    return rate is not None and (rate <= limit + 1e-9 if request["secondary_operator"] == "<=" else rate >= limit - 1e-9)


def _dated(db: Records, source_id: str, case_id: str):
    """(exists, date the record became visible) for an evidence ID."""
    if source_id == case_id:
        return True, None
    for table, column in ((db.outcomes, "reported_on"), (db.secondary, "reported_on"), (db.limits, "reported_on"),
                          (db.segments, "reported_on"), (db.deliveries, "delivery_date")):
        if source_id in table:
            return True, table[source_id][column]
    if source_id in db.tests:
        return True, min(r["reported_on"] for r in db.tests[source_id])
    if source_id in db.scopes or source_id in db.ads:
        return True, None
    return False, None


def check(db: Records, request: dict, row: dict) -> list[str]:
    """Return every violated condition for one output row."""
    problems: list[str] = []
    try:
        cells = {k: json.loads(row[k]) for k in ("allocations_json", "decision_metrics_json",
                 "creative_recommendations_json", "comparisons_json", "evidence_refs_json")}
        left = float(row["unallocated_budget_usd"])
    except (ValueError, KeyError) as err:
        return [f"schema: unreadable cell ({type(err).__name__})"]
    if any(not isinstance(v, list) or not all(isinstance(x, dict) for x in v) for v in cells.values()):
        return ["schema: JSON cells must be arrays of objects"]
    if not row["rationale"].strip():
        problems.append("schema: empty rationale")

    question, as_of, budget = request["question"], request["as_of"], float(request["budget_usd"])
    known = facts(db, request)
    allocations = {}
    for a in cells["allocations_json"]:
        k = (a.get("ad_variant_id"), a.get("scope", {}).get("scope_id"))
        if k in allocations:
            problems.append(f"allocation: duplicate {k}")
        allocations[k] = float(a["allocation_usd"])
    if abs(sum(allocations.values()) + left - budget) > EPS or left < -EPS:
        problems.append(f"budget: allocations plus unallocated differ from ${budget:g}")

    block = "at most one complete block" in question
    full = "full-budget alternatives" in question
    bundle = "fixed booking options" in question
    minimum = re.search(r"Require at least (\d+) confirmed outcomes", question)
    minimum = int(minimum.group(1)) if minimum else 0
    worst = re.search(r"are unresolved", question) is not None
    scope_totals = defaultdict(float)
    for k, usd in allocations.items():
        scope_totals[k[1]] += usd
        fact = known.get(k)
        if fact is None:
            problems.append(f"eligibility: {k} has no eligible delivery history for this case")
            continue
        if usd <= 0:
            problems.append(f"allocation: non-positive amount for {k}")
        if fact["primary_status"] != "confirmed" or not fact["outcomes"]:
            problems.append(f"gate: {k} has no settled qualifying outcome")
        elif fact["outcomes"] < minimum:
            problems.append(f"gate: {k} is below the required {minimum} outcomes")
        if not _passes(request, fact["rate"]) and not (worst and fact["secondary_status"] == "pending"):
            problems.append(f"gate: {k} does not have a passing settled secondary result")
        if block or full:
            quotes = [n for n in db.notes_of[k] if n["reported_on"] <= as_of and n["effective_on"] <= as_of and (
                n["reason"].startswith("Signed account finance terms") if full else
                n["reason"].startswith("Signed") and "indivisible" in n["reason"] + " booking"
                and "booking" in n["reason"])]
            if not any(abs(n["max_spend_usd"] - usd) < EPS for n in quotes):
                problems.append(f"booking: ${usd:g} on {k} is not a signed quoted amount")
        elif usd > fact["ceiling"] + EPS:
            problems.append(f"cap: ${usd:g} on {k} exceeds the account ceiling ${fact['ceiling']:g}")
    for scope_id, total in scope_totals.items():
        cap = db.scopes.get(scope_id, {}).get("max_spend_usd")
        if cap is not None and total > cap + EPS:
            problems.append(f"cap: ${total:g} in {scope_id} exceeds scope cap ${cap:g}")
    if (block or full) and len(allocations) > 1:
        problems.append("booking: more than one exclusive booking")

    shared = re.search(r"shared cap covers (ad_\d+) and (ad_\d+)", question)
    if shared:
        live = sorted((d, float(v)) for d, v in re.findall(
            r"effective on (\d{4}-\d\d-\d\d) (?:was|is) \$([\d.]+)", question) if d <= as_of)
        total = sum(v for (ad, _), v in allocations.items() if ad in shared.groups())
        if live and total > live[-1][1] + EPS:
            problems.append(f"cap: shared total ${total:g} exceeds ${live[-1][1]:g}")

    # Optimality by exchange: no passing placement with room may beat a funded one or sit beside unspent money.
    special = block or full or bundle or worst or shared or "signed contribution terms" in question or re.search(
        r"zero live-mode|safety checks|shipped creative to use|rollout ad can use|image must run in full", question)
    gated = any(re.search(r"video|image|still|caption|copy|artwork|visual|visible|footage|show|cut|CTA|button|label|screen", n["reason"])
                for k in known for n in db.notes_of[k] if n["reported_on"] <= as_of and n["effective_on"] <= as_of)
    if not special and not gated:
        value = float(request["outcome_value_usd"] or 0) - float(request["incentive_cost_usd"] or 0)

        def score(fact):
            if request["objective"] == "cost_per_outcome":
                return -fact["spend"] / fact["outcomes"]
            if request["objective"] == "max_confirmed_outcomes":
                return fact["outcomes"]
            return (fact["outcomes"] * value - fact["spend"]) / fact["spend"]

        passing = {k: f for k, f in known.items() if f["outcomes"] and f["outcomes"] >= minimum
                   and _passes(request, f["rate"]) and f["scope_cap"] > 0 and f["ceiling"] > 0
                   and (request["objective"] != "net_value" or score(f) > 0)}
        for k, fact in passing.items():
            own_room = fact["ceiling"] - allocations.get(k, 0)
            scope_room = fact["scope_cap"] - scope_totals.get(k[1], 0)
            if own_room <= EPS:
                continue
            if left > EPS and scope_room > EPS:
                problems.append(f"optimality: ${left:g} unspent while {k} passes and has room")
            for other in allocations:
                if other in known and known[other]["outcomes"] and score(fact) > score(known[other]) + 1e-9 \
                        and (other[1] == k[1] or scope_room > EPS):
                    problems.append(f"optimality: {k} ranks above funded {other} and had room")

    reported = {(m.get("ad_variant_id"), m.get("scope", {}).get("scope_id")): m for m in cells["decision_metrics_json"]}
    if set(reported) != set(known):
        problems.append(f"metrics: covers {len(reported)} placements, expected {len(known)}")
    for k, m in reported.items():
        fact = known.get(k)
        if not fact:
            continue
        p, s = m["primary"], m["secondary"]
        if p["status"] not in STATUSES or s["status"] not in STATUSES:
            problems.append(f"metrics: invalid status for {k}")
        if request["objective"] == "cost_per_outcome":
            expected = round(fact["spend"] / fact["outcomes"], 2) if fact["outcomes"] else None
            if (expected is None) != (p["value"] is None) or (expected is not None and abs(expected - p["value"]) > EPS):
                problems.append(f"metrics: primary value wrong for {k}")
        elif request["objective"] == "max_confirmed_outcomes" and p["value"] != fact["outcomes"]:
            problems.append(f"metrics: outcome count wrong for {k}")
        unresolved = re.search(r"(\d+) have been adjudicated and (\w+) are unresolved", question)
        if unresolved and s["status"] == "projected" and fact["secondary_status"] == "pending":
            cohort = int(re.search(r"fixed (\d+)-checkout cohort", question).group(1))
            seen = int(re.search(r"records (\d+) misroutes among", question).group(1))
            count = {"one": 1, "two": 2, "three": 3}.get(unresolved.group(2)) or int(unresolved.group(2))
            worst_rate = 100 * (seen + count) / cohort
            if abs(s["value"] - worst_rate) > EPS or s["meets_limit"] != _passes(request, worst_rate):
                problems.append(f"metrics: worst-case projection wrong for {k}")
            continue
        if s["status"] != fact["secondary_status"]:
            problems.append(f"metrics: secondary status wrong for {k}")
        if fact["secondary_status"] == "confirmed":
            if s["value"] is None or abs(s["value"] - fact["rate"]) > EPS or s["meets_limit"] != _passes(request, fact["rate"]):
                problems.append(f"metrics: secondary value wrong for {k}")
        elif s["value"] is not None or s["meets_limit"] is not None:
            problems.append(f"metrics: unsettled secondary reported as a value for {k}")

    cited = set()
    for e in cells["evidence_refs_json"]:
        exists, visible = _dated(db, e.get("source_id", ""), request["case_id"])
        cited.add(e.get("source_id"))
        if not exists:
            problems.append(f"evidence: unknown source {e.get('source_id')}")
        elif visible and visible > as_of:
            problems.append(f"evidence: {e['source_id']} became visible {visible}, after the cutoff {as_of}")
    for k in allocations:
        delivered = {d["delivery_id"] for d in db.pair_deliveries.get(k, [])}
        reports = {r["report_id"] for d in delivered for r in db.outcomes_of[d]}
        if k in known and not cited & (delivered | reports):
            problems.append(f"evidence: no delivery or outcome record cited for funded {k}")

    for c in cells["comparisons_json"]:
        if c.get("status") not in ("analyzed", "proposed"):
            problems.append("comparison: bad status")
        if not all(isinstance(c.get(f), list) and all(isinstance(x, str) for x in c[f])
                   for f in ("arms", "varied", "held_fixed")):
            problems.append("comparison: arms, varied and held_fixed must be string lists")
        if c.get("status") == "analyzed":
            rows = db.tests.get(c.get("comparison_id"))
            if not rows or any(r["reported_on"] > as_of for r in rows) or not c.get("finding"):
                problems.append(f"comparison: {c.get('comparison_id')} is missing, late or has no finding")
        else:
            if c.get("comparison_id") is not None or not c.get("decision_rule"):
                problems.append("comparison: proposed test needs a null id and a decision rule")
            if "estimated_cost_usd" in c:
                if abs(c["available_for_test_usd"] - left) > EPS:
                    problems.append("comparison: test budget does not equal the unallocated amount")
                if c["fits_budget"] != (c["estimated_cost_usd"] <= c["available_for_test_usd"]):
                    problems.append("comparison: fits_budget contradicts the figures")
    for rec in cells["creative_recommendations_json"]:
        if not all(rec.get(f) for f in ("element", "proposed_change")):
            problems.append("creative: element and proposed_change are required")
        if rec.get("ad_variant_id") and rec["ad_variant_id"] not in db.ads:
            problems.append("creative: unknown ad")
        if rec.get("source_id") and rec["source_id"] not in cited:
            problems.append(f"creative: {rec['source_id']} is not cited in evidence")
    problems += claims(db, request, row, cells, known, cited)
    problems += requirements_check.check(db, request, row, cells, _brief(request["campaign_id"]))
    return problems


def _figures(text: str) -> set[str]:
    """Numbers stated in prose; record IDs such as ad_95 are not figures."""
    return set(re.findall(r"\d+", re.sub(r"[a-z-]+_\d+", " ", text)))


def _brief(campaign_id: str) -> str:
    for path in (DATA / "campaign_briefs").glob("*.md"):
        text = path.read_text(encoding="utf-8")
        if f"`{campaign_id}`" in text:
            return text
    return ""


def claims(db: Records, request: dict, row: dict, cells: dict, known: dict, cited: set) -> list[str]:
    """Statements in the answer that the records do not support."""
    problems: list[str] = []
    as_of = request["as_of"]
    mine = {d["delivery_id"] for scope in db.by_case[request["case_id"]] for d in db.deliveries.values()
            if d["scope_id"] == scope["scope_id"] and d["delivery_date"] <= as_of}
    notes = " ".join(n["reason"] for (_, scope_id), rows in db.notes_of.items()
                     if db.scopes[scope_id]["case_id"] == request["case_id"]
                     for n in rows if n["reported_on"] <= as_of)
    segments = [s for s in db.segments.values() if s["delivery_id"] in mine and s["reported_on"] <= as_of]
    segment_text = " ".join(str(v) for s in segments for v in s.values())
    segment_text += " " + " ".join(f"{s[k] / 1000:g}" for s in segments  # the same times written in seconds
                                   for k in ("segment_start_ms", "segment_end_ms"))
    findings = " ".join(c.get("finding", "") for c in cells["comparisons_json"])
    # Figures the records support once computed: each eligible pair's cost per outcome and secondary rate.
    computed = " ".join(f"{v:.2f} {v:.10g} {round(v, 2):g}" for f in known.values()
                        for v in [(f["spend"] / f["outcomes"]) if f["outcomes"] else None, f["rate"]] if v is not None)
    sources = " ".join([request["question"], _brief(request["campaign_id"]), notes, segment_text, findings, computed])

    # 1. Figures and timestamps in creative advice must come from the sources.
    for rec in cells["creative_recommendations_json"]:
        ad = db.ads.get(rec.get("ad_variant_id") or "", {})
        cited_ad = db.ads.get(rec.get("source_id") or "", {})
        text = sources + " " + " ".join(f"{a.get('ad_copy') or ''} {a.get('cta') or ''}" for a in (ad, cited_ad))
        written = f"{rec.get('proposed_change', '')} {rec.get('reason', '')}"
        stamps = re.findall(r"\d\d:\d\d(?:\.\d)?", f"{written} {rec.get('reference', '')}")
        # An address printed on the image, reported in the rationale by a separate read of the media.
        text += " " + " ".join(re.findall(r"its image prints the address (.+?), which does not name", row["rationale"]))
        extra = _figures(re.sub(r"\d\d:\d\d(?:\.\d)?", " ", written)) - _figures(text)
        if extra and rec.get("element") != "signed placement cue":
            problems.append(f"unsupported: figures {', '.join(sorted(extra))} in creative advice")
        if ad and stamps:
            if ".mp4" not in (ad.get("media_path") or ""):
                problems.append(f"unsupported: timestamp given for {rec['ad_variant_id']}, which has no video")
            else:
                played = [s for s in segments if db.deliveries[s["delivery_id"]]["ad_id"] == rec["ad_variant_id"]]
                if played:
                    low = min(s["segment_start_ms"] for s in played) / 1000 - 0.2
                    high = max(s["segment_end_ms"] for s in played) / 1000 + 0.2
                    for stamp in stamps:
                        minutes, seconds = stamp.split(":")
                        if not low <= int(minutes) * 60 + float(seconds) <= high:
                            problems.append(f"unsupported: {stamp} is outside what {rec['ad_variant_id']} served")

    # 2. A completed readout must quote each arm's own counts.
    for c in cells["comparisons_json"]:
        if c.get("status") != "analyzed":
            continue
        arms = defaultdict(list)
        for r in db.tests.get(c.get("comparison_id"), []):
            arms[r["arm_id"]].append(r["delivery_id"])
        for arm, deliveries in arms.items():
            counts = []
            for delivery_id in deliveries:
                seen = [o for o in db.outcomes_of[delivery_id]
                        if o["event"] == request["success_event"] and o["reported_on"] <= as_of
                        and not (o["measurement_definition"] or "").startswith(NON_SETTLED)]
                counts.append(sorted(seen, key=lambda o: (o["reported_on"], o["report_id"]))[-1]["count"]
                              if seen else None)
            if not (all(x is not None for x in counts) and sum(counts)):
                continue
            unit = sum(db.deliveries[d]["spend_usd"] for d in deliveries) / sum(counts)
            stated = [str(sum(counts)), f"${unit:.2f}", f"${unit:g}"]
            if not any(re.search(rf"(?<![\d.]){re.escape(x)}(?!\d|\.\d)", c.get("finding", "")) for x in stated):
                problems.append(f"unsupported: {c['comparison_id']} finding does not match the records for {arm}")

    # 3. "Put/Book $X on ad" sentences must agree with the allocation records.
    funded = defaultdict(set)
    for a in cells["allocations_json"]:
        funded[a["ad_variant_id"]].add(round(float(a["allocation_usd"]), 2))
    for amount, ad in re.findall(r"(?:Put|Book) \$([\d.]+) on (ad_\d+)", row["rationale"]):
        if round(float(amount), 2) not in funded.get(ad, set()):
            problems.append(f"unsupported: rationale says ${amount} on {ad}, the allocation does not")

    # 4. Requested creative direction must be answered or explicitly ruled out.
    if re.search(r"what .{0,40}keep visible|visual cue must|brief for one new", request["question"]):
        if not cells["creative_recommendations_json"] and cells["allocations_json"]:
            problems.append("coverage: the request asks for creative direction and none is given")
    return problems
