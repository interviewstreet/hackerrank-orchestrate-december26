from copy import deepcopy
from decimal import Decimal
from types import SimpleNamespace

import pytest

from evidence.models import CaseEvidencePackage, EvidenceRecord, EvidenceStatus
from metric_registry.models import AggregationMethod
from recommendation.calculators import calculate_cost_per_outcome
from recommendation.metrics import MetricExecutor


def source_package(*, outcomes=None, spend=20):
    req = {"case_id": "case-1", "campaign_id": "campaign_05", "success_event": "download", "objective": "cost_per_outcome", "as_of": "2026-12-01"}
    scope = EvidenceRecord("case_scopes.sqlite", "case_scopes", "scope-1", {"eligible": 1}, case_id="case-1", scope_id="scope-1")
    ad = EvidenceRecord("ads.sqlite", "ads", "ad-1", {"ad_id": "ad-1", "campaign_id": "campaign_05", "ad_source": "campaign"}, ad_id="ad-1")
    delivery = EvidenceRecord("delivery_report.sqlite", "delivery_report", "delivery-1", {"delivery_date": "2026-11-01", "spend_usd": spend}, case_id="case-1", scope_id="scope-1", delivery_id="delivery-1", ad_id="ad-1")
    if outcomes is None:
        outcomes = [{"report_id":"report-1", "delivery_id":"delivery-1", "count":4, "reported_on":"2026-11-20", "settles_on":"2026-11-21", "measurement_definition":"Final download", "stage":"outcome"}]
    records = [EvidenceRecord("outcome_reports.sqlite", "outcome_reports", x.get("report_id", f"report-{i}"), x, case_id=x.get("case_id", "case-1"), scope_id=x.get("scope_id", "scope-1"), delivery_id=x["delivery_id"], ad_id=x.get("ad_id", "ad-1"), metric_name=x.get("event", "download"), status=x.get("status", EvidenceStatus.CONFIRMED)) for i,x in enumerate(outcomes)]
    return CaseEvidencePackage(req, None, [scope], [], [], [delivery], [ad], records, [], [], [], [])


def spec(**updates):
    values = dict(metric_role="primary", objective="cost_per_outcome", campaign_id="campaign_05", success_event="download", unit="USD/outcome", aggregation_method=AggregationMethod.SUM_DISJOINT, aggregation_grain="delivery", deduplication_key=("report_id",), measurement_definition_requirements=SimpleNamespace(required=True, accepted_definition_keys=("final",)))
    values.update(updates)
    return SimpleNamespace(**values)


def unavailable(package, metric_spec=None):
    metric_spec = metric_spec or spec()
    metric_spec.metric_spec_id = "spec-1"
    metric_spec.execution_readiness = "approved_for_calculation"
    metric_spec.formula_provenance = "source_explicit"
    metric_spec.population_classification = "source_explicit"
    metric_spec.approval_references = ("approval",)
    metric_spec.measurement_window = SimpleNamespace(kind="duration", completion_rule="completed", duration_days=1, start_anchor="delivery_date")
    metric_spec.settlement_requirements = SimpleNamespace(required=True)
    metric_spec.eligible_evidence_sources = ("source",)
    executor = MetricExecutor(SimpleNamespace(specifications=(metric_spec,)), {"spec-1": calculate_cost_per_outcome})
    return executor.evaluate_primary(package)


@pytest.mark.parametrize(("field", "value", "reason"), [
    ("settles_on", None, "not settled"), ("settles_on", "2026-12-02", "not settled"),
    ("reported_on", "2026-12-02", "reporting date"), ("reported_on", None, "reporting date"),
    ("measurement_definition", "Unreviewed language", "measurement definition"),
    ("count", None, "NULL"), ("count", 0, "denominator"), ("count", -1, "negative"),
    ("count", "NaN", "non-finite"), ("count", "Infinity", "non-finite"),
    ("count", "bad", "invalid"),
])
def test_invalid_source_rows_never_confirm(field, value, reason):
    row = {"report_id":"report-1", "delivery_id":"delivery-1", "count":4, "reported_on":"2026-11-20", "settles_on":"2026-11-21", "measurement_definition":"Final download", "stage":"outcome"}
    row[field] = value
    result = unavailable(source_package(outcomes=[row]))
    assert result.status == "unavailable" and not result.calculable
    if field == "settles_on":
        assert "settlement" in result.reason.casefold()
    elif field == "reported_on":
        assert "as_of" in result.reason
    else:
        assert reason in result.reason


def test_repeated_snapshot_unlinked_cross_campaign_and_bad_spend_block():
    row = {"report_id":"r1", "delivery_id":"delivery-1", "count":4, "reported_on":"2026-11-20", "settles_on":"2026-11-21", "measurement_definition":"Final", "stage":"outcome"}
    repeated = deepcopy(row); repeated["report_id"] = "r2"
    result = unavailable(source_package(outcomes=[row, repeated]))
    assert result.status == "unavailable" and "Repeated delivery/event reports" in result.reason
    unlinked = deepcopy(row); unlinked["delivery_id"] = "other-delivery"
    result = unavailable(source_package(outcomes=[unlinked]))
    assert result.status == "unavailable" and "no verified request delivery relationship" in result.reason
    result = unavailable(source_package(), spec(campaign_id="campaign_04"))
    assert result.status == "unavailable" and "campaign" in result.reason
    result = unavailable(source_package(spend="-2"))
    assert result.status == "unavailable" and "negative" in result.reason


def test_missing_approval_and_unsupported_aggregation_are_not_registered():
    from recommendation.calculators import build_default_calculators
    bad_approval = spec(metric_spec_id="no-approval", execution_readiness="approved_for_calculation", formula_provenance="source_explicit", approval_references=(), aggregation_method=AggregationMethod.SUM_DISJOINT, aggregation_grain="delivery", eligible_evidence_sources=("source",), settlement_requirements=SimpleNamespace(required=True), measurement_window=SimpleNamespace(kind="duration"))
    bad_aggregation = spec(metric_spec_id="bad-agg", execution_readiness="approved_for_calculation", formula_provenance="source_explicit", approval_references=("approval",), aggregation_method=AggregationMethod.UNRESOLVED, aggregation_grain="delivery", eligible_evidence_sources=("source",), settlement_requirements=SimpleNamespace(required=True), measurement_window=SimpleNamespace(kind="duration"))
    assert build_default_calculators(SimpleNamespace(specifications=(bad_approval, bad_aggregation))) == {}


def test_valid_source_backed_calculation_confirms():
    result = unavailable(source_package())
    assert result.status == "confirmed" and result.value == Decimal("5")
