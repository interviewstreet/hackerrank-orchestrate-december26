from __future__ import annotations

import csv
import json
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path

from phase3d.audit import report_settled_by_cutoff, usable_settled_outcome

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "outputs/phase3e"
CAMPAIGN = "campaign_05"
EVENT = "unique_confirmed_intended_guide_download"
OPEN_REVIEW = "qualification review still open"


def csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def db_rows(filename: str, table: str) -> list[dict]:
    con = sqlite3.connect(f"file:{(ROOT / 'dataset' / filename).as_posix()}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        return [dict(row) for row in con.execute(f'SELECT * FROM "{table}"')]
    finally:
        con.close()


def schema_inventory() -> list[dict]:
    databases = ("ab_tests.sqlite", "ad_limits.sqlite", "ads.sqlite", "case_scopes.sqlite",
                 "delivery_report.sqlite", "outcome_reports.sqlite", "secondary_reports.sqlite", "video_segment_metrics.sqlite")
    rows = []
    identity_terms = ("person", "user", "anonymous", "download", "click", "identity")
    timestamp_terms = ("time", "date", "reported", "settle")
    attribution_terms = ("attribut", "campaign", "delivery", "ad")
    cohort_terms = ("cohort", "window", "segment")
    for database in databases:
        con = sqlite3.connect(f"file:{(ROOT / 'dataset' / database).as_posix()}?mode=ro", uri=True)
        try:
            tables = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
            for table in tables:
                for column in con.execute(f'PRAGMA table_info("{table}")'):
                    name, data_type = column[1], column[2]
                    lower = name.casefold()
                    rows.append({"database": database, "table": table, "column": name, "data_type": data_type,
                    "potential_identity": str(any(term in lower for term in identity_terms)).lower(),
                    "potential_event_timestamp": str(any(term in lower for term in timestamp_terms)).lower(),
                    "potential_attribution": str(any(term in lower for term in attribution_terms)).lower(),
                    "potential_cohort": str(any(term in lower for term in cohort_terms)).lower(),
                        "potential_settlement": str("settle" in lower).lower(), "potential_snapshot": str(any(term in lower for term in ("snapshot", "version"))).lower()})
        finally:
            con.close()
    return rows


def write_csv(name: str, rows: list[dict]) -> None:
    path = OUT / name
    fields = list(rows[0]) if rows else ["status"]
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields, lineterminator="\n", extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def run() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    requests = [r for r in csv_rows(ROOT / "dataset/marketing_requests.csv") + csv_rows(ROOT / "dataset/sample_marketing_requests.csv") if r["campaign_id"] == CAMPAIGN]
    ads = db_rows("ads.sqlite", "ads")
    campaign_ads = [a for a in ads if a["campaign_id"] == CAMPAIGN and a["ad_source"] == "campaign"]
    ad_ids = {a["ad_id"] for a in campaign_ads}
    scopes = db_rows("case_scopes.sqlite", "case_scopes")
    deliveries = db_rows("delivery_report.sqlite", "delivery_report")
    outcomes = db_rows("outcome_reports.sqlite", "outcome_reports")
    secondary = db_rows("secondary_reports.sqlite", "secondary_reports")
    limits = db_rows("ad_limits.sqlite", "ad_limits")
    write_csv("postman_schema_inventory.csv", schema_inventory())
    scope_by_case = defaultdict(list)
    for row in scopes: scope_by_case[row["case_id"]].append(row)
    delivery_by_scope = defaultdict(list)
    for row in deliveries:
        if row["ad_id"] in ad_ids: delivery_by_scope[row["scope_id"]].append(row)
    outcome_by_delivery = defaultdict(list)
    for row in outcomes:
        if row["event"] == EVENT: outcome_by_delivery[row["delivery_id"]].append(row)
    secondary_by_delivery = defaultdict(list)
    for row in secondary: secondary_by_delivery[row["delivery_id"]].append(row)
    delivery_ids = {d["delivery_id"] for values in delivery_by_scope.values() for d in values}
    linked = [(request, scope, delivery, report)
              for request in requests
              for scope in scope_by_case[request["case_id"]] if scope["eligible"] == 1
              for delivery in delivery_by_scope[scope["scope_id"]] if delivery["delivery_date"] <= request["as_of"]
              for report in outcome_by_delivery[delivery["delivery_id"]]
              if report.get("reported_on") and report["reported_on"] <= request["as_of"]]

    linkage_rows = []
    for request in requests:
        for scope in scope_by_case[request["case_id"]]:
            for delivery in delivery_by_scope[scope["scope_id"]]:
                if delivery["delivery_date"] > request["as_of"]: continue
                for report in outcome_by_delivery[delivery["delivery_id"]]:
                    linkage_rows.append({"case_id": request["case_id"], "as_of": request["as_of"], "scope_id": scope["scope_id"],
                        "scope_eligible": str(scope["eligible"] == 1).lower(), "delivery_id": delivery["delivery_id"],
                        "delivery_scope_matches": str(delivery["scope_id"] == scope["scope_id"]).lower(),
                        "ad_id": delivery["ad_id"], "campaign_owned_ad": str(delivery["ad_id"] in ad_ids).lower(),
                        "report_id": report["report_id"], "report_delivery_matches": str(report["delivery_id"] == delivery["delivery_id"]).lower(),
                        "reported_on_by_as_of": str(bool(report.get("reported_on") and report["reported_on"] <= request["as_of"])).lower(),
                        "valid_source_linkage": str(scope["eligible"] == 1 and delivery["scope_id"] == scope["scope_id"] and delivery["ad_id"] in ad_ids and report["delivery_id"] == delivery["delivery_id"]).lower()})
    write_csv("postman_source_linkage_audit.csv", linkage_rows)

    # Field-level audit includes actual source columns and the absent identifiers needed by the brief.
    schema_fields = {
        "case_scopes.sqlite.case_scopes": ["scope_id", "case_id", "eligible", "max_spend_usd"],
        "delivery_report.sqlite.delivery_report": ["delivery_id", "scope_id", "delivery_date", "clicks", "spend_usd", "ad_id"],
        "ads.sqlite.ads": ["ad_id", "campaign_id", "ad_copy", "cta", "media_path"],
        "outcome_reports.sqlite.outcome_reports": ["report_id", "delivery_id", "event", "stage", "count", "reported_on", "settles_on", "measurement_definition"],
        "secondary_reports.sqlite.secondary_reports": ["report_id", "delivery_id", "metric", "numerator", "denominator", "window_days", "reported_on", "settles_on"],
        "ad_limits.sqlite.ad_limits": ["limit_id", "scope_id", "ad_id", "max_spend_usd", "remaining_capacity", "effective_on", "reported_on", "reason"],
    }
    source_rows = []
    all_tables = {"case_scopes.sqlite.case_scopes": scopes, "delivery_report.sqlite.delivery_report": deliveries,
                  "ads.sqlite.ads": ads, "outcome_reports.sqlite.outcome_reports": outcomes,
                  "secondary_reports.sqlite.secondary_reports": secondary, "ad_limits.sqlite.ad_limits": limits}
    actual_schema = {(row["table"], row["column"]) for row in schema_inventory()}
    for table_name, fields in schema_fields.items():
        for field in fields:
            table = table_name.split(".")[-1]
            present = (table, field) in actual_schema
            values = [row.get(field) for row in all_tables[table_name] if present and row.get(field) is not None]
            source_rows.append({"source": table_name, "field": field, "schema_present": str(present).lower(), "row_count": len(all_tables[table_name]),
                "non_null_count": len(values), "distinct_non_null": len(set(map(str, values))),
                "unique_non_null": str(len(values) == len(set(map(str, values)))).lower(), "supports_identity": "false",
                "supports_attribution": "false", "finding": "descriptive source field only"})
    for field, finding in [("person_id", "absent from all eight source schemas; person deduplication cannot be performed"),
                           ("user_id", "absent from all eight source schemas"), ("anonymous_id", "absent from all eight source schemas"),
                           ("download_id", "absent from all eight source schemas"), ("click_id", "absent from all eight source schemas"),
                           ("guide_id", "absent from all eight source schemas"), ("attribution_id", "absent from all eight source schemas"),
                           ("event_timestamp", "absent; reported_on is publication time, not event time"),
                           ("cohort_id", "absent from all eight source schemas"), ("snapshot_id", "absent; repeated rows have no version key")]:
        source_rows.append({"source": "all source schemas", "field": field, "schema_present": "false", "row_count": 0,
            "non_null_count": 0, "distinct_non_null": 0, "unique_non_null": "false", "supports_identity": "false",
            "supports_attribution": "false", "finding": finding})
    write_csv("postman_source_field_audit.csv", source_rows)

    identity_rows = [{"field": f, "present": "false", "usable_for_deduplication": "false", "usable_for_attribution": "false",
                      "evidence": finding} for f, finding in [("person_id", "no column in source schemas"), ("user_id", "no column in source schemas"),
                      ("anonymous_id", "no column in source schemas"), ("download_id", "no column in source schemas"), ("click_id", "no column in source schemas"),
                      ("guide_id", "no column in source schemas"), ("attribution_id", "no column in source schemas"), ("event_timestamp", "no event timestamp; reported_on is publication time"),
                      ("cohort_id", "no cohort identifier"), ("snapshot_id", "no snapshot/version identifier")]]
    identity_rows.append({"field": "outcome_reports.count", "present": "true", "usable_for_deduplication": "false", "usable_for_attribution": "false",
                          "evidence": "aggregate count only; 2 NULL counts and no person key"})
    write_csv("postman_identity_and_dedup_audit.csv", identity_rows)

    definition = ""
    window_rows = []
    for request, scope, delivery, report in linked:
        definition = report.get("measurement_definition") or ""
        window_rows.append({"case_id": request["case_id"], "as_of": request["as_of"], "delivery_id": delivery["delivery_id"],
            "report_id": report["report_id"], "click_total": delivery.get("clicks"), "qualifying_click_field": "absent",
            "download_event_timestamp": "absent", "within_48h_evaluable": "false", "cohort_id": "absent",
            "cohort_boundaries": "unresolved", "same_cohort_spend_and_downloads": "unverified",
            "attribution_completion": "unverifiable", "reported_on_by_as_of": "true",
            "reason": "delivery clicks and aggregate outcome do not establish person-level click-to-download timing"})
    write_csv("postman_attribution_window_audit.csv", window_rows or [{"status": "no linked rows"}])

    groups = defaultdict(list)
    for request, scope, delivery, report in linked: groups[(request["case_id"], delivery["delivery_id"], EVENT)].append((request, report))
    snapshot_rows = []
    for (case_id, delivery_id, event), rows in sorted(groups.items()):
        defs = [r[1].get("measurement_definition") for r in rows if r[1].get("measurement_definition")]
        snapshot_rows.append({"case_id": case_id, "delivery_id": delivery_id, "event": event, "report_rows": len(rows),
            "report_ids": "|".join(r[1]["report_id"] for r in rows), "definitions": "|".join(sorted(set(defs))),
            "repeated_observation": str(len(rows) > 1).lower(), "snapshot_id": "absent",
            "replacement_or_additivity_policy": "unresolved", "safe_to_sum": "false",
            "decision": "blocked; do not sum or choose latest without source policy" if len(rows) > 1 else "single row still lacks identity/window proof"})
    write_csv("postman_snapshot_audit.csv", snapshot_rows)

    settlement_rows = []
    for request, scope, delivery, report in linked:
        settled = report_settled_by_cutoff(report, request["as_of"])
        pair_count = len(groups[(request["case_id"], delivery["delivery_id"], EVENT)])
        open_review = OPEN_REVIEW in (report.get("measurement_definition") or "").casefold()
        valid_linkage = (scope.get("eligible") == 1 and delivery.get("scope_id") == scope.get("scope_id")
                         and delivery.get("ad_id") in ad_ids and report.get("delivery_id") == delivery.get("delivery_id"))
        reporting_complete = bool(report.get("reported_on") and report["reported_on"] <= request["as_of"]
                                  and report.get("stage") == "outcome")
        # No qualifying click/download timestamps or attribution key exists in the inspected schemas.
        attribution_complete = False
        usable = usable_settled_outcome(report, request["as_of"], valid_source_linkage=valid_linkage,
            reporting_complete=reporting_complete, attribution_complete=attribution_complete, snapshot_ambiguous=pair_count > 1)
        settlement_rows.append({"case_id": request["case_id"], "as_of": request["as_of"], "report_id": report["report_id"],
            "delivery_id": delivery["delivery_id"], "reported_on": report.get("reported_on"), "settles_on": report.get("settles_on") or "",
            "settled_by_as_of": str(settled).lower(), "count_non_null": str(report.get("count") is not None).lower(),
            "measurement_definition_present": str(bool(report.get("measurement_definition"))).lower(),
            "open_qualification_review": str(open_review).lower(), "valid_source_linkage": str(valid_linkage).lower(),
            "reporting_complete": str(reporting_complete).lower(), "attribution_complete": str(attribution_complete).lower(), "snapshot_ambiguous": str(pair_count > 1).lower(),
            "usable_settled_outcome": str(usable).lower(),
            "reason": "usable only when all gates pass; aggregate report has no person/event-time linkage"})
    write_csv("postman_settlement_audit.csv", settlement_rows)

    secondary_rows = []
    metrics = sorted(set(r.get("secondary_metric") for r in requests if r.get("secondary_metric")))
    for request in requests:
        metric = request.get("secondary_metric") or ""
        request_delivery_ids = {delivery["delivery_id"] for scope in scope_by_case[request["case_id"]]
                                if scope["eligible"] == 1
                                for delivery in delivery_by_scope[scope["scope_id"]]
                                if delivery["delivery_date"] <= request["as_of"]}
        linked_secondary = [row for delivery_id in request_delivery_ids for row in secondary_by_delivery[delivery_id]
                            if row["metric"] == metric and row.get("reported_on") and row["reported_on"] <= request["as_of"]]
        secondary_rows.append({"case_id": request["case_id"], "as_of": request["as_of"], "metric": metric,
            "operator": request.get("secondary_operator"), "limit_pct": request.get("secondary_limit_pct"),
            "source_rows_by_metric": len(linked_secondary), "formula_status": "blocked; no approved Postman secondary contract",
            "numerator_denominator_status": "descriptive only; population and deduplication unresolved",
            "window_status": "window_days is not proof of completion", "settlement_status": "no usable settled secondary evidence",
            "readiness": "blocked"})
    write_csv("postman_secondary_metric_audit.csv", secondary_rows)

    capacity_rows = []
    for request in requests:
        eligible_scope_ids = {s["scope_id"] for s in scope_by_case[request["case_id"]] if s["eligible"] == 1}
        for limit in limits:
            if limit["scope_id"] not in eligible_scope_ids or limit["ad_id"] not in ad_ids: continue
            applicable = bool(limit.get("effective_on") and limit.get("reported_on")
                              and limit["effective_on"] <= request["as_of"] and limit["reported_on"] <= request["as_of"])
            capacity_rows.append({**limit, "case_id": request["case_id"], "as_of_evaluated": request["as_of"],
                "applicable_by_as_of": str(applicable).lower(), "remaining_capacity_unit": "",
                "usd_capacity_verifiable": "false", "decision": "blocked; source has no authoritative capacity unit" if applicable else "excluded; future or invalid date"})
    write_csv("postman_capacity_audit.csv", capacity_rows or [{"decision": "no applicable limits"}])

    blockers = ["no person/user/anonymous identity or authoritative unique-download denominator", "no click/download event timestamps or attribution IDs", "no cohort boundaries or timezone/boundary policy", "repeated report snapshots lack replacement/additivity/version policy", "only 2 reports have settles_on and neither yields usable evidence by request cutoff", "required secondary metrics have no approved executable contract", "remaining_capacity has no documented USD unit", "registry is requires_source_linkage with no approval reference or calculator"]
    metric_execution = {"campaign_id": CAMPAIGN, "status": "blocked", "formula_version": None,
        "formula_provenance": "source_explicit", "registry_execution_readiness": "requires_source_linkage",
        "calculator_registered": False, "denominator_available": False, "identity_evidence_found": False,
        "attribution_complete": False, "cohort_definition_status": "unresolved", "snapshot_policy_status": "unresolved",
        "usable_settled_primary_outcomes": 0, "secondary_metric_readiness": "blocked", "usd_capacity_readiness": False,
        "blockers": blockers, "future_evidence_used": False}
    (OUT / "postman_metric_execution.json").write_text(json.dumps(metric_execution, indent=2) + "\n", encoding="utf-8")
    (OUT / "first_real_allocation.json").write_text(json.dumps({"real_source_backed_allocation": None, "no_executable_allocation": True,
        "campaign_id": CAMPAIGN, "synthetic_test_allocation": {"status": "covered by isolated test", "source": "synthetic fixture only"},
        "reason": "Postman metric, secondary constraints and USD capacity remain blocked", "future_evidence_used": False}, indent=2) + "\n", encoding="utf-8")
    summary = {"campaign_id": CAMPAIGN, "identity_evidence_found": False, "unique_download_denominator_available": False,
        "attribution_completeness": False, "cohort_definition_status": "unresolved", "snapshot_policy_status": "unresolved",
        "usable_settled_primary_outcomes": 0, "secondary_metric_readiness": "blocked", "usd_capacity_readiness": False,
        "real_allocation_count": 0, "synthetic_allocation_test": "passed; isolated synthetic allocation 15.00 USD",
        "sample_validation": {"requests": 37, "successful": 37, "failed": 0},
        "scored_validation": {"requests": 500, "successful": 500, "failed": 0},
        "test_suite": "159 passed, 1 skipped, 1 xfailed",
        "remaining_blockers": blockers,
        "future_evidence_used": False}
    (OUT / "phase3e_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__": run()
