from __future__ import annotations

import csv
import json
import sqlite3
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def _table(db_name: str, table: str) -> list[dict]:
    path = (ROOT / "dataset" / db_name).resolve()
    connection = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    try:
        return [dict(row) for row in connection.execute(f'SELECT * FROM "{table}"')]
    finally:
        connection.close()


def test_every_worked_allocation_traces_to_eligible_scope_and_campaign_ad():
    requests = {row["case_id"]: row for row in _csv(ROOT / "dataset/sample_marketing_requests.csv")}
    worked = _csv(ROOT / "dataset/sample_output.csv")
    scopes = _table("case_scopes.sqlite", "case_scopes")
    ads = {row["ad_id"]: row for row in _table("ads.sqlite", "ads")}
    deliveries = _table("delivery_report.sqlite", "delivery_report")
    assert len(worked) == 37

    allocation_count = 0
    for case in worked:
        request = requests[case["case_id"]]
        for allocation in json.loads(case["allocations_json"]):
            allocation_count += 1
            ad_id = allocation["ad_variant_id"]
            scope_id = allocation["scope"]["scope_id"]
            request_scopes = [s for s in scopes if s["scope_id"] == scope_id and s["case_id"] == case["case_id"]]
            assert len(request_scopes) == 1
            assert request_scopes[0]["eligible"] == 1
            assert ads[ad_id]["campaign_id"] == request["campaign_id"]
            assert ads[ad_id]["ad_source"] == "campaign"
            assert any(d["scope_id"] == scope_id and d["ad_id"] == ad_id
                       and d["delivery_date"] <= request["as_of"] for d in deliveries)
    assert allocation_count == 59


def test_worked_confirmed_metric_claims_have_no_settled_pair_level_sources_by_cutoff():
    requests = {row["case_id"]: row for row in _csv(ROOT / "dataset/sample_marketing_requests.csv")}
    worked = _csv(ROOT / "dataset/sample_output.csv")
    deliveries = _table("delivery_report.sqlite", "delivery_report")
    outcomes = _table("outcome_reports.sqlite", "outcome_reports")
    secondary = _table("secondary_reports.sqlite", "secondary_reports")
    outcomes_by_delivery: dict[str, list[dict]] = {}
    secondary_by_delivery: dict[str, list[dict]] = {}
    for row in outcomes:
        outcomes_by_delivery.setdefault(row["delivery_id"], []).append(row)
    for row in secondary:
        secondary_by_delivery.setdefault(row["delivery_id"], []).append(row)

    primary_claims = secondary_claims = 0
    for case in worked:
        request = requests[case["case_id"]]
        for decision in json.loads(case["decision_metrics_json"]):
            pair_deliveries = [d for d in deliveries
                               if d["ad_id"] == decision["ad_variant_id"]
                               and d["scope_id"] == decision["scope"]["scope_id"]
                               and d["delivery_date"] <= request["as_of"]]
            ids = {d["delivery_id"] for d in pair_deliveries}
            primary = decision["primary"]
            if primary["status"] == "confirmed":
                primary_claims += 1
                asof = [r for did in ids for r in outcomes_by_delivery.get(did, [])
                        if r["event"] == request["success_event"] and r["stage"] == "outcome"
                        and r["reported_on"] <= request["as_of"]]
                settled = [r for r in asof if r["settles_on"] and r["settles_on"] <= request["as_of"]]
                assert not settled, case["case_id"]
            metric = decision.get("secondary")
            if metric and metric["status"] == "confirmed":
                secondary_claims += 1
                asof = [r for did in ids for r in secondary_by_delivery.get(did, [])
                        if r["metric"] == metric["name"] and r["reported_on"] <= request["as_of"]]
                settled = [r for r in asof if r["settles_on"] and r["settles_on"] <= request["as_of"]]
                assert not settled, case["case_id"]
    assert primary_claims == 270
    assert secondary_claims == 206


def test_worked_allocation_capacity_is_not_inferred_from_budget_or_spend():
    requests = {row["case_id"]: row for row in _csv(ROOT / "dataset/sample_marketing_requests.csv")}
    worked = _csv(ROOT / "dataset/sample_output.csv")
    limits = _table("ad_limits.sqlite", "ad_limits")
    states = Counter()
    for case in worked:
        request = requests[case["case_id"]]
        for allocation in json.loads(case["allocations_json"]):
            pair = (allocation["scope"]["scope_id"], allocation["ad_variant_id"])
            applicable = [r for r in limits if (r["scope_id"], r["ad_id"]) == pair
                          and r["effective_on"] <= request["as_of"] and r["reported_on"] <= request["as_of"]]
            if not applicable:
                states["no_applicable_limit"] += 1
                continue
            latest = max((r["effective_on"], r["reported_on"]) for r in applicable)
            current = [r for r in applicable if (r["effective_on"], r["reported_on"]) == latest]
            if len(current) != 1:
                states["ambiguous_current_limit"] += 1
            elif current[0]["remaining_capacity"] is None:
                states["unknown_capacity"] += 1
            elif current[0]["remaining_capacity"] == 0:
                states["zero_capacity"] += 1
            else:
                states["positive_known_capacity"] += 1
    assert states == Counter({"no_applicable_limit": 53, "unknown_capacity": 5, "positive_known_capacity": 1})
