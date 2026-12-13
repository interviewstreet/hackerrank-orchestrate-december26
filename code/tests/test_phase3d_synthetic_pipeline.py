"""Synthetic-only proof that approved evidence reaches the normal production engine."""
import csv
import json
import sqlite3
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

from metric_registry.models import AggregationMethod, ExecutionReadiness, FormulaProvenance, PopulationClassification
from recommendation.engine import RecommendationEngine
from recommendation.output import write_output


def _db(root: Path, filename: str, ddl: str, rows: list[tuple]):
    con = sqlite3.connect(root / "dataset" / filename)
    try:
        con.execute(ddl)
        table = ddl.split("(")[0].split()[-1]
        marks = ",".join("?" for _ in rows[0]) if rows else ""
        if rows:
            con.executemany(f"INSERT INTO {table} VALUES ({marks})", rows)
        con.commit()
    finally:
        con.close()


def test_synthetic_allocation_runs_through_request_evidence_engine_and_writer(tmp_path):
    root = tmp_path
    (root / "dataset" / "campaign_briefs").mkdir(parents=True)
    (root / "code/metric_registry").mkdir(parents=True)
    request = {"case_id": "synthetic_case", "campaign_id": "campaign_04", "budget_usd": "20",
        "objective": "cost_per_outcome", "success_event": "synthetic_confirmed_claim", "as_of": "2026-12-01",
        "secondary_metric": "", "secondary_operator": "", "secondary_limit_pct": "", "question": ""}
    with (root / "dataset/marketing_requests.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(request)); w.writeheader(); w.writerow(request)
    _db(root, "case_scopes.sqlite", "CREATE TABLE case_scopes(scope_id TEXT,case_id TEXT,country TEXT,region TEXT,audience TEXT,platform TEXT,channel TEXT,device TEXT,os TEXT,language TEXT,age_band TEXT,eligible INTEGER,max_spend_usd REAL)",
        [("scope_s", "synthetic_case", "US", "CA", "test", "web", "social", "mobile", "iOS", "en", "adult", 1, 50)])
    _db(root, "ads.sqlite", "CREATE TABLE ads(ad_id TEXT,campaign_id TEXT,ad_copy TEXT,cta TEXT,media_path TEXT,ad_source TEXT,brand TEXT)",
        [("ad_s", "campaign_04", "synthetic creative", "Learn", "", "campaign", "Synthetic")])
    _db(root, "delivery_report.sqlite", "CREATE TABLE delivery_report(delivery_id TEXT,scope_id TEXT,delivery_date TEXT,impressions INTEGER,clicks INTEGER,interactions INTEGER,video_starts INTEGER,spend_usd REAL,ad_id TEXT)",
        [("delivery_s", "scope_s", "2026-11-01", 100, 10, 2, 0, 20, "ad_s")])
    _db(root, "outcome_reports.sqlite", "CREATE TABLE outcome_reports(report_id TEXT,delivery_id TEXT,event TEXT,stage TEXT,count INTEGER,reported_on TEXT,settles_on TEXT,measurement_definition TEXT)",
        [("report_s", "delivery_s", "synthetic_confirmed_claim", "outcome", 4, "2026-11-20", "2026-11-22", "test-only signed final count")])
    _db(root, "secondary_reports.sqlite", "CREATE TABLE secondary_reports(report_id TEXT,delivery_id TEXT,metric TEXT,numerator INTEGER,denominator INTEGER,window_days INTEGER,reported_on TEXT,settles_on TEXT)", [])
    _db(root, "video_segment_metrics.sqlite", "CREATE TABLE video_segment_metrics(segment_report_id TEXT,delivery_id TEXT,segment_start_ms INTEGER,segment_end_ms INTEGER,playbacks_at_start INTEGER,playbacks_at_end INTEGER,cta_clicks INTEGER,reported_on TEXT)", [])
    _db(root, "ab_tests.sqlite", "CREATE TABLE ab_tests(comparison_id TEXT,arm_id TEXT,delivery_id TEXT,assignment_method TEXT,changed_element TEXT,held_fixed TEXT,reported_on TEXT)", [])
    _db(root, "ad_limits.sqlite", "CREATE TABLE ad_limits(limit_id TEXT,scope_id TEXT,ad_id TEXT,max_spend_usd REAL,remaining_capacity INTEGER,effective_on TEXT,reported_on TEXT,reason TEXT,remaining_capacity_unit TEXT)",
        [("limit_s", "scope_s", "ad_s", 40, 15, "2026-10-01", "2026-10-01", "synthetic", "USD")])

    # Explicit test fixture contract and approval marker; never loaded from real data.
    spec = SimpleNamespace(metric_spec_id="synthetic_test_only_v1", campaign_id="campaign_04", metric_role="primary",
        objective="cost_per_outcome", success_event="synthetic_confirmed_claim", unit="USD/outcome",
        execution_readiness=ExecutionReadiness.APPROVED_FOR_CALCULATION,
        formula_provenance=FormulaProvenance.SOURCE_EXPLICIT,
        population_classification=PopulationClassification.SOURCE_EXPLICIT,
        approval_references=("TEST-ONLY: isolated fixture approval",),
        measurement_definition_requirements=SimpleNamespace(required=True, accepted_definition_keys=("signed_final",)),
        measurement_window=SimpleNamespace(kind="duration", completion_rule="7 days elapsed"),
        aggregation_method=AggregationMethod.NO_AGGREGATION, aggregation_grain="delivery",
        deduplication_key=("report_id",))
    registry = SimpleNamespace(specifications=(spec,))

    def calculate_cost_per_outcome(_spec, package):
        exact = [r for r in package.outcomes if r.metric_name == "synthetic_confirmed_claim"]
        delivery_ids = {r.delivery_id for r in exact}
        spend = sum((Decimal(str(d.raw["spend_usd"])) for d in package.deliveries if d.source_id in delivery_ids), Decimal("0"))
        outcomes = sum((Decimal(str(r.raw["count"])) for r in exact), Decimal("0"))
        return spend / outcomes

    engine = RecommendationEngine(root, registry=registry,
        calculators={spec.metric_spec_id: calculate_cost_per_outcome})
    row, budget = engine.process(request)
    assert json.loads(row["allocations_json"]) == [{"ad_variant_id": "ad_s", "scope": {"scope_id": "scope_s"}, "allocation_usd": 15.0}]
    assert Decimal(row["unallocated_budget_usd"]) == Decimal("5.00")
    assert budget == Decimal("20")
    output = root / "synthetic_output.csv"
    write_output(output, [row], {"synthetic_case": Decimal("20")})
    with output.open(encoding="utf-8", newline="") as f:
        stored = next(csv.DictReader(f))
    assert stored["case_id"] == "synthetic_case"
    assert json.loads(stored["decision_metrics_json"])[0]["primary"]["status"] == "confirmed"

    # The reasoning layer can enrich a synthetic verified allocation without
    # changing any deterministic financial or metric output.
    from llm.context import build_reasoning_context
    from llm.pipeline import LLMReasoningPipeline, enrich_output_row
    from llm.provider import MockProvider
    reasoning = {
        "request_interpretation": {"summary": "The test request seeks a confirmed campaign outcome.",
            "objective": "cost_per_outcome", "constraints": [], "status": "understood"},
        "decision_summary": {"status": "partially_allocated", "summary": "The deterministic engine partially allocated the budget."},
        "recommendations": [], "comparisons": [], "creative_recommendations": [], "experiment_proposals": [],
        "limitations": ["This isolated result uses synthetic test evidence."],
        "supporting_evidence_refs": [], "rationale": "The allocation remains exactly as produced by the deterministic engine.",
    }
    reasoning_context = build_reasoning_context(request, row, engine.last_reasoning_context)
    outcome = LLMReasoningPipeline(MockProvider([json.dumps(reasoning)])).reason(reasoning_context)
    assert outcome.response is not None
    enriched = enrich_output_row(row, outcome.response)
    assert enriched["allocations_json"] == row["allocations_json"]
    assert enriched["unallocated_budget_usd"] == row["unallocated_budget_usd"]
    assert enriched["decision_metrics_json"] == row["decision_metrics_json"]
    write_output(root / "synthetic_reasoned_output.csv", [enriched], {"synthetic_case": Decimal("20")})
