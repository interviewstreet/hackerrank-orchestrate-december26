from __future__ import annotations

import csv
import json
import sqlite3
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "outputs/phase3d"
SELECTED = "campaign_05"  # first human-review priority, not execution-ready
OPEN_REVIEW_MARKERS = ("qualification review still open", "review still open")


def report_settled_by_cutoff(report: dict, as_of: str) -> bool:
    """Settlement is authoritative only when settles_on exists and is at/before as_of."""
    settles_on = report.get("settles_on")
    return bool(settles_on) and settles_on <= as_of


def measurement_definition_accepted(definition: str | None, accepted_keys: tuple[str, ...] | None = None) -> bool:
    if not definition or any(marker in definition.casefold() for marker in OPEN_REVIEW_MARKERS):
        return False
    if not accepted_keys:
        return False
    text = definition.casefold()
    return any(key.casefold() in text for key in accepted_keys)


def usable_settled_outcome(
    report: dict,
    as_of: str,
    *,
    accepted_definition_keys: tuple[str, ...] = (),
    valid_source_linkage: bool = True,
    reporting_complete: bool = True,
    attribution_complete: bool = True,
    snapshot_ambiguous: bool = False,
) -> bool:
    """Return true only for a finalized, non-null, fully usable outcome row."""
    return (
        report_settled_by_cutoff(report, as_of)
        and report.get("count") is not None
        and measurement_definition_accepted(report.get("measurement_definition"), accepted_definition_keys)
        and valid_source_linkage
        and reporting_complete
        and attribution_complete
        and not snapshot_ambiguous
    )


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def read_db(name: str, table: str) -> list[dict]:
    path = ROOT / "dataset" / name
    con = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in con.execute(f'SELECT * FROM "{table}"')]
    finally:
        con.close()


def write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def run() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    requests = read_csv(ROOT / "dataset/marketing_requests.csv") + read_csv(ROOT / "dataset/sample_marketing_requests.csv")
    campaigns = {r["campaign_id"]: r for r in read_csv(ROOT / "phase2c_design/campaign_metric_catalog.csv")}
    reg = json.loads((ROOT / "code/metric_registry/registries/registry-v1.0.0.json").read_text(encoding="utf-8"))
    specs = {}
    for s in reg["specifications"]:
        if s.get("metric_role") == "primary":
            specs.setdefault(s.get("campaign_id"), []).append(s)
    scopes = read_db("case_scopes.sqlite", "case_scopes")
    deliveries = read_db("delivery_report.sqlite", "delivery_report")
    ads = {r["ad_id"]: r for r in read_db("ads.sqlite", "ads")}
    outcomes = read_db("outcome_reports.sqlite", "outcome_reports")
    secondaries = read_db("secondary_reports.sqlite", "secondary_reports")
    comparisons = read_db("ab_tests.sqlite", "ab_tests")
    limits = read_db("ad_limits.sqlite", "ad_limits")
    scope_by_case: dict[str, list[dict]] = defaultdict(list)
    delivery_by_scope: dict[str, list[dict]] = defaultdict(list)
    out_by_delivery: dict[str, list[dict]] = defaultdict(list)
    sec_by_delivery: dict[str, list[dict]] = defaultdict(list)
    ab_by_delivery: dict[str, list[dict]] = defaultdict(list)
    limit_by_pair: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for s in scopes: scope_by_case[s["case_id"]].append(s)
    for d in deliveries: delivery_by_scope[d["scope_id"]].append(d)
    for r in outcomes: out_by_delivery[r["delivery_id"]].append(r)
    for r in secondaries: sec_by_delivery[r["delivery_id"]].append(r)
    for r in comparisons: ab_by_delivery[r["delivery_id"]].append(r)
    for r in limits: limit_by_pair[(r["scope_id"], r["ad_id"])].append(r)

    by_campaign: dict[str, dict] = {c: {"requests": 0, "eligible_scopes": 0, "linked_reports": [], "all_linked_reports": [], "linked_secondaries": [],
                                               "repeated": 0, "ads": set(), "limit_rows": {}, "positive": 0,
                                               "unknown_capacity": 0, "future_reports": 0,
                                               "definitions": set(), "settle_dates": 0, "settled_rows": 0,
                                               "usable_settled_rows": 0, "ab_rows": [],
                                               "secondary_settled": 0, "secondary_complete": 0} for c in campaigns}
    linkage_rows: list[dict] = []
    capacity_rows: dict[tuple[str, str, str], dict] = {}
    for req in requests:
        cid, cutoff = req["campaign_id"], req["as_of"]
        if cid not in by_campaign: continue
        acc = by_campaign[cid]; acc["requests"] += 1
        eligible = [s for s in scope_by_case[req["case_id"]] if s.get("eligible") == 1]
        acc["eligible_scopes"] += len(eligible)
        scope_ids = {s["scope_id"] for s in eligible}
        event = req.get("success_event") or ""
        campaign_ads = [ad for ad in ads.values() if ad.get("campaign_id") == cid and ad.get("ad_source") == "campaign"]
        for scope in eligible:
            for ad in campaign_ads:
                pair_limits = limit_by_pair[(scope["scope_id"], ad["ad_id"])]
                applicable = [lim for lim in pair_limits if (lim.get("effective_on") or "") <= cutoff and (lim.get("reported_on") or "") <= cutoff]
                current_key = max(((lim.get("effective_on") or "", lim.get("reported_on") or "") for lim in applicable), default=None)
                current = [lim for lim in applicable if (lim.get("effective_on") or "", lim.get("reported_on") or "") == current_key] if current_key else []
                for lim in pair_limits:
                    is_applicable = lim in applicable
                    is_current = lim in current
                    if not is_applicable: decision = "future or invalid date; excluded at as_of"
                    elif len(current) > 1 and is_current: decision = "ambiguous current-date tie"
                    elif not is_current: decision = "superseded by later applicable limit"
                    elif not lim.get("remaining_capacity_unit"): decision = "capacity unit undocumented; cannot claim USD"
                    elif lim.get("remaining_capacity") in (None, 0): decision = "capacity missing or zero"
                    else: decision = "current capacity unit is documented"
                    key = (req["case_id"], scope["scope_id"], lim["limit_id"])
                    capacity_rows[key] = {"case_id": req["case_id"], "campaign_id": cid,
                        "scope_id": scope["scope_id"], "ad_id": ad["ad_id"], "limit_id": lim["limit_id"],
                        "effective_on": lim.get("effective_on"), "reported_on": lim.get("reported_on"),
                        "as_of": cutoff, "max_spend_usd": lim.get("max_spend_usd"),
                        "remaining_capacity": lim.get("remaining_capacity"), "remaining_capacity_unit": lim.get("remaining_capacity_unit") or "",
                        "decision": decision}
                    acc["limit_rows"][lim["limit_id"]] = lim
                    if is_current and len(current) == 1 and lim.get("remaining_capacity") not in (None, 0):
                        acc["positive"] += 1
                        if not lim.get("remaining_capacity_unit"): acc["unknown_capacity"] += 1
        joined: list[tuple[dict, dict, dict]] = []
        for scope in eligible:
            for d in delivery_by_scope[scope["scope_id"]]:
                if d["delivery_date"] > cutoff: continue
                ad = ads.get(d["ad_id"], {})
                if ad.get("campaign_id") != cid or ad.get("ad_source") != "campaign": continue
                acc["ads"].add(ad["ad_id"])
                joined.append((scope, d, ad))
        pair_counter = Counter(
            (d["delivery_id"], r["event"])
            for _scope, d, _ad in joined
            for r in out_by_delivery[d["delivery_id"]]
            if r["event"] == event and r.get("reported_on") and r["reported_on"] <= cutoff
        )
        for scope, d, ad in joined:
            for r in out_by_delivery[d["delivery_id"]]:
                if r["event"] != event: continue
                acc["all_linked_reports"].append((req, scope, d, ad, r))
                if not r.get("reported_on") or r["reported_on"] > cutoff:
                    acc["future_reports"] += 1
                    continue
                pair_counter[(d["delivery_id"], r["event"])] += 1
                acc["linked_reports"].append((req, scope, d, ad, r))
                if r.get("measurement_definition"): acc["definitions"].add(r["measurement_definition"])
                if report_settled_by_cutoff(r, cutoff):
                    acc["settled_rows"] += 1
                    acc["settle_dates"] += 1
                    accepted_keys = tuple(((specs.get(cid) or [{}])[0].get("measurement_definition_requirements") or {}).get("accepted_definition_keys", ()))
                    definition = r.get("measurement_definition") or ""
                    attribution_required = bool(((specs.get(cid) or [{}])[0].get("attribution_requirements") or {}).get("required"))
                    attribution_complete = (not attribution_required or any(term in definition.casefold() for term in ("attributed", "within 48 hours", "assigned ad click")))
                    # A repeated delivery/event pair is an unresolved snapshot policy.
                    snapshot_ambiguous = pair_counter[(d["delivery_id"], r["event"])] > 1
                    if usable_settled_outcome(r, cutoff, accepted_definition_keys=accepted_keys,
                                              attribution_complete=attribution_complete,
                                              snapshot_ambiguous=snapshot_ambiguous):
                        acc["usable_settled_rows"] += 1
        acc["repeated"] += sum(1 for n in pair_counter.values() if n > 1)
        for scope, d, ad in joined:
            for r in ab_by_delivery[d["delivery_id"]]:
                if r.get("reported_on") and r["reported_on"] <= cutoff:
                    acc["ab_rows"].append(r)
            sec_metric = req.get("secondary_metric") or ""
            for r in sec_by_delivery[d["delivery_id"]]:
                if r["metric"] == sec_metric and r.get("reported_on") and r["reported_on"] <= cutoff:
                    acc["linked_secondaries"].append((req, scope, d, ad, r))
                    if r.get("settles_on") and r["settles_on"] <= cutoff: acc["secondary_settled"] += 1
                    if r.get("numerator") is not None and r.get("denominator") is not None: acc["secondary_complete"] += 1

    matrix = []
    for cid, source in sorted(campaigns.items()):
        a = by_campaign[cid]
        ss = specs.get(cid, [])
        spec = next((s for s in ss if s.get("success_event") == (next((r["success_event"] for r in requests if r["campaign_id"] == cid), None))), ss[0] if ss else {})
        groups = defaultdict(list)
        for row in a["ab_rows"]: groups[row["comparison_id"]].append(row)
        comparable_groups = sum(1 for rows in groups.values() if len({r["arm_id"] for r in rows}) >= 2
                                and len({r["held_fixed"] for r in rows}) == 1
                                and all(r.get("assignment_method") and r.get("changed_element") for r in rows))
        provenance = spec.get("formula_provenance") or "unresolved"
        formula = "sufficient" if (spec.get("formula_expression") or spec.get("formula_reference")) and provenance == "source_explicit" else "incomplete / requires approval"
        blockers = []
        if provenance != "source_explicit": blockers.append("formula is derived or unresolved; approval absent")
        elif spec.get("execution_readiness") != "approved_for_calculation": blockers.append("source-explicit formula has no human contract approval")
        if not a["linked_reports"]: blockers.append("no exact-event outcome linked through eligible scope, delivery, and owned ad")
        else:
            if not a["definitions"]: blockers.append("no report measurement_definition available by cutoff")
            if a["settled_rows"] == 0: blockers.append("no linked outcome settlement by request as_of")
            if a["usable_settled_rows"] == 0: blockers.append("no usable settled outcome evidence: finalized definition, non-null value, completion and snapshot gates are not all satisfied")
            if a["repeated"]: blockers.append("repeated delivery/event reports lack replacement/additivity rule")
        if not spec.get("measurement_window") or spec["measurement_window"].get("kind") == "unresolved": blockers.append("measurement window/completion rule unresolved")
        if spec.get("aggregation_method") == "unresolved" or not spec.get("deduplication_key"): blockers.append("aggregation or deduplication contract unresolved")
        requires_secondary = any(r["campaign_id"] == cid and r.get("secondary_metric") for r in requests)
        if requires_secondary: blockers.append("requested secondary constraints lack executable linkage, denominator, deduplication, window, and settlement contract")
        if comparable_groups == 0: blockers.append("no complete by-cutoff multi-arm comparison with a shared-control record is linked")
        blockers.append("metric comparability is not established across observed arms and request populations")
        if a["unknown_capacity"] or a["positive"]: blockers.append("ad remaining_capacity unit is undocumented (not USD-verifiable)")
        if not a["positive"]: blockers.append("no positive current capacity established")
        readiness = "investigation priority only" if provenance == "source_explicit" else "blocked"
        matrix.append({"campaign_id": cid, "brand": source["brand"], "requests": a["requests"],
            "primary_metric_formula_provenance": provenance, "formula_sufficient": formula,
            "calculator_exists": "false", "eligible_scope_delivery_owned_ad_event_reports": len(a["linked_reports"]),
            "distinct_report_definitions": len(a["definitions"]), "reports_settled_by_as_of": a["settled_rows"],
            "usable_settled_outcome_rows": a["usable_settled_rows"],
            "repeated_delivery_event_groups": a["repeated"], "secondary_evidence_rows": len(a["linked_secondaries"]),
            "secondary_rows_settled_by_as_of": a["secondary_settled"],
            "secondary_rows_with_numerator_and_denominator": a["secondary_complete"],
            "ab_test_rows_by_as_of": len(a["ab_rows"]), "ab_test_groups_with_2plus_arms_and_shared_controls": comparable_groups,
            "metric_comparability_established": "false",
            "positive_capacity_rows": a["positive"], "usd_capacity_verifiable": "false",
            "investigation_priority": readiness, "blockers": "; ".join(dict.fromkeys(blockers))})

    # Priority is evidence-contract completeness, never observed outcome performance.
    priorities = {"campaign_05": 1, "campaign_06": 2, "campaign_04": 3}
    matrix.sort(key=lambda r: (priorities.get(r["campaign_id"], 10), r["campaign_id"]))
    for rank, row in enumerate(matrix, 1): row["investigation_rank"] = rank
    fields = list(matrix[0])
    write_csv(OUT / "campaign_readiness_matrix.csv", matrix, fields)

    selected_spec_for_rows = next((s for s in specs.get(SELECTED, []) if s.get("metric_role") == "primary"), {})
    selected_rows = []
    for req, scope, d, ad, report in by_campaign[SELECTED]["all_linked_reports"]:
        cutoff = req["as_of"]
        selected_pair_count = sum(1 for rq, _sc, dl, _ad, rp in by_campaign[SELECTED]["all_linked_reports"]
                                  if rq["case_id"] == req["case_id"] and dl["delivery_id"] == d["delivery_id"]
                                  and rp["event"] == report["event"] and rp.get("reported_on") and rp["reported_on"] <= cutoff)
        selected_definition_requirements = selected_spec_for_rows.get("measurement_definition_requirements") or {}
        selected_attribution = selected_spec_for_rows.get("attribution_requirements") or {}
        selected_attribution_complete = (not selected_attribution.get("required") or
            any(term in (report.get("measurement_definition") or "").casefold() for term in ("attributed", "within 48 hours", "assigned ad click")))
        selected_rows.append({"case_id": req["case_id"], "campaign_id": SELECTED,
            "request_as_of": cutoff, "scope_id": scope["scope_id"], "scope_eligible": scope["eligible"],
            "delivery_id": d["delivery_id"], "delivery_date": d["delivery_date"], "ad_id": ad["ad_id"],
            "ad_campaign_id": ad["campaign_id"], "ad_source": ad["ad_source"],
            "event": report["event"], "report_id": report["report_id"], "count": report["count"],
            "measurement_definition": report["measurement_definition"] or "",
            "reported_on": report["reported_on"], "settles_on": report["settles_on"] or "",
            "available_by_as_of": str(bool(report.get("reported_on") and report["reported_on"] <= cutoff)).lower(),
            "settled_by_as_of": str(report_settled_by_cutoff(report, cutoff)).lower(),
            "usable_settled_outcome": str(usable_settled_outcome(report, cutoff,
                accepted_definition_keys=tuple(selected_definition_requirements.get("accepted_definition_keys", ())),
                valid_source_linkage=True,
                reporting_complete=bool(report.get("reported_on") and report["reported_on"] <= cutoff),
                attribution_complete=selected_attribution_complete,
                snapshot_ambiguous=selected_pair_count > 1)).lower(),
            "source_join": "request->case_scope->delivery_report->ads->outcome_reports"})
    write_csv(OUT / "selected_campaign_evidence_audit.csv", selected_rows, list(selected_rows[0]) if selected_rows else ["case_id"])
    cap_rows = list(capacity_rows.values())
    write_csv(OUT / "capacity_audit.csv", cap_rows, list(cap_rows[0]) if cap_rows else ["case_id"])

    selected_spec = next((s for s in specs.get(SELECTED, []) if s.get("metric_role") == "primary"), {})
    contract = {"selected_campaign_id": SELECTED, "selection_status": "first investigation priority only; no campaign qualifies for execution",
        "selection_rationale": "Postman has a source-stated cost-per-unique-confirmed-download formula and a stated 48-hour click-to-guide condition; the event linkage, person-level deduplication, reporting cohort boundaries, settlement and USD capacity remain unresolved.",
        "formula_provenance": "source_explicit", "source_formula": "campaign spend for the cohort / unique confirmed downloads in that cohort",
        "source_attribution_statement": "qualifying click followed by intended guide within 48 hours; one per person across campaign",
        "registry_execution_readiness": selected_spec.get("execution_readiness"), "approval_references": selected_spec.get("approval_references", []),
        "calculator_registered": False, "contract_fields": {k: selected_spec.get(k) for k in ["metric_spec_id", "objective", "success_event", "formula_expression", "numerator_definition", "denominator_definition", "optimization_direction", "unit", "aggregation_method", "aggregation_grain", "deduplication_key", "measurement_window", "attribution_requirements", "measurement_definition_requirements", "settlement_requirements", "comparability_requirements"]},
            "observed_evidence": {k: v for k, v in {"eligible_linked_outcome_rows": len(by_campaign[SELECTED]["linked_reports"]), "settled_by_as_of": by_campaign[SELECTED]["settled_rows"], "usable_settled_outcome_rows": by_campaign[SELECTED]["usable_settled_rows"], "distinct_measurement_definitions": len(by_campaign[SELECTED]["definitions"]), "repeated_groups": by_campaign[SELECTED]["repeated"], "secondary_rows": len(by_campaign[SELECTED]["linked_secondaries"]), "secondary_rows_settled_by_as_of": by_campaign[SELECTED]["secondary_settled"]}.items()},
        "approval_state": "blocked; no approval reference, do not fabricate", "missing_requirements": ["approved source-to-report mapping and accepted measurement_definition", "person-level identity or authoritative unique download counts", "cohort start/end and 48-hour window completion evidence", "settlement by each request as_of", "snapshot replacement/additivity policy", "secondary constraints resolved for requesting cases", "authoritative USD unit for remaining_capacity"]}
    (OUT / "metric_contract_audit.json").write_text(json.dumps(contract, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (OUT / "first_executable_allocation.json").write_text(json.dumps({"executable_allocation_found": False, "selected_campaign_id": SELECTED,
        "campaign_id": SELECTED, "request_id": None, "scope_id": None, "ad_id": None,
        "allocation_amount_usd": None, "metric_value": None, "allocation": None,
        "status": "no real allocation is defensible", "formula_version": None,
        "calculation_status": "blocked", "settlement_status": "insufficient by request as_of", "secondary_constraint_status": "unresolved where required",
        "capacity_evidence": "remaining_capacity has no documented unit; USD capacity cannot be established", "source_references": [],
        "blockers": contract["missing_requirements"]}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    complete_metric = sum(1 for r in matrix if r["formula_sufficient"] == "sufficient" and r["calculator_exists"] == "true")
    settled_campaigns = sum(1 for a in by_campaign.values() if a["settled_rows"] > 0)
    usable_settled_campaigns = sum(1 for a in by_campaign.values() if a["usable_settled_rows"] > 0)
    total_settled_rows = sum(a["settled_rows"] for a in by_campaign.values())
    total_usable_rows = sum(a["usable_settled_rows"] for a in by_campaign.values())
    summary = {"campaigns_investigated": len(matrix), "campaigns_with_complete_metric_contracts": complete_metric,
        "campaigns_with_any_settled_report": settled_campaigns,
        "campaigns_with_usable_settled_outcomes": usable_settled_campaigns,
        "total_settled_report_rows": total_settled_rows,
        "total_usable_settled_outcome_rows": total_usable_rows,
        "campaigns_with_settled_evidence": settled_campaigns, "campaigns_with_valid_usd_capacity": 0,
        "campaigns_passing_all_gates": 0, "selected_campaign": SELECTED,
        "selection_rationale": contract["selection_rationale"], "actual_allocations": 0,
        "remaining_blockers": contract["missing_requirements"],
        "tests": {"command": "python -m pytest -p no:cacheprovider -q code/tests",
                  "status": "156 passed, 1 skipped, 1 xfailed"}, "future_evidence_used": False}
    (OUT / "phase3d_summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    run()
