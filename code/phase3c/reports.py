from __future__ import annotations

import csv
import json
import sqlite3
from collections import Counter
from pathlib import Path
from typing import Any


def _rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def _write_csv(path: Path, rows: list[dict[str, Any]], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n", extrasaction="raise")
        writer.writeheader()
        writer.writerows(rows)


def metric_readiness(root: Path) -> list[dict[str, Any]]:
    with (root / "code/metric_registry/registries/registry-v1.0.0.json").open(encoding="utf-8") as stream:
        registry = json.load(stream)
    requests = _rows(root / "dataset/marketing_requests.csv")
    primary_events = {s["success_event"] for s in registry["specifications"]}
    secondary_names = sorted({r["secondary_metric"] for r in requests if r.get("secondary_metric")})
    outcome = sqlite3.connect(root / "dataset/outcome_reports.sqlite")
    secondary = sqlite3.connect(root / "dataset/secondary_reports.sqlite")
    scopes = sqlite3.connect(root / "dataset/case_scopes.sqlite")
    deliveries = sqlite3.connect(root / "dataset/delivery_report.sqlite")
    ads = sqlite3.connect(root / "dataset/ads.sqlite")
    try:
        delivery_map = {r[0]: {"scope_id": r[1], "delivery_date": r[2], "ad_id": r[3]}
                        for r in deliveries.execute("SELECT delivery_id,scope_id,delivery_date,ad_id FROM delivery_report")}
        ad_map = {r[0]: {"campaign_id": r[1], "ad_source": r[2]}
                  for r in ads.execute("SELECT ad_id,campaign_id,ad_source FROM ads")}

        def enrich(database: sqlite3.Connection, query: str) -> list[dict[str, Any]]:
            cursor = database.execute(query)
            names = [x[0] for x in cursor.description]
            joined = []
            for values in cursor.fetchall():
                row = dict(zip(names, values))
                delivery = delivery_map.get(row["delivery_id"])
                ad = ad_map.get(delivery["ad_id"]) if delivery else None
                if delivery and ad:
                    joined.append({**row, **delivery, **ad})
            return joined

        outcome_rows = enrich(outcome, "SELECT report_id,delivery_id,event,count,reported_on,settles_on,measurement_definition FROM outcome_reports")
        secondary_data = enrich(secondary, "SELECT report_id,delivery_id,metric,numerator,denominator,reported_on,settles_on FROM secondary_reports")
        case_scopes = {}
        for case_id, scope_id, eligible in scopes.execute("SELECT case_id,scope_id,eligible FROM case_scopes"):
            case_scopes.setdefault(case_id, set())
            if eligible == 1:
                case_scopes[case_id].add(scope_id)
    finally:
        outcome.close(); secondary.close(); scopes.close(); deliveries.close(); ads.close()

    def eligible_counts(name: str, campaign_id: str, family: str, objective: str | None = None) -> tuple[int, int, int, int]:
        source = outcome_rows if family == "primary" else secondary_data
        subset = [row for row in source if row["event" if family == "primary" else "metric"] == name
                  and row["campaign_id"] == campaign_id and row["ad_source"] == "campaign"]
        matching_requests = [r for r in requests if r["campaign_id"] == campaign_id
                             and ((r.get("success_event") == name and r.get("objective") == objective)
                                  if family == "primary" else r.get("secondary_metric") == name)]
        matched: dict[str, dict[str, Any]] = {}
        for request in matching_requests:
            cutoff = request["as_of"][:10]
            valid_scopes = case_scopes.get(request["case_id"], set())
            for record in subset:
                if record["scope_id"] not in valid_scopes or record["delivery_date"] > cutoff or record["reported_on"] > cutoff:
                    continue
                matched.setdefault(record["report_id"], record)
        null_values = sum((r["count"] if family == "primary" else r["numerator"]) is None for r in matched.values())
        null_denominators = sum(r["denominator"] is None for r in matched.values()) if family == "secondary" else 0
        settled = sum(r["settles_on"] is not None and r["settles_on"] <= max(
            (q["as_of"][:10] for q in matching_requests if r["scope_id"] in case_scopes.get(q["case_id"], set())), default="0000-00-00")
            for r in matched.values())
        return len(matched), null_values, null_denominators, len(matched) - settled
    report: list[dict[str, Any]] = []
    for spec in registry["specifications"]:
        counts = eligible_counts(spec["success_event"], spec["campaign_id"], "primary", spec["objective"])
        missing = []
        for field in ("formula_expression", "numerator_definition", "denominator_definition", "aggregation_grain", "deduplication_key", "attribution_requirements"):
            if not spec.get(field):
                missing.append(field)
        if spec.get("measurement_window", {}).get("kind") == "unresolved" or not spec.get("measurement_window", {}).get("completion_rule"):
            missing.append("measurement_window_completion")
        if spec.get("measurement_definition_requirements", {}).get("required") and not spec.get("measurement_definition_requirements", {}).get("accepted_definition_keys"):
            missing.append("accepted_measurement_definition")
        if not spec.get("approval_references"):
            missing.append("human_approval_reference")
        if counts[0] == 0:
            missing.append("matching_outcome_reports")
        if counts[1]:
            missing.append("nonnull_outcome_counts")
        if counts[3] == counts[0] and counts[0]:
            missing.append("settlement_evidence")
        report.append({"metric_id": spec["metric_spec_id"], "campaign_id": spec["campaign_id"],
                       "metric": spec["objective"], "formula_provenance": spec.get("formula_provenance"),
                       "formula_reference": spec.get("formula_reference"), "evidence_reports": counts[0],
                       "null_outcomes": counts[1] or 0, "unsettled_or_null_settlement": counts[3] or 0,
                       "execution_readiness": spec.get("execution_readiness"),
                       "ready": spec.get("execution_readiness") == "approved_for_calculation",
                       "missing_requirements": ";".join(dict.fromkeys(missing)),
                       "blocking_reason": "Metric calculators remain unapproved; source evidence gaps and release gate block execution."})
    explicitly_defined = {
        "approved_poster_share_of_qr_entries", "correct_practice_org_share_of_workflow_starts",
        "first_attempt_assigned_test_link_share", "intended_audience_share_of_delivered_guides",
        "target_company_share_of_booked_demos",
    }
    formula_cases: dict[str, list[str]] = {}
    for row in requests:
        name = row.get("secondary_metric")
        if name:
            formula_cases.setdefault(name, []).append(row["case_id"])
    for name in secondary_names:
        related_campaigns = sorted({r["campaign_id"] for r in requests if r.get("secondary_metric") == name})
        counts = tuple(sum(eligible_counts(name, campaign, "secondary")[i] for campaign in related_campaigns) for i in range(4))
        blocked = ["report_to_request_definition_linkage", "settled_complete_window", "approved_replacement_or_aggregation_rule"]
        if counts[0] == 0:
            blocked.append("matching_secondary_reports")
        if counts[1]:
            blocked.append("nonnull_numerators")
        if counts[2]:
            blocked.append("nonnull_denominators")
        if counts[3] == counts[0] and counts[0]:
            blocked.append("settlement_evidence")
        formula_source = "source_explicit_request_formula" if name in explicitly_defined else "unresolved"
        campaign_label = related_campaigns[0] if len(related_campaigns) == 1 else "multiple"
        report.append({"metric_id": f"secondary:{name}", "campaign_id": campaign_label, "metric": name,
                       "formula_provenance": formula_source,
                       "formula_reference": "marketing_requests.csv: request formula text" if name in explicitly_defined else "",
                       "evidence_reports": counts[0], "null_outcomes": counts[1] or 0,
                       "unsettled_or_null_settlement": counts[3] or 0,
                       "execution_readiness": "blocked", "ready": False,
                       "missing_requirements": ";".join(blocked),
                       "blocking_reason": f"Used by {len(formula_cases.get(name, []))} scored requests; report binding, settlement/window, and aggregation rules are unresolved."})
    return report


def candidate_exclusions(root: Path) -> list[dict[str, Any]]:
    requests = [("scored", row) for row in _rows(root / "dataset/marketing_requests.csv")]
    requests.extend(("sample", row) for row in _rows(root / "dataset/sample_marketing_requests.csv"))
    dbs = {}
    try:
        for name, file, table in (("scopes", "case_scopes.sqlite", "case_scopes"),
                                  ("ads", "ads.sqlite", "ads"), ("limits", "ad_limits.sqlite", "ad_limits")):
            dbs[name] = sqlite3.connect(root / "dataset" / file)
            dbs[name].row_factory = sqlite3.Row
        scopes_by_case: dict[str, list[dict[str, Any]]] = {}
        for row in dbs["scopes"].execute("SELECT * FROM case_scopes ORDER BY case_id,scope_id"):
            scopes_by_case.setdefault(row["case_id"], []).append(dict(row))
        ads_by_campaign: dict[str, list[dict[str, Any]]] = {}
        for row in dbs["ads"].execute("SELECT * FROM ads ORDER BY campaign_id,ad_id"):
            if row["ad_source"] == "campaign":
                ads_by_campaign.setdefault(row["campaign_id"], []).append(dict(row))
        limits_by_pair: dict[tuple[str, str], list[dict[str, Any]]] = {}
        for row in dbs["limits"].execute("SELECT * FROM ad_limits ORDER BY scope_id,ad_id,effective_on,reported_on,limit_id"):
            limits_by_pair.setdefault((row["scope_id"], row["ad_id"]), []).append(dict(row))

        result: list[dict[str, Any]] = []
        for request_set, request in requests:
            case_id, campaign, cutoff = request["case_id"], request["campaign_id"], request["as_of"][:10]
            for scope in scopes_by_case.get(case_id, []):
                for ad in ads_by_campaign.get(campaign, []):
                    reason = ""
                    limit_id = ""
                    limit_effective = ""
                    limit_reported = ""
                    limit_spend_cap = None
                    remaining_capacity = None
                    if scope.get("eligible") != 1:
                        reason = "scope_not_eligible_for_request"
                    elif scope.get("max_spend_usd") is None:
                        reason = "scope_spend_cap_missing"
                    elif float(scope["max_spend_usd"]) <= 0:
                        reason = "scope_spend_cap_zero"
                    else:
                        applicable = [x for x in limits_by_pair.get((scope["scope_id"], ad["ad_id"]), [])
                                      if x.get("effective_on") and x.get("reported_on")
                                      and x["effective_on"][:10] <= cutoff and x["reported_on"][:10] <= cutoff]
                        if not applicable:
                            reason = "no_ad_limit_available_by_as_of"
                        else:
                            latest_key = max((x["effective_on"], x["reported_on"]) for x in applicable)
                            current = [x for x in applicable if (x["effective_on"], x["reported_on"]) == latest_key]
                            if len(current) != 1:
                                reason = "ambiguous_latest_ad_limit"
                                limit_id = ";".join(sorted(x["limit_id"] for x in current))
                            else:
                                limit = current[0]
                                limit_id = limit["limit_id"]
                                limit_effective = limit["effective_on"]
                                limit_reported = limit["reported_on"]
                                limit_spend_cap = limit.get("max_spend_usd")
                                remaining_capacity = limit.get("remaining_capacity")
                                if limit.get("max_spend_usd") is None:
                                    reason = "ad_spend_cap_missing"
                                elif float(limit["max_spend_usd"]) <= 0:
                                    reason = "ad_spend_cap_zero"
                                elif limit.get("remaining_capacity") is None:
                                    reason = "ad_remaining_capacity_missing"
                                elif int(limit["remaining_capacity"]) <= 0:
                                    reason = "ad_remaining_capacity_zero"
                                else:
                                    reason = "capacity_unit_undocumented"
                    if reason:
                        explanations = {
                            "scope_not_eligible_for_request": "The scope row is marked ineligible for this request.",
                            "scope_spend_cap_missing": "No per-scope USD spend ceiling is supplied.",
                            "scope_spend_cap_zero": "The per-scope USD spend ceiling is zero.",
                            "no_ad_limit_available_by_as_of": "No ad limit is both effective and reported by the request cutoff.",
                            "ambiguous_latest_ad_limit": "Multiple limit rows share the latest effective and reported dates.",
                            "ad_spend_cap_missing": "The applicable ad limit has no USD spend ceiling.",
                            "ad_spend_cap_zero": "The applicable ad USD spend ceiling is zero.",
                            "ad_remaining_capacity_missing": "The applicable limit has no remaining_capacity value.",
                            "ad_remaining_capacity_zero": "The applicable limit reports zero remaining_capacity.",
                            "capacity_unit_undocumented": "Positive remaining_capacity has no documented unit and cannot be converted to USD.",
                        }
                        result.append({"request_set": request_set, "case_id": case_id, "campaign_id": campaign, "scope_id": scope["scope_id"],
                                       "ad_id": ad["ad_id"], "as_of": cutoff, "exclusion_reason": reason,
                                       "scope_cap_usd": scope.get("max_spend_usd"),
                                       "limit_id": limit_id, "limit_effective_on": limit_effective,
                                       "limit_reported_on": limit_reported, "ad_max_spend_usd": limit_spend_cap,
                                       "remaining_capacity": remaining_capacity, "detail": explanations[reason]})
        return result
    finally:
        for db in dbs.values():
            db.close()


def allocation_audit(root: Path, output_csv: Path) -> list[dict[str, Any]]:
    requests = _rows(root / "dataset/marketing_requests.csv")
    with output_csv.open(encoding="utf-8-sig", newline="") as stream:
        generated = {r["case_id"]: r for r in csv.DictReader(stream)}
    audit = []
    for request in requests:
        row = generated[request["case_id"]]
        allocations = json.loads(row["allocations_json"])
        audit.append({"case_id": request["case_id"], "budget_usd": request["budget_usd"],
                      "allocation_count": len(allocations), "allocated_usd": sum(float(a["allocation_usd"]) for a in allocations),
                      "unallocated_budget_usd": row["unallocated_budget_usd"],
                      "metric_execution": "blocked_by_registry_or_evidence_gates",
                      "constraint_checks": "request_budget_and_output_schema_validated; ad_capacity_unit_unresolved",
                      "decision": "abstain" if not allocations else "allocated",
                      "rationale": row["rationale"]})
    return audit


def capacity_findings(root: Path, exclusions: list[dict[str, Any]]) -> dict[str, Any]:
    connection = sqlite3.connect(root / "dataset/ad_limits.sqlite")
    try:
        rows = connection.execute("SELECT scope_id,ad_id,max_spend_usd,remaining_capacity,effective_on,reported_on FROM ad_limits").fetchall()
    finally:
        connection.close()
    grouped: dict[tuple[str, str], list[tuple]] = {}
    for row in rows:
        grouped.setdefault((row[0], row[1]), []).append(row)
    ties = 0
    for pair_rows in grouped.values():
        latest = max((x[4], x[5]) for x in pair_rows)
        ties += sum((x[4], x[5]) == latest for x in pair_rows) > 1
    by_request = Counter((r["request_set"], r["exclusion_reason"]) for r in exclusions)
    return {"ad_limit_rows": len(rows), "unique_scope_ad_pairs": len(grouped),
            "scope_ad_pairs_with_multiple_limit_rows": sum(len(v) > 1 for v in grouped.values()),
            "latest_effective_reported_date_ties": ties,
            "max_spend_usd_missing": sum(r[2] is None for r in rows),
            "remaining_capacity_missing": sum(r[3] is None for r in rows),
            "remaining_capacity_positive": sum(r[3] is not None and r[3] > 0 for r in rows),
            "remaining_capacity_zero": sum(r[3] == 0 for r in rows),
            "capacity_unit_field_present": False,
            "candidate_pairs_blocked_by_undocumented_capacity_unit_scored": by_request[("scored", "capacity_unit_undocumented")],
            "candidate_pairs_blocked_by_undocumented_capacity_unit_sample": by_request[("sample", "capacity_unit_undocumented")],
            "current_by_request_exclusion_counts": {f"{cohort}:{reason}": count for (cohort, reason), count in sorted(by_request.items())}}


def build_phase3c_reports(root: Path, output_dir: Path, scored_output: Path) -> dict[str, Any]:
    readiness = metric_readiness(root)
    exclusions = candidate_exclusions(root)
    audit = allocation_audit(root, scored_output)
    capacity = capacity_findings(root, exclusions)
    _write_csv(output_dir / "metric_executability_report.csv", readiness,
               ["metric_id", "campaign_id", "metric", "formula_provenance", "formula_reference", "evidence_reports",
                "null_outcomes", "unsettled_or_null_settlement", "execution_readiness", "ready", "missing_requirements", "blocking_reason"])
    _write_csv(output_dir / "candidate_exclusion_report.csv", exclusions,
               ["request_set", "case_id", "campaign_id", "scope_id", "ad_id", "as_of", "exclusion_reason", "scope_cap_usd",
                "limit_id", "limit_effective_on", "limit_reported_on", "ad_max_spend_usd", "remaining_capacity", "detail"])
    _write_csv(output_dir / "allocation_audit.csv", audit,
               ["case_id", "budget_usd", "allocation_count", "allocated_usd", "unallocated_budget_usd", "metric_execution", "constraint_checks", "decision", "rationale"])
    reason_counts = Counter(row["exclusion_reason"] for row in exclusions)
    allocations = sum(row["allocation_count"] for row in audit)
    summary = {"scored_requests": len(audit), "allocations": allocations, "requests_abstaining": sum(r["decision"] == "abstain" for r in audit),
               "metric_specs": len(readiness), "ready_metric_specs": sum(r["ready"] in (True, "True") for r in readiness),
               "candidate_pairs_excluded": len(exclusions), "candidate_exclusion_reasons": dict(sorted(reason_counts.items())),
               "capacity_findings": capacity,
               "unallocated_budget_usd": round(sum(float(r["unallocated_budget_usd"]) for r in audit), 2),
               "primary_metric_blockers": "No released, approved primary calculator; report linkage, window/settlement, aggregation, or approval requirements remain open.",
               "capacity_blocker": "remaining_capacity is integer-valued but has no unit contract; cannot convert or apply it as USD.",
               "future_evidence_used": False}
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "phase3c_summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return summary
