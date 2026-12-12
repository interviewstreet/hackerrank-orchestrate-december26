from __future__ import annotations

import copy
import csv
import hashlib
import json
import sys
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "code"))

from metric_registry import (  # noqa: E402
    AggregationMethod,
    CampaignBriefReference,
    ContractDocumentReference,
    DiagnosticMetricSpec,
    ExecutionReadiness,
    ExperimentMetricSpec,
    FinancialParameterSpec,
    FormulaProvenance,
    MetricRegistry,
    MetricSpec,
    MetricType,
    OutcomeMetricSpec,
    PopulationClassification,
    RegistryVersion,
    RequestQuestionReference,
    SecondaryConstraintSpec,
    generate_metric_spec_id,
    load_registry,
    save_registry,
    serialize_registry,
)
from metric_registry.models import (  # noqa: E402
    CSVFieldReference,
    DerivationRuleReference,
    EvidenceSourceSelector,
    MeasurementDefinitionRequirements,
    MeasurementWindow,
    MetricConstraint,
    NullHandling,
    SettlementRequirements,
    SQLiteRecordReference,
    ZeroHandling,
)
from metric_registry.registry import (  # noqa: E402
    ImmutableRegistryVersionError,
    RegistryLoadError,
)
from metric_registry.source_validation import (  # noqa: E402
    SourceReferenceValidationError,
    validate_registry_sources,
    validate_evidence_selector,
    validate_source_reference,
)


def _base(
    *,
    role: str,
    metric_type: str,
    campaign_id: str | None,
    definition_key: str,
    formula_provenance: str | None,
    population: str,
    readiness: str,
    source_references: list[dict],
    unresolved_questions: list[str] | None = None,
    **role_fields,
) -> dict:
    raw = {
        "metric_role": role,
        "metric_type": metric_type,
        "campaign_id": campaign_id,
        "metric_definition_key": definition_key,
        "formula_provenance": formula_provenance,
        "population_classification": population,
        "execution_readiness": readiness,
        "source_references": source_references,
        "unresolved_questions": unresolved_questions or [],
        "registry_version": "1.0.0",
        "specification_version": "1.0.0",
        "formula_expression": None,
        "formula_reference": None,
        "unit": None,
        "optimization_direction": "unresolved",
        "aggregation_method": "unresolved",
        "aggregation_grain": None,
        "deduplication_key": None,
        "eligible_evidence_sources": [],
        "measurement_definition_requirements": {
            "required": False,
            "accepted_definition_keys": [],
            "missing_behavior": "not_applicable",
        },
        "attribution_requirements": None,
        "measurement_window": {"kind": "unresolved"},
        "settlement_requirements": {
            "required": False,
            "null_behavior": "not_applicable",
        },
        "financial_adjustments": [],
        "null_handling": {},
        "zero_handling": {},
        "comparability_requirements": {},
        "constraints": [],
        "approval_references": [],
    }
    raw.update(role_fields)
    if role == "financial_parameter":
        raw.setdefault("effective_from", None)
        raw.setdefault("effective_to", None)
    raw["metric_spec_id"] = generate_metric_spec_id(raw)
    return raw


def _contract_ref(section: str = "Formula provenance threshold by family") -> dict:
    return {
        "source_kind": "contract_document",
        "path": "phase2c_design/metric_family_contracts.md",
        "section": section,
    }


def _primary(
    *,
    metric_type="count",
    campaign_id="campaign_test",
    objective="max_confirmed_outcomes",
    success_event="eligible_event",
    definition_key="test_primary",
    provenance="source_explicit",
    population="source_explicit",
    readiness="requires_source_linkage",
    formula_expression="count eligible event records",
    unresolved=None,
    **overrides,
) -> dict:
    fields = {
        "objective": objective,
        "success_event": success_event,
        "formula_expression": formula_expression,
        "unit": "events",
        "optimization_direction": "maximize",
        "aggregation_method": "sum_disjoint",
        "aggregation_grain": "delivery",
    }
    fields.update(overrides)
    return _base(
        role="primary",
        metric_type=metric_type,
        campaign_id=campaign_id,
        definition_key=definition_key,
        formula_provenance=provenance,
        population=population,
        readiness=readiness,
        source_references=[_contract_ref()],
        unresolved_questions=(
            ["Definition linkage remains unverified."] if unresolved is None else unresolved
        ),
        **fields,
    )


def _question_rows() -> dict[str, dict[str, str]]:
    with (ROOT / "dataset/marketing_requests.csv").open(encoding="utf-8-sig", newline="") as stream:
        return {row["case_id"]: row for row in csv.DictReader(stream)}


def _sample_registry_dicts() -> list[dict]:
    cadbury_quote = (
        "Cost per confirmed free-gift claim. Divide paid ad spend by confirmed free-gift claims "
        "in the same assigned poster areas and reporting dates. When a group has zero confirmed "
        "claims, report its spend and zero claims and leave the ratio blank."
    )
    cadbury_brief = {
        "source_kind": "campaign_brief",
        "path": "dataset/campaign_briefs/cadbury.md",
        "section": "Success criteria",
        "quote": cadbury_quote,
    }
    outcome_ref = {
        "source_kind": "sqlite_record",
        "database_path": "dataset/outcome_reports.sqlite",
        "table": "outcome_reports",
        "record_key": [{"field": "report_id", "value": "outcome-report_130"}],
        "report_id": "outcome-report_130",
    }
    cadbury_primary = _base(
        role="primary",
        metric_type="cost_per_outcome",
        campaign_id="campaign_04",
        definition_key="cadbury_cost_per_confirmed_free_gift_claim",
        formula_provenance="source_explicit",
        population="source_explicit",
        readiness="requires_source_linkage",
        source_references=[cadbury_brief, outcome_ref],
        objective="cost_per_outcome",
        success_event="confirmed_eligible_gift_claim",
        formula_expression="paid ad spend / confirmed free-gift claims",
        numerator_definition="Paid ad spend in the assigned poster areas and reporting dates.",
        denominator_definition="Confirmed eligible free-gift claims for the same areas and dates.",
        unit="USD/confirmed_claim",
        optimization_direction="minimize",
        aggregation_method="cost_over_outcome",
        aggregation_grain="assigned_poster_area_and_reporting_dates",
        eligible_evidence_sources=[
            {"database_path": "dataset/delivery_report.sqlite", "table": "delivery_report", "fields": ["delivery_id", "scope_id", "spend_usd"], "required_filters": ["campaign_04 eligible scope", "delivery_date <= as_of"]},
            {"database_path": "dataset/outcome_reports.sqlite", "table": "outcome_reports", "fields": ["report_id", "delivery_id", "event", "stage", "count", "measurement_definition", "reported_on", "settles_on"], "required_filters": ["event=confirmed_eligible_gift_claim", "stage=outcome"]},
        ],
        measurement_definition_requirements={"required": True, "accepted_definition_keys": [], "missing_behavior": "block_confirmed"},
        measurement_window={"kind": "unresolved"},
        settlement_requirements={"required": True, "authoritative_field": "settles_on", "completion_rule": "Settlement date must be present and at or before as_of.", "null_behavior": "unknown"},
        unresolved_questions=["Outcome source linkage, measurement definitions, and settlement are incomplete."],
    )

    rows = _question_rows()
    request = rows["case_380"]
    question_quote = (
        "Divide audited QR sessions initiated at signed Greater London campaign posters by all audited "
        "QR sessions attributed to the ad, including sessions that never submitted a claim."
    )
    span_start = request["question"].index(question_quote)
    question_ref = {
        "source_kind": "request_question",
        "path": "dataset/marketing_requests.csv",
        "case_id": "case_380",
        "field_name": "question",
        "span_start": span_start,
        "span_end": span_start + len(question_quote),
        "quote": question_quote,
    }
    secondary_fields = [
        {"source_kind": "csv_field", "path": "dataset/marketing_requests.csv", "row_key_field": "case_id", "row_key": "case_380", "field_name": name, "expected_value": request[name]}
        for name in ("secondary_metric", "secondary_operator", "secondary_limit_pct")
    ]
    secondary_report = {
        "source_kind": "sqlite_record",
        "database_path": "dataset/secondary_reports.sqlite",
        "table": "secondary_reports",
        "record_key": [{"field": "report_id", "value": "secondary-report_2511"}],
        "report_id": "secondary-report_2511",
    }
    secondary = _base(
        role="secondary_constraint",
        metric_type="ratio",
        campaign_id="campaign_04",
        definition_key="case_380_approved_poster_share_of_qr_entries",
        formula_provenance="source_explicit",
        population="source_explicit",
        readiness="requires_source_linkage",
        source_references=[question_ref, *secondary_fields, secondary_report],
        secondary_metric="approved_poster_share_of_qr_entries",
        formula_expression="audited sessions initiated at signed Greater London campaign posters / all audited QR sessions attributed to the ad",
        numerator_definition="Audited QR sessions initiated at signed Greater London campaign posters.",
        denominator_definition="All audited QR sessions attributed to the ad, including sessions with no claim.",
        unit="percent",
        optimization_direction="constraint_only",
        aggregation_method="ratio_of_sums",
        aggregation_grain="campaign_ad_audit_window",
        eligible_evidence_sources=[
            {"database_path": "dataset/secondary_reports.sqlite", "table": "secondary_reports", "fields": ["report_id", "delivery_id", "metric", "numerator", "denominator", "window_days", "reported_on", "settles_on"], "required_filters": ["metric=approved_poster_share_of_qr_entries"]},
        ],
        measurement_definition_requirements={"required": True, "accepted_definition_keys": [], "missing_behavior": "block_confirmed"},
        measurement_window={"kind": "unresolved"},
        settlement_requirements={"required": True, "authoritative_field": "settles_on", "completion_rule": "Settlement date must be present and at or before as_of; window_days alone does not establish completion.", "null_behavior": "unknown"},
        constraints=[{
            "name": "case_380_request_minimum",
            "operator": ">=",
            "limit": request["secondary_limit_pct"],
            "unit": "percent",
            "source_references": [question_ref, *secondary_fields[1:]],
        }],
        unresolved_questions=["The audit window, evidence population and settlement linkage remain unresolved."],
    )

    amazon = _base(
        role="primary",
        metric_type="cost_per_outcome",
        campaign_id="campaign_18",
        definition_key="amazon_cost_per_fulfilled_first_grocery_order",
        formula_provenance="unresolved",
        population="derived_under_contract_candidate",
        readiness="requires_contract_approval",
        source_references=[
            {"source_kind": "campaign_brief", "path": "dataset/campaign_briefs/amazon.md", "section": "Success criteria", "quote": "Cost per fulfilled first grocery order."},
            {"source_kind": "sqlite_record", "database_path": "dataset/outcome_reports.sqlite", "table": "outcome_reports", "record_key": [{"field": "report_id", "value": "outcome-report_1318"}], "report_id": "outcome-report_1318"},
            _contract_ref(),
        ],
        objective="cost_per_outcome",
        success_event="fulfilled_eligible_first_grocery_order",
        formula_expression=None,
        numerator_definition=None,
        denominator_definition=None,
        unit="USD/order",
        optimization_direction="minimize",
        aggregation_method="unresolved",
        unresolved_questions=["Spend pooling, exact qualifying reports, deduplication, and settlement rules need an approved derivation."],
    )

    unresolved_net = _base(
        role="primary",
        metric_type="net_contribution",
        campaign_id="campaign_11",
        definition_key="barnes_noble_net_contribution_fulfilled_playset_orders",
        formula_provenance="unresolved",
        population="unresolved",
        readiness="blocked",
        source_references=[
            {"source_kind": "campaign_brief", "path": "dataset/campaign_briefs/barnes-and-noble.md", "section": "Success criteria"},
            _contract_ref("Family-specific exceptions"),
        ],
        objective="net_value",
        success_event="retained_eligible_playset_order",
        formula_expression=None,
        unit=None,
        optimization_direction="unresolved",
        unresolved_questions=["Signed contribution terms, adjustment inclusions, and effective basis are not defined."],
    )

    diagnostic = _base(
        role="diagnostic",
        metric_type="funnel_engagement",
        campaign_id="campaign_03",
        definition_key="starbucks_video_segment_cta_clicks",
        formula_provenance="unresolved",
        population="diagnostic_only",
        readiness="blocked",
        source_references=[
            {"source_kind": "sqlite_record", "database_path": "dataset/video_segment_metrics.sqlite", "table": "video_segment_metrics", "record_key": [{"field": "segment_report_id", "value": "video-segment_01"}]},
            _contract_ref(),
        ],
        diagnostic_source="video_segment_metrics.cta_clicks",
        is_objective=False,
        formula_expression=None,
        unit="clicks",
        optimization_direction="none",
        comparability_requirements={"dimensions": ["segment boundaries", "delivery", "reported_on"], "causal_claim_allowed": False, "caveat": "Segment CTA clicks do not establish a settled qualifying outcome or an aligned comparison window."},
        unresolved_questions=["No metric-specific completion or comparison contract is available for this diagnostic."],
    )

    budget = _base(
        role="financial_parameter",
        metric_type="financial_parameter",
        campaign_id="campaign_23",
        definition_key="request_budget_case_642",
        formula_provenance=None,
        population="not_applicable",
        readiness="blocked",
        source_references=[{"source_kind": "csv_field", "path": "dataset/marketing_requests.csv", "row_key_field": "case_id", "row_key": "case_642", "field_name": "budget_usd", "expected_value": "140"}],
        objective=None,
        success_event=None,
        secondary_metric=None,
        formula_expression=None,
        formula_reference=None,
        unit=None,
        optimization_direction="none",
        aggregation_method="no_aggregation",
        aggregation_grain=None,
        eligible_evidence_sources=[],
        measurement_window={"kind": "not_applicable"},
        settlement_requirements={"required": False, "null_behavior": "not_applicable"},
        unresolved_questions=["This request budget parameter constrains future allocation and is not a metric result."],
        parameter_id="request_budget_case_642",
        parameter_scope="request",
        case_id="case_642",
        parameter_kind="request_budget",
        amount="140",
        currency="USD",
        unit_basis="USD/request",
        target="case_642 request budget",
    )

    experiment = _base(
        role="experiment_endpoint",
        metric_type="cost_per_outcome",
        campaign_id="campaign_04",
        definition_key="cadbury_ab_test_41_arm_01_cost_per_claim_endpoint",
        formula_provenance="source_explicit",
        population="source_explicit",
        readiness="requires_source_linkage",
        source_references=[
            {"source_kind": "sqlite_record", "database_path": "dataset/ab_tests.sqlite", "table": "ab_tests", "record_key": [
                {"field": "comparison_id", "value": "ab-test_41"},
                {"field": "arm_id", "value": "arm_01"},
                {"field": "delivery_id", "value": "delivery_543"},
            ]},
            cadbury_brief,
        ],
        objective="cost_per_outcome",
        success_event="confirmed_eligible_gift_claim",
        formula_expression="paid ad spend / confirmed free-gift claims",
        numerator_definition="Paid ad spend in the assigned poster areas and reporting dates.",
        denominator_definition="Confirmed eligible free-gift claims for the same areas and dates.",
        unit="USD/confirmed_claim",
        optimization_direction="minimize",
        aggregation_method="cost_over_outcome",
        aggregation_grain="experiment_arm",
        measurement_window={"kind": "unresolved"},
        settlement_requirements={"required": True, "authoritative_field": "settles_on", "completion_rule": "Linked endpoint outcome must settle by as_of.", "null_behavior": "unknown"},
        unresolved_questions=["The design row is not evidence that the linked endpoint has completed or settled."],
        endpoint_metric_spec_id=cadbury_primary["metric_spec_id"],
        comparison_id="ab-test_41",
        arm_id="arm_01",
        delivery_id="delivery_543",
        assignment_method="assignment_method field in the cited A/B record",
        changed_elements=("changed_element field in the cited A/B record",),
        held_fixed=("held_fixed field in the cited A/B record",),
    )

    return [cadbury_primary, secondary, amazon, unresolved_net, diagnostic, budget, experiment]


def sample_registry() -> MetricRegistry:
    return MetricRegistry.model_validate({
        "version": {"schema_version": "1.0.0", "registry_version": "1.0.0", "released": False},
        "specifications": _sample_registry_dicts(),
    })


def _registry_with(specs: list[dict], *, schema_version="1.0.0", registry_version="1.0.0", released=False) -> MetricRegistry:
    return MetricRegistry.model_validate({
        "version": {"schema_version": schema_version, "registry_version": registry_version, "released": released},
        "specifications": specs,
    })


def test_fixtures_cover_all_seven_required_specification_roles():
    registry = sample_registry()
    assert len(registry.specifications) == 7
    assert [type(spec) for spec in registry.specifications] == [
        OutcomeMetricSpec,
        SecondaryConstraintSpec,
        OutcomeMetricSpec,
        OutcomeMetricSpec,
        DiagnosticMetricSpec,
        FinancialParameterSpec,
        ExperimentMetricSpec,
    ]
    assert sum(spec.execution_readiness == ExecutionReadiness.APPROVED_FOR_CALCULATION for spec in registry.specifications) == 0
    validate_registry_sources(registry, ROOT)


def test_valid_primary_secondary_diagnostic_financial_and_experiment_models():
    specs = sample_registry().specifications
    assert isinstance(specs[0], OutcomeMetricSpec)
    assert isinstance(specs[1], SecondaryConstraintSpec)
    assert isinstance(specs[4], DiagnosticMetricSpec)
    assert isinstance(specs[5], FinancialParameterSpec)
    assert isinstance(specs[6], ExperimentMetricSpec)
    assert specs[5].amount == Decimal("140")
    assert specs[6].endpoint_metric_spec_id == specs[0].metric_spec_id


def test_missing_role_fields_and_role_type_mismatch_are_rejected():
    raw = _primary()
    raw.pop("success_event")
    with pytest.raises(ValidationError):
        OutcomeMetricSpec.model_validate(raw)

    raw = _primary()
    raw["metric_role"] = "secondary_constraint"
    with pytest.raises(ValidationError):
        _registry_with([raw])

    raw = _primary(metric_type="financial_parameter", aggregation_method="no_aggregation")
    with pytest.raises(ValidationError, match="financial_parameter metric type"):
        OutcomeMetricSpec.model_validate(raw)

    with pytest.raises(ValidationError, match="role-specific MetricSpec variant"):
        MetricSpec.model_validate(_primary())


def test_invalid_provenance_and_readiness_combinations_are_rejected():
    raw = _primary(provenance="unresolved", formula_expression="count records")
    raw["metric_spec_id"] = generate_metric_spec_id(raw)
    with pytest.raises(ValidationError, match="unresolved formula"):
        OutcomeMetricSpec.model_validate(raw)

    raw = _primary(
        provenance="unresolved",
        population="derived_under_contract_candidate",
        readiness="requires_contract_approval",
        formula_expression=None,
    )
    raw["metric_spec_id"] = generate_metric_spec_id(raw)
    candidate = OutcomeMetricSpec.model_validate(raw)
    assert candidate.formula_provenance is FormulaProvenance.UNRESOLVED
    assert candidate.execution_readiness is ExecutionReadiness.REQUIRES_CONTRACT_APPROVAL

    raw = _primary(provenance="derived_under_contract")
    raw["approval_references"] = []
    raw["metric_spec_id"] = generate_metric_spec_id(raw)
    with pytest.raises(ValidationError, match="versioned approved derivation"):
        OutcomeMetricSpec.model_validate(raw)


def test_source_explicit_blocked_is_distinct_from_approved():
    raw = _primary(readiness="requires_source_linkage")
    spec = OutcomeMetricSpec.model_validate(raw)
    assert spec.formula_provenance is FormulaProvenance.SOURCE_EXPLICIT
    assert spec.execution_readiness is ExecutionReadiness.REQUIRES_SOURCE_LINKAGE

    raw = _primary(readiness="approved_for_calculation", unresolved=[])
    raw["approval_references"] = [_contract_ref()]
    raw["measurement_window"] = {"kind": "anchored_interval", "start_anchor": "delivery_date", "end_anchor": "settles_on", "completion_rule": "settled by as_of"}
    raw["measurement_definition_requirements"] = {"required": True, "accepted_definition_keys": ["final"], "missing_behavior": "block_confirmed"}
    raw["settlement_requirements"] = {"required": True, "authoritative_field": "settles_on", "completion_rule": "settled by as_of", "null_behavior": "unknown"}
    raw["attribution_requirements"] = {"required": True, "model": "request-defined", "window": "request-defined"}
    raw["eligible_evidence_sources"] = [{"database_path": "dataset/outcome_reports.sqlite", "table": "outcome_reports", "fields": ["report_id", "event", "stage", "count"], "required_filters": ["exact event"]}]
    raw["deduplication_key"] = ["order_id"]
    raw["unit"] = "events"
    raw["aggregation_method"] = "sum_disjoint"
    raw["metric_spec_id"] = generate_metric_spec_id(raw)
    approved = OutcomeMetricSpec.model_validate(raw)
    assert approved.execution_readiness is ExecutionReadiness.APPROVED_FOR_CALCULATION


def test_source_explicit_ratio_needs_formula_components():
    raw = _primary(metric_type="ratio", formula_expression="numerator / denominator", aggregation_method="ratio_of_sums")
    raw["numerator_definition"] = "eligible numerator"
    raw["denominator_definition"] = None
    raw["metric_spec_id"] = generate_metric_spec_id(raw)
    with pytest.raises(ValidationError, match="numerator and denominator"):
        OutcomeMetricSpec.model_validate(raw)


def test_approved_specifications_fail_closed_when_any_required_gate_is_missing():
    raw = _primary(readiness="approved_for_calculation", unresolved=[])
    raw["approval_references"] = [_contract_ref()]
    raw["measurement_window"] = {"kind": "anchored_interval", "start_anchor": "delivery_date", "end_anchor": "settles_on", "completion_rule": "settled by as_of"}
    raw["eligible_evidence_sources"] = [{"database_path": "dataset/outcome_reports.sqlite", "table": "outcome_reports", "fields": ["report_id", "event", "stage", "count"]}]
    raw["measurement_definition_requirements"] = {"required": True, "accepted_definition_keys": ["final"], "missing_behavior": "block_confirmed"}
    raw["attribution_requirements"] = {"required": True, "model": "request-defined", "window": "request-defined"}
    raw["settlement_requirements"] = {"required": True, "authoritative_field": "settles_on", "completion_rule": "settled by as_of", "null_behavior": "unknown"}
    raw["deduplication_key"] = ["order_id"]
    raw["metric_spec_id"] = generate_metric_spec_id(raw)
    valid = OutcomeMetricSpec.model_validate(raw)
    assert valid.execution_readiness is ExecutionReadiness.APPROVED_FOR_CALCULATION

    raw["measurement_window"] = {"kind": "unresolved"}
    raw["metric_spec_id"] = generate_metric_spec_id(raw)
    with pytest.raises(ValidationError, match="resolved measurement window"):
        OutcomeMetricSpec.model_validate(raw)


def test_every_metric_requires_traceable_source_references():
    raw = _primary()
    raw["source_references"] = []
    with pytest.raises(ValidationError):
        OutcomeMetricSpec.model_validate(raw)


def test_diagnostic_cannot_be_promoted_without_a_request_reference_or_caveat():
    base = _base(
        role="diagnostic",
        metric_type="funnel_engagement",
        campaign_id="campaign_test",
        definition_key="diagnostic_test",
        formula_provenance="unresolved",
        population="diagnostic_only",
        readiness="blocked",
        source_references=[_contract_ref()],
        diagnostic_source="delivery_report.clicks",
        unresolved_questions=["Window unresolved."],
    )
    with pytest.raises(ValidationError, match="comparability caveat"):
        DiagnosticMetricSpec.model_validate(base)


def test_financial_parameter_is_not_a_metric_result_or_campaign_override():
    budget = sample_registry().specifications[5]
    assert isinstance(budget, FinancialParameterSpec)
    assert budget.parameter_scope == "request"
    assert budget.case_id == "case_642"
    assert budget.metric_type is MetricType.FINANCIAL_PARAMETER
    assert budget.formula_provenance is None
    with pytest.raises(ValidationError, match="not executable metric results"):
        invalid = budget.model_dump(mode="json")
        invalid["execution_readiness"] = "approved_for_calculation"
        invalid["unresolved_questions"] = []
        FinancialParameterSpec.model_validate(invalid)


def test_experiment_endpoint_must_resolve_to_matching_metric_identity():
    specs = [copy.deepcopy(item) for item in _sample_registry_dicts()]
    specs[-1]["endpoint_metric_spec_id"] = "missing-endpoint"
    specs[-1]["metric_spec_id"] = generate_metric_spec_id(specs[-1])
    with pytest.raises(ValidationError, match="references missing metric spec"):
        _registry_with(specs)


def test_registry_duplicate_ids_rejected():
    specs = _sample_registry_dicts()
    duplicate = copy.deepcopy(specs[0])
    specs.append(duplicate)
    with pytest.raises(ValidationError, match="duplicate metric_spec_id"):
        _registry_with(specs)


def test_stable_ids_are_structured_role_specific_and_versioned():
    first = _primary(definition_key="ab_c")
    same = _primary(definition_key="ab_c")
    different = _primary(definition_key="a_bc")
    assert first["metric_spec_id"] == same["metric_spec_id"]
    assert first["metric_spec_id"] != different["metric_spec_id"]

    secondary = _base(
        role="secondary_constraint",
        metric_type="ratio",
        campaign_id="campaign_test",
        definition_key="test_secondary",
        formula_provenance="source_explicit",
        population="source_explicit",
        readiness="requires_source_linkage",
        source_references=[_contract_ref()],
        secondary_metric="eligibility_rate",
        formula_expression="eligible / audited",
        numerator_definition="eligible",
        denominator_definition="audited",
        constraints=[{"name": "limit", "operator": ">=", "limit": "80", "unit": "percent", "source_references": [_contract_ref()]}],
        unresolved_questions=["Window unresolved."],
    )
    assert first["metric_spec_id"] != secondary["metric_spec_id"]
    versioned = _primary(definition_key="ab_c", specification_version="1.0.1")
    assert first["metric_spec_id"] != versioned["metric_spec_id"]

    financial = _sample_registry_dicts()[5]
    campaign_parameter = copy.deepcopy(financial)
    campaign_parameter.update({
        "parameter_scope": "campaign",
        "case_id": None,
        "parameter_id": "campaign_budget_default",
        "target": "campaign_23 default budget",
        "metric_definition_key": "campaign_budget_default",
    })
    campaign_parameter["metric_spec_id"] = generate_metric_spec_id(campaign_parameter)
    assert campaign_parameter["metric_spec_id"] != financial["metric_spec_id"]
    assert isinstance(FinancialParameterSpec.model_validate(campaign_parameter), FinancialParameterSpec)


def test_request_quote_span_csv_and_sqlite_references_are_verified_read_only():
    registry = sample_registry()
    validate_registry_sources(registry, ROOT)
    secondary = registry.specifications[1]
    question_ref = next(ref for ref in secondary.source_references if isinstance(ref, RequestQuestionReference))
    assert question_ref.case_id == "case_380"
    assert question_ref.span_end - question_ref.span_start == len(question_ref.quote)
    sqlite_ref = next(ref for ref in secondary.source_references if isinstance(ref, SQLiteRecordReference))
    assert sqlite_ref.report_id == "secondary-report_2511"
    assert sqlite_ref.record_key[0].value == sqlite_ref.report_id

    bad_quote = question_ref.model_copy(update={"quote": question_ref.quote[:-1] + "?"})
    with pytest.raises(SourceReferenceValidationError, match="question span"):
        validate_source_reference(bad_quote, ROOT)


def test_missing_source_rows_and_unsafe_paths_fail_closed():
    missing = SQLiteRecordReference.model_validate({
        "source_kind": "sqlite_record",
        "database_path": "dataset/secondary_reports.sqlite",
        "table": "secondary_reports",
        "record_key": [{"field": "report_id", "value": "missing-report"}],
        "report_id": "missing-report",
    })
    with pytest.raises(SourceReferenceValidationError, match="record not found"):
        validate_source_reference(missing, ROOT)

    escaping = CampaignBriefReference.model_validate({
        "source_kind": "campaign_brief", "path": "../secret.md", "section": "Success criteria"
    })
    with pytest.raises(SourceReferenceValidationError, match="remain inside"):
        validate_source_reference(escaping, ROOT)


def test_evidence_table_and_field_selectors_are_checked_against_sqlite_schema():
    valid = EvidenceSourceSelector.model_validate({
        "database_path": "dataset/outcome_reports.sqlite",
        "table": "outcome_reports",
        "fields": ["report_id", "event", "stage", "count", "settles_on"],
    })
    validate_evidence_selector(valid, ROOT)
    invalid = valid.model_copy(update={"fields": (*valid.fields, "imaginary_field")})
    with pytest.raises(SourceReferenceValidationError, match="fields missing"):
        validate_evidence_selector(invalid, ROOT)

    missing_table = valid.model_copy(update={"table": "unknown_table"})
    with pytest.raises(SourceReferenceValidationError, match="table does not exist"):
        validate_evidence_selector(missing_table, ROOT)


def test_derivation_references_require_versioned_approval_documents():
    ref = DerivationRuleReference.model_validate({
        "source_kind": "derivation_rule",
        "rule_id": "candidate-amazon-cost-per-order",
        "version": "1.0.0",
        "approved": False,
        "approval_reference": _contract_ref(),
    })
    assert ref.version == "1.0.0"
    with pytest.raises(ValidationError):
        DerivationRuleReference.model_validate({
            "source_kind": "derivation_rule", "rule_id": "candidate", "version": "v1", "approved": False,
            "approval_reference": _contract_ref(),
        })


def test_registry_load_serialization_and_unknown_field_policy_are_deterministic(tmp_path):
    registry = sample_registry()
    first = serialize_registry(registry)
    second = serialize_registry(_registry_with(list(reversed(_sample_registry_dicts()))))
    assert first == second
    path = save_registry(registry, tmp_path)
    loaded = load_registry(path, project_root=ROOT)
    assert serialize_registry(loaded) == first
    assert load_registry(path, project_root=ROOT) == loaded

    document = json.loads(first)
    document["unexpected"] = "reject"
    path.write_text(json.dumps(document), encoding="utf-8")
    with pytest.raises(RegistryLoadError, match="validation failed"):
        load_registry(path, validate_sources=False)


def test_invalid_and_unsupported_versions_and_bad_files_fail_clearly(tmp_path):
    with pytest.raises(ValidationError):
        RegistryVersion.model_validate({"schema_version": "v1", "registry_version": "1.0.0", "released": False})

    path = tmp_path / "unsupported.json"
    registry = _registry_with(_sample_registry_dicts(), schema_version="2.0.0")
    path.write_text(serialize_registry(registry), encoding="utf-8")
    with pytest.raises(RegistryLoadError, match="unsupported metric registry schema_version"):
        load_registry(path, validate_sources=False)

    with pytest.raises(RegistryLoadError, match="cannot read metric registry"):
        load_registry(tmp_path / "missing.json", validate_sources=False)
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(RegistryLoadError, match="invalid JSON"):
        load_registry(path, validate_sources=False)


def test_released_versions_are_immutable(tmp_path):
    released = _registry_with(_sample_registry_dicts(), released=True)
    path = save_registry(released, tmp_path)
    assert load_registry(path, validate_sources=False).version.released is True

    changed = copy.deepcopy(_sample_registry_dicts())
    changed[0]["unit"] = "different-unit"
    changed_registry = _registry_with(changed, released=True)
    with pytest.raises(ImmutableRegistryVersionError, match="immutable"):
        save_registry(changed_registry, tmp_path)


def test_loader_treats_formula_text_as_data_and_does_not_generate_scored_output():
    path = ROOT / "code/metric_registry/fixtures/registry-v1.0.0.json"
    registry = load_registry(path, project_root=ROOT)
    fixture_ids = [spec["metric_spec_id"] for spec in json.loads(path.read_text(encoding="utf-8"))["specifications"]]
    before_output = (ROOT / "output.csv").read_bytes() if (ROOT / "output.csv").exists() else None
    # The stored expression remains inert text; loading never evaluates it.
    changed = _sample_registry_dicts()
    changed[0]["formula_expression"] = "1 / denominator"
    changed[0]["metric_spec_id"] = generate_metric_spec_id(changed[0])
    candidate = _registry_with(changed)
    payload = serialize_registry(candidate)
    assert "1 / denominator" in payload
    reloaded = load_registry(path, project_root=ROOT)
    assert serialize_registry(reloaded) == serialize_registry(registry)
    assert [spec.metric_spec_id for spec in reloaded.specifications] == fixture_ids
    after_output = (ROOT / "output.csv").read_bytes() if (ROOT / "output.csv").exists() else None
    assert after_output == before_output


def test_reference_validation_does_not_modify_challenge_databases():
    paths = [ROOT / "dataset" / name for name in (
        "outcome_reports.sqlite", "secondary_reports.sqlite", "delivery_report.sqlite", "ab_tests.sqlite", "video_segment_metrics.sqlite"
    )]
    before = {path: hashlib.sha256(path.read_bytes()).hexdigest() for path in paths}
    validate_registry_sources(sample_registry(), ROOT)
    after = {path: hashlib.sha256(path.read_bytes()).hexdigest() for path in paths}
    assert after == before
