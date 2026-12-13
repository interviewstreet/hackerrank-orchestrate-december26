import csv
import json
import sqlite3
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

from metric_registry.models import AggregationMethod, ExecutionReadiness, FormulaProvenance, PopulationClassification
from evidence.models import EvidenceRecord, EvidenceStatus
from phase3e.postman import cost_per_unique_download, cost_per_unique_download_from_sqlite, qualifying_unique_people, spend_from_delivery_sqlite, secondary_rate_from_sqlite
from phase3e.audit import schema_inventory
from recommendation.engine import RecommendationEngine
from recommendation.executable import build_executable_candidates
from recommendation.metrics import MetricExecutor, SecondaryCalculation
from recommendation.output import write_output


def db(root: Path, filename: str, ddl: str, rows=()):
    con = sqlite3.connect(root / "dataset" / filename)
    try:
        con.execute(ddl)
        if rows:
            con.executemany(f"INSERT INTO {ddl.split('(')[0].split()[-1]} VALUES ({','.join('?' for _ in rows[0])})", rows)
        con.commit()
    finally:
        con.close()


def test_postman_synthetic_unique_48h_secondary_and_allocation_pipeline(tmp_path):
    root = tmp_path
    (root / "dataset/campaign_briefs").mkdir(parents=True)
    request = {"case_id": "postman_synthetic", "campaign_id": "campaign_05", "budget_usd": "20",
        "objective": "cost_per_outcome", "success_event": "unique_confirmed_intended_guide_download", "as_of": "2026-12-01",
        "secondary_metric": "synthetic_failure_rate", "secondary_operator": "<=", "secondary_limit_pct": "10", "question": ""}
    with (root / "dataset/marketing_requests.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(request)); writer.writeheader(); writer.writerow(request)
    db(root, "case_scopes.sqlite", "CREATE TABLE case_scopes(scope_id TEXT,case_id TEXT,country TEXT,region TEXT,audience TEXT,platform TEXT,channel TEXT,device TEXT,os TEXT,language TEXT,age_band TEXT,eligible INTEGER,max_spend_usd REAL)",
       [("scope_p", "postman_synthetic", "US", "CA", "engineers", "web", "social", "mobile", "iOS", "en", "adult", 1, 50)])
    db(root, "ads.sqlite", "CREATE TABLE ads(ad_id TEXT,campaign_id TEXT,ad_copy TEXT,cta TEXT,media_path TEXT,ad_source TEXT,brand TEXT)",
       [("ad_p", "campaign_05", "Download guide", "Download", "", "campaign", "Postman")])
    db(root, "delivery_report.sqlite", "CREATE TABLE delivery_report(delivery_id TEXT,scope_id TEXT,delivery_date TEXT,impressions INTEGER,clicks INTEGER,interactions INTEGER,video_starts INTEGER,spend_usd REAL,ad_id TEXT)",
       [("delivery_p", "scope_p", "2026-11-01", 100, 3, 3, 0, 10, "ad_p")])
    db(root, "outcome_reports.sqlite", "CREATE TABLE outcome_reports(report_id TEXT,delivery_id TEXT,event TEXT,stage TEXT,count INTEGER,reported_on TEXT,settles_on TEXT,measurement_definition TEXT)",
       [("report_p", "delivery_p", "unique_confirmed_intended_guide_download", "outcome", 1, "2026-11-25", "2026-11-26", "Final attributed unique PDF delivery per person within 48 hours")])
    db(root, "secondary_reports.sqlite", "CREATE TABLE secondary_reports(report_id TEXT,delivery_id TEXT,metric TEXT,numerator INTEGER,denominator INTEGER,window_days INTEGER,reported_on TEXT,settles_on TEXT)",
       [("secondary_p", "delivery_p", "synthetic_failure_rate", 0, 2, 2, "2026-11-25", "2026-11-26")])
    db(root, "video_segment_metrics.sqlite", "CREATE TABLE video_segment_metrics(segment_report_id TEXT,delivery_id TEXT,segment_start_ms INTEGER,segment_end_ms INTEGER,playbacks_at_start INTEGER,playbacks_at_end INTEGER,cta_clicks INTEGER,reported_on TEXT)")
    db(root, "ab_tests.sqlite", "CREATE TABLE ab_tests(comparison_id TEXT,arm_id TEXT,delivery_id TEXT,assignment_method TEXT,changed_element TEXT,held_fixed TEXT,reported_on TEXT)")
    db(root, "ad_limits.sqlite", "CREATE TABLE ad_limits(limit_id TEXT,scope_id TEXT,ad_id TEXT,max_spend_usd REAL,remaining_capacity INTEGER,effective_on TEXT,reported_on TEXT,reason TEXT,remaining_capacity_unit TEXT)",
       [("limit_p", "scope_p", "ad_p", 40, 15, "2026-10-01", "2026-10-01", "synthetic USD", "USD")])

    events = [
        {"kind": "click", "person_id": "p1", "assigned_ad": "ad_p", "cohort_id": "cohort_p", "event_time": "2026-11-01T10:00:00"},
        {"kind": "click", "person_id": "p1", "assigned_ad": "ad_p", "cohort_id": "cohort_p", "event_time": "2026-11-01T11:00:00"},
        {"kind": "click", "person_id": "p2", "assigned_ad": "ad_p", "cohort_id": "cohort_p", "event_time": "2026-11-01T12:00:00"},
        {"kind": "download", "person_id": "p1", "assigned_ad": "ad_p", "intended_guide": True, "pdf_delivered": True, "cohort_id": "cohort_p", "event_time": "2026-11-02T09:00:00"},
        {"kind": "download", "person_id": "p1", "assigned_ad": "ad_p", "intended_guide": True, "pdf_delivered": True, "cohort_id": "cohort_p", "event_time": "2026-11-02T10:00:00"},
        {"kind": "download", "person_id": "p2", "assigned_ad": "ad_p", "intended_guide": False, "pdf_delivered": True, "cohort_id": "cohort_p", "event_time": "2026-11-01T13:00:00"},
        {"kind": "download", "person_id": "p2", "assigned_ad": "ad_p", "intended_guide": True, "pdf_delivered": True, "cohort_id": "cohort_p", "event_time": "2026-11-03T14:01:00"},
    ]
    event_db = root / "dataset/synthetic_events.sqlite"
    con = sqlite3.connect(event_db)
    con.execute("CREATE TABLE synthetic_events(event_id TEXT PRIMARY KEY,kind TEXT,person_id TEXT,assigned_ad TEXT,intended_guide INTEGER,pdf_delivered INTEGER,cohort_id TEXT,event_time TEXT)")
    con.executemany("INSERT INTO synthetic_events VALUES (?,?,?,?,?,?,?,?)", [
        (f"event_{i}", e["kind"], e["person_id"], e.get("assigned_ad"), int(e.get("intended_guide", 0)), int(e.get("pdf_delivered", 0)), e["cohort_id"], e["event_time"])
        for i, e in enumerate(events, 1)
    ])
    con.commit(); con.close()
    assert qualifying_unique_people(events, as_of="2026-12-01T00:00:00", cohort_id="cohort_p") == {"p1"}
    assert cost_per_unique_download(Decimal("10"), events, as_of="2026-12-01T00:00:00", cohort_id="cohort_p") == Decimal("10")
    spend = spend_from_delivery_sqlite(root / "dataset/delivery_report.sqlite", ["delivery_p"], as_of="2026-12-01")
    assert spend == Decimal("10")
    assert secondary_rate_from_sqlite(root / "dataset/secondary_reports.sqlite", "synthetic_failure_rate", ["delivery_p"], as_of="2026-12-01") == Decimal("0")
    assert cost_per_unique_download_from_sqlite(event_db, spend, as_of="2026-12-01T00:00:00", cohort_id="cohort_p") == Decimal("10")

    spec = SimpleNamespace(metric_spec_id="synthetic_postman_v1", campaign_id="campaign_05", metric_role="primary",
        objective="cost_per_outcome", success_event="unique_confirmed_intended_guide_download", unit="USD/qualifying_outcome",
        execution_readiness=ExecutionReadiness.APPROVED_FOR_CALCULATION, formula_provenance=FormulaProvenance.SOURCE_EXPLICIT,
        population_classification=PopulationClassification.SOURCE_EXPLICIT, approval_references=("TEST-ONLY",),
        measurement_definition_requirements=SimpleNamespace(required=True, accepted_definition_keys=("Final",)),
        measurement_window=SimpleNamespace(kind="duration", completion_rule="48 hours elapsed"),
        aggregation_method=AggregationMethod.COST_OVER_OUTCOME, aggregation_grain="cohort",
        deduplication_key=("person_id",))
    secondary_spec = SimpleNamespace(metric_spec_id="synthetic_secondary_v1", campaign_id="campaign_05",
        metric_role="secondary_constraint", secondary_metric="synthetic_failure_rate",
        execution_readiness=ExecutionReadiness.APPROVED_FOR_CALCULATION, approval_references=("TEST-ONLY",),
        measurement_definition_requirements=SimpleNamespace(required=False),
        aggregation_method=AggregationMethod.RATIO_OF_SUMS, aggregation_grain="delivery", unit="percent")
    registry = SimpleNamespace(specifications=(spec, secondary_spec))
    def secondary_calculator(row, package):
        value = secondary_rate_from_sqlite(root / "dataset/secondary_reports.sqlite", "synthetic_failure_rate", ["delivery_p"], as_of="2026-12-01")
        return SecondaryCalculation(value=value, source_refs=("secondary_p",), settled=True,
                                   definition_accepted=True, reporting_complete=True,
                                   attribution_complete=True, reason="synthetic finalized secondary",
                                   measurement_definition_valid=True, denominator_valid=True,
                                   aggregation_valid=True)
    engine = RecommendationEngine(root, registry=registry,
        calculators={spec.metric_spec_id: lambda _spec, _package: cost_per_unique_download_from_sqlite(event_db, spend_from_delivery_sqlite(root / "dataset/delivery_report.sqlite", ["delivery_p"], as_of="2026-12-01"), as_of="2026-12-01T00:00:00", cohort_id="cohort_p")},
        secondary_calculators={"synthetic_failure_rate": secondary_calculator})
    row, _ = engine.process(request)
    assert json.loads(row["allocations_json"])[0]["allocation_usd"] == 15.0
    write_output(root / "output.csv", [row], {"postman_synthetic": Decimal("20")})


def test_candidate_builder_requires_verified_primary_settlement():
    request = SimpleNamespace(campaign_id="campaign_05", objective="cost_per_outcome", as_of="2026-12-01")
    package = SimpleNamespace(outcomes=[SimpleNamespace(metric_name="event", source_id="report", raw={"reported_on": "2026-11-30"})], deliveries=[])
    candidate = SimpleNamespace(ad_id="ad", scope={"scope_id": "scope", "max_spend_usd": 10},
                                limit={"remaining_capacity_unit": "USD", "limit_id": "limit", "max_spend_usd": 10, "remaining_capacity": 10})
    evaluation = SimpleNamespace(calculable=True, settled=False, value=Decimal("1"), status="confirmed")
    assert build_executable_candidates(request, package, [candidate], evaluation, None) == []


def test_secondary_numeric_return_is_rejected_as_unvalidated():
    spec = SimpleNamespace(metric_spec_id="secondary-v1", campaign_id="campaign_05", metric_role="secondary_constraint",
                           secondary_metric="failure_rate", execution_readiness=ExecutionReadiness.APPROVED_FOR_CALCULATION,
                           approval_references=("approved",))
    executor = MetricExecutor(SimpleNamespace(specifications=(spec,)),
                              secondary_calculators={"failure_rate": lambda _request, _package: Decimal("0")})
    result = executor.evaluate_secondary({"secondary_metric": "failure_rate", "secondary_operator": "<=",
                                          "secondary_limit_pct": "10", "campaign_id": "campaign_05"}, package=SimpleNamespace())
    assert not result.calculable
    assert "SecondaryCalculation" in result.reason


def test_secondary_validated_result_is_confirmed():
    spec = SimpleNamespace(metric_spec_id="secondary-v1", campaign_id="campaign_05", metric_role="secondary_constraint",
                           secondary_metric="failure_rate", execution_readiness=ExecutionReadiness.APPROVED_FOR_CALCULATION,
                           approval_references=("approved",), measurement_definition_requirements=SimpleNamespace(required=False),
                           aggregation_method=AggregationMethod.RATIO_OF_SUMS, aggregation_grain="delivery", unit="percent")
    executor = MetricExecutor(SimpleNamespace(specifications=(spec,)), secondary_calculators={
        "failure_rate": lambda _request, _package: SecondaryCalculation(
            value=Decimal("0"), source_refs=("secondary-1",), settled=True,
            definition_accepted=True, reporting_complete=True, attribution_complete=True,
            reason="finalized source-backed result", measurement_definition_valid=True,
            denominator_valid=True, aggregation_valid=True)})
    package = SimpleNamespace(secondary_reports=[EvidenceRecord(
        source_database="secondary_reports.sqlite", source_table="secondary_reports", source_id="secondary-1",
        raw={"metric": "failure_rate", "reported_on": "2026-11-20", "settles_on": "2026-11-21",
             "numerator": 0, "denominator": 2}, metric_name="failure_rate", delivery_id="delivery-1",
        case_id="case-1", status=EvidenceStatus.CONFIRMED)],
        deliveries=[EvidenceRecord("delivery_report.sqlite", "delivery_report", "delivery-1",
                                   {"delivery_date": "2026-11-01"}, case_id="case-1",
                                   delivery_id="delivery-1", scope_id="scope-1", ad_id="ad-1")],
        advertisements=[EvidenceRecord("ads.sqlite", "ads", "ad-1",
                                        {"ad_id": "ad-1", "campaign_id": "campaign_05", "ad_source": "campaign"})])
    result = executor.evaluate_secondary({"secondary_metric": "failure_rate", "secondary_operator": "<=",
                                          "secondary_limit_pct": "10", "campaign_id": "campaign_05",
                                          "case_id": "case-1", "as_of": "2026-12-01"}, package=package)
    assert result.calculable and result.settled and result.meets_limit is True


def test_secondary_reported_before_cutoff_but_settled_after_cutoff_is_blocked():
    spec = SimpleNamespace(metric_spec_id="secondary-v1", campaign_id="campaign_05", metric_role="secondary_constraint",
                           secondary_metric="failure_rate", execution_readiness=ExecutionReadiness.APPROVED_FOR_CALCULATION,
                           approval_references=("approved",), measurement_definition_requirements=SimpleNamespace(required=False),
                           aggregation_method=AggregationMethod.RATIO_OF_SUMS, aggregation_grain="delivery", unit="percent")
    executor = MetricExecutor(SimpleNamespace(specifications=(spec,)), secondary_calculators={
        "failure_rate": lambda _request, _package: SecondaryCalculation(
            value=Decimal("0"), source_refs=("secondary-1",), settled=True,
            definition_accepted=True, reporting_complete=True, attribution_complete=True,
            reason="claimed finalized result", measurement_definition_valid=True,
            denominator_valid=True, aggregation_valid=True)})
    package = SimpleNamespace(secondary_reports=[EvidenceRecord(
        source_database="secondary_reports.sqlite", source_table="secondary_reports", source_id="secondary-1",
        raw={"metric": "failure_rate", "reported_on": "2026-11-20", "settles_on": "2026-12-02",
             "numerator": 1, "denominator": 2}, metric_name="failure_rate", delivery_id="delivery-1",
        case_id="case-1", status=EvidenceStatus.CONFIRMED)],
        deliveries=[EvidenceRecord("delivery_report.sqlite", "delivery_report", "delivery-1",
                                   {"delivery_date": "2026-11-01"}, case_id="case-1",
                                   delivery_id="delivery-1", scope_id="scope-1", ad_id="ad-1")],
        advertisements=[EvidenceRecord("ads.sqlite", "ads", "ad-1",
                                        {"ad_id": "ad-1", "campaign_id": "campaign_05", "ad_source": "campaign"})])
    result = executor.evaluate_secondary({"secondary_metric": "failure_rate", "secondary_operator": "<=",
                                          "secondary_limit_pct": "10", "campaign_id": "campaign_05",
             "case_id": "case-1", "as_of": "2026-12-01"}, package=package)
    assert not result.calculable and "not settled by as_of" in result.reason


def test_secondary_incomplete_source_refs_and_aggregate_mismatch_are_rejected():
    spec = SimpleNamespace(metric_spec_id="secondary-v1", campaign_id="campaign_05", metric_role="secondary_constraint",
                           secondary_metric="failure_rate", execution_readiness=ExecutionReadiness.APPROVED_FOR_CALCULATION,
                           approval_references=("approved",), measurement_definition_requirements=SimpleNamespace(required=False),
                           aggregation_method=AggregationMethod.RATIO_OF_SUMS, aggregation_grain="delivery", unit="percent")
    rows = [EvidenceRecord("secondary_reports.sqlite", "secondary_reports", rid,
                           {"metric": "failure_rate", "reported_on": "2026-11-20", "settles_on": "2026-11-21",
                            "numerator": n, "denominator": 2}, metric_name="failure_rate", delivery_id=rid,
                           case_id="case-1", status=EvidenceStatus.CONFIRMED)
            for rid, n in (("secondary-1", 1), ("secondary-2", 1))]
    common = dict(deliveries=[EvidenceRecord("delivery_report.sqlite", "delivery_report", rid,
                                             {"delivery_date": "2026-11-01"}, case_id="case-1",
                                             delivery_id=rid, scope_id="scope-1", ad_id="ad-1")
                             for rid in ("secondary-1", "secondary-2")],
                  advertisements=[EvidenceRecord("ads.sqlite", "ads", "ad-1",
                                                  {"ad_id": "ad-1", "campaign_id": "campaign_05", "ad_source": "campaign"})])
    def calc(_request, _package):
        return SecondaryCalculation(value=Decimal("50"), source_refs=("secondary-1",), settled=True,
                                    definition_accepted=True, reporting_complete=True, attribution_complete=True,
                                    reason="claimed", measurement_definition_valid=True,
                                    denominator_valid=True, aggregation_valid=True)
    executor = MetricExecutor(SimpleNamespace(specifications=(spec,)), secondary_calculators={"failure_rate": calc})
    package = SimpleNamespace(secondary_reports=rows, **common)
    result = executor.evaluate_secondary({"secondary_metric": "failure_rate", "campaign_id": "campaign_05",
                                          "case_id": "case-1", "as_of": "2026-12-01"}, package=package)
    assert not result.calculable and "incomplete" in result.reason

    def calc_all(_request, _package):
        return SecondaryCalculation(value=Decimal("40"), source_refs=("secondary-1", "secondary-2"), settled=True,
                                    definition_accepted=True, reporting_complete=True, attribution_complete=True,
                                    reason="claimed", measurement_definition_valid=True,
                                    denominator_valid=True, aggregation_valid=True)
    executor = MetricExecutor(SimpleNamespace(specifications=(spec,)), secondary_calculators={"failure_rate": calc_all})
    result = executor.evaluate_secondary({"secondary_metric": "failure_rate", "campaign_id": "campaign_05",
                                          "case_id": "case-1", "as_of": "2026-12-01"}, package=package)
    assert not result.calculable and "does not match" in result.reason

    rows[1].delivery_id = "secondary-1"
    result = executor.evaluate_secondary({"secondary_metric": "failure_rate", "campaign_id": "campaign_05",
                                          "case_id": "case-1", "as_of": "2026-12-01"}, package=package)
    assert not result.calculable and "Repeated secondary snapshots" in result.reason

    rows[1].delivery_id = "secondary-2"
    rows[0].case_id = "other-case"
    result = executor.evaluate_secondary({"secondary_metric": "failure_rate", "campaign_id": "campaign_05",
                                          "case_id": "case-1", "as_of": "2026-12-01"}, package=package)
    assert not result.calculable and "different request" in result.reason


def test_real_schema_inventory_covers_all_eight_databases_without_inventing_identity():
    rows = schema_inventory()
    assert {row["database"] for row in rows} == {
        "ab_tests.sqlite", "ad_limits.sqlite", "ads.sqlite", "case_scopes.sqlite",
        "delivery_report.sqlite", "outcome_reports.sqlite", "secondary_reports.sqlite", "video_segment_metrics.sqlite",
    }
    actual_columns = {row["column"] for row in rows}
    assert not {"person_id", "click_id", "download_id", "event_timestamp", "cohort_id", "snapshot_id"}.intersection(actual_columns)


def test_postman_cutoff_date_includes_the_full_request_day_and_normalizes_timezone():
    events = [
        {"kind": "click", "person_id": "p", "assigned_ad": "a", "cohort_id": "c", "event_time": "2026-12-01T23:00:00+00:00"},
        {"kind": "download", "person_id": "p", "assigned_ad": "a", "intended_guide": True, "pdf_delivered": True, "cohort_id": "c", "event_time": "2026-12-02T00:00:00+00:00"},
    ]
    assert qualifying_unique_people(events, as_of="2026-12-01", cohort_id="c") == {"p"}
