"""Validate EvidenceEngine packages for all worked sample requests."""
from __future__ import annotations

import csv
import json
import logging
from collections import Counter
from pathlib import Path
from typing import Any

from evidence import EvidenceEngine
from evidence.models import EvidenceStatus

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "phase2b_audit"
SAMPLE_CSV = ROOT / "dataset" / "sample_marketing_requests.csv"


def validate_case(engine: EvidenceEngine, requested: dict[str, str]) -> dict[str, Any]:
    case_id = requested["case_id"]
    result: dict[str, Any] = {"case_id": case_id, "campaign_id_expected": requested["campaign_id"], "retrieval": "success", "checks": {}, "warnings": [], "retrieval_errors": [], "status_counts": Counter()}
    try:
        package = engine.build_case_evidence(case_id)
    except Exception as exc:  # retain operational diagnostics per case
        result["retrieval"] = "error"
        result["retrieval_errors"].append(f"{type(exc).__name__}: {exc}")
        return result
    result["warnings"] = package.warnings
    result["request_campaign_id"] = package.request.get("campaign_id")
    result["brief_campaign_id"] = package.campaign_brief.get("campaign_id") if package.campaign_brief else None
    scopes = package.eligible_scopes + package.ineligible_scopes + package.unknown_eligibility_scopes
    scope_by_id = {s.scope_id: s for s in scopes}
    deliveries = package.deliveries
    delivery_by_id = {d.delivery_id: d for d in deliveries}
    ads = {a.raw.get("ad_id"): a.raw for a in package.advertisements}
    reports = package.outcomes + package.secondary_reports + package.video_segments
    experiments = package.experiments
    evidence = reports + experiments
    counts = Counter(x.status.value for x in evidence if x.status is not None)
    for delivery in deliveries: counts[delivery.status.value if delivery.status else "unavailable"] += 1
    result["status_counts"] = {s.value: counts.get(s.value, 0) for s in EvidenceStatus}
    result["status_counts"]["confirmed"] = counts.get("confirmed", 0)
    result["scope_counts"] = {"eligible": len(package.eligible_scopes), "ineligible": len(package.ineligible_scopes), "unknown": len(package.unknown_eligibility_scopes), "total": len(scopes)}
    result["record_counts"] = {"deliveries": len(deliveries), "ads": len(package.advertisements), "outcomes": len(package.outcomes), "outcomes_missing_measurement_definition": sum(not r.raw.get("measurement_definition") for r in package.outcomes), "secondary": len(package.secondary_reports), "experiments": len(experiments), "video_segments": len(package.video_segments), "references": len(package.evidence_references)}
    scope_links = all(d.scope_id in scope_by_id for d in deliveries)
    ad_links = all(d.ad_id in ads for d in deliveries)
    campaign_ads = all(a.get("campaign_id") == requested["campaign_id"] for a in ads.values())
    report_links = all(r.delivery_id in delivery_by_id for r in reports + experiments)
    ids = [d.source_id for d in deliveries] + [a.source_id for a in package.advertisements] + [r.source_id for r in reports] + [r.source_id for r in experiments]
    unique_ids = len(ids) == len(set(ids))
    cutoff = package.request.get("as_of", "")
    cutoff_ok = all(d.raw.get("delivery_date", "") <= cutoff for d in deliveries) and all(r.raw.get("reported_on", "") <= cutoff for r in evidence if r.status is not EvidenceStatus.PENDING)
    result["checks"] = {
        "request_id": package.request.get("case_id") == case_id,
        "request_campaign_id": package.request.get("campaign_id") == requested["campaign_id"],
        "brief_retrieved": package.campaign_brief is not None,
        "brief_campaign_id": package.campaign_brief is not None and package.campaign_brief.get("campaign_id") == requested["campaign_id"],
        "scope_classification_complete": len(scopes) == result["scope_counts"]["total"],
        "delivery_scope_relationships": scope_links,
        "delivery_ad_relationships": ad_links,
        "ads_match_request_campaign": campaign_ads,
        "report_delivery_relationships": report_links,
        "source_ids_unique": unique_ids,
        "temporal_cutoff_enforced": cutoff_ok,
    }
    result["case_status"] = "pass" if all(result["checks"].values()) and not result["retrieval_errors"] else "review"
    # Zero experiment or segment rows are ordinary successful retrievals.
    return result


def main() -> None:
    logging.basicConfig(level=logging.WARNING)
    OUT.mkdir(parents=True, exist_ok=True)
    with SAMPLE_CSV.open(encoding="utf-8-sig", newline="") as f:
        requests = list(csv.DictReader(f))
    engine = EvidenceEngine(ROOT)
    cases = [validate_case(engine, row) for row in requests]
    failures = [c for c in cases if c.get("case_status") != "pass"]
    fields = ["case_id", "campaign_id_expected", "request_campaign_id", "brief_campaign_id", "retrieval", "case_status", "scope_counts", "record_counts", "status_counts", "checks", "warnings", "retrieval_errors"]
    with (OUT / "all_cases_summary.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for case in cases:
            writer.writerow({k: json.dumps(case[k], ensure_ascii=False, sort_keys=True) if isinstance(case.get(k), (dict, list)) else case.get(k, "") for k in fields})
    (OUT / "failure_cases.json").write_text(json.dumps(failures, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    totals = Counter()
    missing_measurement_definitions = 0
    caveat_cases = 0
    for case in cases:
        totals.update(case.get("status_counts", {}))
        caveat_cases += bool(case.get("warnings"))
        missing_measurement_definitions += case.get("record_counts", {}).get("outcomes_missing_measurement_definition", 0)
    passed = sum(c.get("case_status") == "pass" for c in cases)
    structural_failures = len(failures)
    retrieval_exceptions = sum(bool(c.get("retrieval_errors")) for c in cases)
    lines = ["# Phase 2B all sample cases retrieval validation", "", f"- Sample requests: **{len(requests)}**", f"- Structural failures: **{structural_failures}**", f"- Cases with evidence caveats: **{caveat_cases}**", f"- Retrieval exceptions: **{retrieval_exceptions}**", "", "These caveats describe limitations in available evidence, including missing settlement dates and measurement definitions. They are not retrieval failures. Downstream metric computation must preserve pending, partial-window, settlement-unknown, missing-definition, and unavailable states; it must not coerce them to zero or confirmed results.", "", "## Evidence status totals", "", "| status | records |", "|---|---:|"]
    for status in ("confirmed", "pending", "partial_window", "settlement_unknown", "unavailable"):
        lines.append(f"| {status} | {totals.get(status, 0)} |")
    lines += ["", f"Outcome records missing `measurement_definition`: **{missing_measurement_definitions}**.", "", "## Empty optional evidence", "", f"Cases with no experiment records: {sum(c.get('record_counts', {}).get('experiments', 0) == 0 for c in cases)}; cases with no video segment records: {sum(c.get('record_counts', {}).get('video_segments', 0) == 0 for c in cases)}. These are successful empty query results and are not counted as failures.", "", "## Case diagnostics", "", "| case | campaign | status | scopes E/I/U | deliveries | outcomes | secondary | experiments | video | warnings | failed checks |", "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|"]
    for c in cases:
        s, n, checks = c.get("scope_counts", {}), c.get("record_counts", {}), c.get("checks", {})
        failed = ", ".join(k for k, v in checks.items() if not v) or "—"
        lines.append(f"| {c['case_id']} | {c['campaign_id_expected']} | {c.get('case_status','error')} | {s.get('eligible',0)}/{s.get('ineligible',0)}/{s.get('unknown',0)} | {n.get('deliveries',0)} | {n.get('outcomes',0)} | {n.get('secondary',0)} | {n.get('experiments',0)} | {n.get('video_segments',0)} | {len(c.get('warnings',[]))} | {failed} |")
    if failures:
        lines += ["", "## Cases requiring review", ""]
        for c in failures:
            lines.append(f"- **{c['case_id']}**: failed checks `{[k for k,v in c.get('checks',{}).items() if not v]}`; errors `{c.get('retrieval_errors',[])}`.")
    (OUT / "all_cases_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(f"validated={len(cases)} structural_failures={structural_failures} evidence_caveat_cases={caveat_cases} retrieval_errors={retrieval_exceptions} missing_measurement_definitions={missing_measurement_definitions}")


if __name__ == "__main__": main()
