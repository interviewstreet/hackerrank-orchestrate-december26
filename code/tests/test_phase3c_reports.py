from pathlib import Path

from phase3c.reports import candidate_exclusions, capacity_findings, metric_readiness

ROOT = Path(__file__).resolve().parents[2]


def test_metric_readiness_covers_primary_and_secondary_specs_without_promoting_candidates():
    rows = metric_readiness(ROOT)
    assert len(rows) == 63
    assert sum(r["metric_id"].startswith("ms-v2-primary-") for r in rows) == 30
    assert sum(r["metric_id"].startswith("secondary:") for r in rows) == 33
    assert not any(r["ready"] for r in rows)
    assert all(r["execution_readiness"] == "blocked" for r in rows if r["metric_id"].startswith("secondary:"))


def test_capacity_audit_preserves_units_and_as_of_limit_lineage():
    exclusions = candidate_exclusions(ROOT)
    positive_unknown = [r for r in exclusions if r["exclusion_reason"] == "capacity_unit_undocumented"]
    assert len(positive_unknown) == 1
    row = positive_unknown[0]
    assert (row["request_set"], row["case_id"], row["scope_id"], row["ad_id"]) == ("sample", "case_01", "scope_110", "ad_12")
    assert row["limit_id"] == "ad-limit_01"
    assert row["limit_effective_on"] <= row["as_of"]
    assert row["limit_reported_on"] <= row["as_of"]
    assert row["remaining_capacity"] == 12
    findings = capacity_findings(ROOT, exclusions)
    assert findings["ad_limit_rows"] == 792
    assert findings["scope_ad_pairs_with_multiple_limit_rows"] == 194
    assert findings["latest_effective_reported_date_ties"] == 0
    assert findings["remaining_capacity_missing"] == 774
    assert findings["remaining_capacity_positive"] == 1
    assert findings["capacity_unit_field_present"] is False
