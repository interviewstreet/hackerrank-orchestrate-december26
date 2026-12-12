from __future__ import annotations

import copy
import csv
import hashlib
import json
import os
import sqlite3
import sys
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from pydantic import ValidationError

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "code"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from metric_registry import (  # noqa: E402
    DiagnosticMetricSpec,
    ExecutionReadiness,
    ExperimentMetricSpec,
    FinancialParameterSpec,
    MetricRegistry,
    OutcomeMetricSpec,
    SecondaryConstraintSpec,
    generate_metric_spec_id,
    load_registry,
    save_registry,
    serialize_registry,
)
from metric_registry.models import (  # noqa: E402
    CampaignBriefReference,
    MetricType,
    MeasurementWindow,
    RequestQuestionReference,
    SettlementRequirements,
    SQLiteRecordReference,
)
from metric_registry.registry import (  # noqa: E402
    ImmutableRegistryVersionError,
    RegistryLoadError,
)
from metric_registry.source_validation import (  # noqa: E402
    SourceReferenceValidationError,
    validate_registry_sources,
    validate_source_reference,
)
from test_metric_registry import (  # noqa: E402
    _contract_ref,
    _registry_with,
    _sample_registry_dicts,
)


def _re_id(spec: dict) -> dict:
    spec["metric_spec_id"] = generate_metric_spec_id(spec)
    return spec


def _approved_primary(raw: dict, **overrides) -> dict:
    spec = copy.deepcopy(raw)
    spec.update({
        "execution_readiness": "approved_for_calculation",
        "unresolved_questions": [],
        "approval_references": [_contract_ref()],
        "unit": "USD/order",
        "optimization_direction": "minimize",
        "aggregation_method": "cost_over_outcome",
        "aggregation_grain": "eligible_delivery",
        "deduplication_key": ["order_id"],
        "measurement_definition_requirements": {
            "required": True,
            "accepted_definition_keys": ["final"],
            "missing_behavior": "block_confirmed",
        },
        "attribution_requirements": {"required": True, "model": "request-defined", "window": "request-defined"},
        "measurement_window": {
            "kind": "anchored_interval",
            "start_anchor": "delivery_date",
            "end_anchor": "settles_on",
            "completion_rule": "window and settlement complete by as_of",
        },
        "settlement_requirements": {
            "required": True,
            "authoritative_field": "settles_on",
            "completion_rule": "settled by as_of",
            "null_behavior": "unknown",
        },
        "eligible_evidence_sources": [{
            "database_path": "dataset/outcome_reports.sqlite",
            "table": "outcome_reports",
            "fields": ["report_id", "delivery_id", "event", "stage", "count", "reported_on", "settles_on"],
            "required_filters": ["exact event and stage"],
        }],
    })
    spec.update(overrides)
    return _re_id(spec)


def _approved_secondary(raw: dict, **overrides) -> dict:
    spec = copy.deepcopy(raw)
    spec.update({
        "execution_readiness": "approved_for_calculation",
        "unresolved_questions": [],
        "approval_references": [_contract_ref()],
        "unit": "percent",
        "optimization_direction": "constraint_only",
        "aggregation_method": "ratio_of_sums",
        "aggregation_grain": "campaign_ad_audit_window",
        "deduplication_key": ["audit_session_id"],
        "measurement_definition_requirements": {
            "required": False,
            "accepted_definition_keys": [],
            "missing_behavior": "not_applicable",
        },
        "attribution_requirements": {"required": False},
        "measurement_window": {
            "kind": "anchored_interval",
            "start_anchor": "audit_start",
            "end_anchor": "audit_end",
            "completion_rule": "full audit interval available",
        },
        "settlement_requirements": {
            "required": True,
            "authoritative_field": "settles_on",
            "completion_rule": "settled by as_of",
            "null_behavior": "unknown",
        },
        "eligible_evidence_sources": [{
            "database_path": "dataset/secondary_reports.sqlite",
            "table": "secondary_reports",
            "fields": ["report_id", "delivery_id", "metric", "numerator", "denominator", "reported_on", "settles_on"],
            "required_filters": ["exact metric and cohort"],
        }],
    })
    spec.update(overrides)
    return _re_id(spec)


def _approved_experiment(raw: dict, **overrides) -> dict:
    spec = copy.deepcopy(raw)
    spec.update({
        "execution_readiness": "approved_for_calculation",
        "unresolved_questions": [],
        "approval_references": [_contract_ref()],
        "unit": "USD/confirmed_claim",
        "aggregation_method": "cost_over_outcome",
        "aggregation_grain": "experiment_arm",
        "measurement_definition_requirements": {
            "required": True,
            "accepted_definition_keys": ["final"],
            "missing_behavior": "block_confirmed",
        },
        "attribution_requirements": {"required": True, "model": "request-defined", "window": "request-defined"},
        "measurement_window": {
            "kind": "anchored_interval",
            "start_anchor": "assignment_date",
            "end_anchor": "settles_on",
            "completion_rule": "endpoint complete by as_of",
        },
        "settlement_requirements": {
            "required": True,
            "authoritative_field": "settles_on",
            "completion_rule": "endpoint settled by as_of",
            "null_behavior": "unknown",
        },
        "eligible_evidence_sources": [{
            "database_path": "dataset/outcome_reports.sqlite",
            "table": "outcome_reports",
            "fields": ["report_id", "delivery_id", "event", "stage", "count", "reported_on", "settles_on"],
            "required_filters": ["linked endpoint"],
        }],
    })
    spec.update(overrides)
    return _re_id(spec)


def test_approved_net_contribution_requires_structured_formula_components():
    raw = _sample_registry_dicts()[0]
    approved = _approved_primary(
        raw,
        metric_type="net_contribution",
        formula_expression="value - adjustments",
        numerator_definition=None,
        denominator_definition=None,
        aggregation_method="sum_disjoint",
        financial_adjustments=[],
    )
    with pytest.raises(ValidationError, match="net_contribution needs"):
        OutcomeMetricSpec.model_validate(approved)

    net_units = _approved_primary(
        raw,
        metric_type="net_fulfilled_units",
        formula_expression="fulfilled units - returns",
        numerator_definition=None,
        denominator_definition=None,
        aggregation_method="sum_disjoint",
    )
    with pytest.raises(ValidationError, match="qualifying-unit numerator"):
        OutcomeMetricSpec.model_validate(net_units)


def test_custom_unresolved_family_cannot_be_approved():
    raw = _approved_primary(
        _sample_registry_dicts()[0],
        metric_type="custom_unresolved",
        formula_expression="numerator / denominator",
        numerator_definition="n",
        denominator_definition="d",
        aggregation_method="unresolved",
    )
    with pytest.raises(ValidationError, match="custom_unresolved cannot be approved"):
        OutcomeMetricSpec.model_validate(raw)


def test_secondary_approval_binds_operator_and_limit_to_the_same_request_row():
    raw = _approved_secondary(_sample_registry_dicts()[1])
    spec = SecondaryConstraintSpec.model_validate(raw)
    assert spec.execution_readiness is ExecutionReadiness.APPROVED_FOR_CALCULATION

    mismatched = copy.deepcopy(raw)
    mismatched["constraints"][0]["limit"] = "84"
    with pytest.raises(ValidationError, match="does not match its CSV source"):
        SecondaryConstraintSpec.model_validate(mismatched)

    mismatched = copy.deepcopy(raw)
    mismatched["constraints"][0]["operator"] = "<="
    with pytest.raises(ValidationError, match="does not match its CSV source"):
        SecondaryConstraintSpec.model_validate(mismatched)


def test_approved_secondary_requires_explicit_attribution_and_a_cohort_filter():
    raw = _approved_secondary(_sample_registry_dicts()[1], attribution_requirements=None)
    with pytest.raises(ValidationError, match="explicit attribution requirement"):
        SecondaryConstraintSpec.model_validate(raw)

    raw = _approved_secondary(_sample_registry_dicts()[1])
    raw["eligible_evidence_sources"][0]["required_filters"] = []
    with pytest.raises(ValidationError, match="cohort/evidence filters"):
        SecondaryConstraintSpec.model_validate(raw)


def test_diagnostic_promotion_requires_a_concrete_objective_and_request_reference():
    raw = copy.deepcopy(_sample_registry_dicts()[4])
    request_ref = _sample_registry_dicts()[1]["source_references"][0]
    raw.update({
        "is_objective": True,
        "promotion_reference": request_ref,
        "population_classification": "unresolved",
        "objective": None,
    })
    _re_id(raw)
    with pytest.raises(ValidationError, match="promoted diagnostic needs an objective"):
        DiagnosticMetricSpec.model_validate(raw)

    raw["objective"] = "max_confirmed_outcomes"
    _re_id(raw)
    promoted = DiagnosticMetricSpec.model_validate(raw)
    assert promoted.is_objective is True
    assert promoted.objective == "max_confirmed_outcomes"


def test_campaign_financial_parameters_cannot_carry_request_case_identity():
    raw = copy.deepcopy(_sample_registry_dicts()[5])
    raw["parameter_scope"] = "campaign"
    _re_id(raw)
    with pytest.raises(ValidationError, match="campaign-scoped parameter cannot carry case_id"):
        FinancialParameterSpec.model_validate(raw)


def test_experiment_arm_and_delivery_must_match_a_cited_ab_record():
    raw = copy.deepcopy(_sample_registry_dicts()[6])
    raw["arm_id"] = "arm_99"
    _re_id(raw)
    with pytest.raises(ValidationError, match="does not match a cited ab_tests row"):
        ExperimentMetricSpec.model_validate(raw)

    raw = copy.deepcopy(_sample_registry_dicts()[6])
    raw["delivery_id"] = "delivery_999"
    _re_id(raw)
    with pytest.raises(ValidationError, match="does not match a cited ab_tests row"):
        ExperimentMetricSpec.model_validate(raw)


def test_ready_experiment_cannot_outpace_a_blocked_endpoint():
    specs = _sample_registry_dicts()
    primary = specs[0]
    experiment = _approved_experiment(specs[6])
    with pytest.raises(ValidationError, match="while its endpoint is blocked"):
        _registry_with([primary, experiment])


def test_experiment_metric_registry_rejects_diagnostic_endpoints():
    specs = _sample_registry_dicts()
    diagnostic = copy.deepcopy(specs[4])
    diagnostic.update({
        "is_objective": True,
        "promotion_reference": specs[1]["source_references"][0],
        "population_classification": "source_explicit",
        "objective": "max_confirmed_outcomes",
        "success_event": "video_segment_cta_click",
    })
    _re_id(diagnostic)
    experiment = copy.deepcopy(specs[6])
    experiment.update({
        "endpoint_metric_spec_id": diagnostic["metric_spec_id"],
        "metric_type": diagnostic["metric_type"],
        "aggregation_method": "sum_disjoint",
        "objective": diagnostic["objective"],
        "success_event": diagnostic["success_event"],
    })
    _re_id(experiment)
    with pytest.raises(ValidationError, match="endpoint must reference an outcome or secondary specification"):
        _registry_with([diagnostic, experiment])


def test_unresolved_formula_cannot_be_marked_as_only_requiring_source_linkage():
    raw = copy.deepcopy(_sample_registry_dicts()[2])
    raw["execution_readiness"] = "requires_source_linkage"
    raw["unresolved_questions"] = ["formula semantics remain unresolved"]
    _re_id(raw)
    with pytest.raises(ValidationError, match="unresolved formula cannot use requires_source_linkage"):
        OutcomeMetricSpec.model_validate(raw)


def test_approved_outcome_endpoints_reject_unresolved_or_diagnostic_populations():
    cases = [
        (OutcomeMetricSpec, lambda value: _approved_primary(value), _sample_registry_dicts()[0]),
        (SecondaryConstraintSpec, lambda value: _approved_secondary(value), _sample_registry_dicts()[1]),
        (ExperimentMetricSpec, lambda value: _approved_experiment(value), _sample_registry_dicts()[6]),
    ]
    for model, prepare, source in cases:
        for classification in ("unresolved", "diagnostic_only"):
            raw = prepare(source)
            raw["population_classification"] = classification
            _re_id(raw)
            with pytest.raises(ValidationError, match="resolved, non-diagnostic population"):
                model.model_validate(raw)


def test_approved_promoted_diagnostic_requires_resolved_population():
    raw = copy.deepcopy(_sample_registry_dicts()[4])
    raw.update({
        "is_objective": True,
        "promotion_reference": _sample_registry_dicts()[1]["source_references"][0],
        "objective": "maximize_verified_engagement",
        "success_event": "video_segment_cta_click",
        "population_classification": "unresolved",
        "execution_readiness": "approved_for_calculation",
        "unresolved_questions": [],
        "formula_provenance": "source_explicit",
        "formula_expression": "eligible video segment CTA clicks",
        "approval_references": [_contract_ref()],
        "eligible_evidence_sources": [{
            "database_path": "dataset/video_segment_metrics.sqlite",
            "table": "video_segment_metrics",
            "fields": ["segment_id", "delivery_id", "reported_on"],
            "required_filters": ["same delivery and segment interval"],
        }],
        "unit": "clicks",
        "aggregation_method": "sum_disjoint",
        "aggregation_grain": "video_segment",
        "measurement_window": {
            "kind": "anchored_interval",
            "start_anchor": "delivery_date",
            "end_anchor": "measurement_end",
            "completion_rule": "the declared segment observation period is complete",
        },
    })
    _re_id(raw)
    with pytest.raises(ValidationError, match="promoted diagnostic needs a resolved population"):
        DiagnosticMetricSpec.model_validate(raw)


def test_approved_derivation_does_not_bypass_other_readiness_gates():
    approval = {
        "source_kind": "derivation_rule",
        "rule_id": "amazon-cost-per-order-v1",
        "version": "1.0.0",
        "approved": True,
        "approval_reference": _contract_ref(),
    }
    raw = _approved_primary(
        _sample_registry_dicts()[2],
        formula_provenance="derived_under_contract",
        formula_expression="eligible spend / eligible first grocery orders",
        approval_references=[approval],
        measurement_window={"kind": "unresolved"},
    )
    with pytest.raises(ValidationError, match="resolved measurement window"):
        OutcomeMetricSpec.model_validate(raw)

    approval["approved"] = False
    raw = _approved_primary(
        _sample_registry_dicts()[2],
        formula_provenance="derived_under_contract",
        formula_expression="eligible spend / eligible first grocery orders",
        approval_references=[approval],
    )
    with pytest.raises(ValidationError, match="explicitly approved derivation"):
        OutcomeMetricSpec.model_validate(raw)


def test_window_and_settlement_models_reject_contradictory_fields():
    cases = [
        {"kind": "not_applicable", "completion_rule": "settled later"},
    ]
    for raw in cases:
        with pytest.raises(ValidationError):
            MeasurementWindow.model_validate(raw)
    with pytest.raises(ValidationError, match="cannot use not_applicable"):
        SettlementRequirements.model_validate({
            "required": True,
            "authoritative_field": "settles_on",
            "completion_rule": "settled",
            "null_behavior": "not_applicable",
        })
    assert MeasurementWindow.model_validate({
        "kind": "duration", "duration_days": 7, "start_anchor": "a", "end_anchor": "b", "completion_rule": "complete"
    })


def test_approved_temporal_outcome_cannot_mark_its_window_not_applicable():
    raw = _approved_primary(_sample_registry_dicts()[0], measurement_window={"kind": "not_applicable"})
    with pytest.raises(ValidationError, match="require an applicable measurement window"):
        OutcomeMetricSpec.model_validate(raw)


def test_custom_aggregation_requires_a_normative_rule_reference():
    raw = _approved_primary(
        _sample_registry_dicts()[0],
        aggregation_method="custom",
        formula_reference=None,
    )
    with pytest.raises(ValidationError, match="custom aggregation requires formula_reference"):
        OutcomeMetricSpec.model_validate(raw)


def test_aggregation_method_must_match_metric_family():
    raw = _approved_primary(_sample_registry_dicts()[0], aggregation_method="ratio_of_sums")
    with pytest.raises(ValidationError, match="incompatible with metric_type"):
        OutcomeMetricSpec.model_validate(raw)


def test_registry_version_is_not_an_identity_field_and_serialization_is_non_mutating():
    raw = _sample_registry_dicts()
    first = _registry_with(raw)
    changed = copy.deepcopy(raw)
    for spec in changed:
        spec["registry_version"] = "1.0.1"
    second = _registry_with(changed, registry_version="1.0.1")
    assert {s.metric_spec_id for s in first.specifications} == {s.metric_spec_id for s in second.specifications}

    before = first.model_dump(mode="json")
    encoded = serialize_registry(first)
    assert serialize_registry(first) == encoded
    assert first.model_dump(mode="json") == before


def test_unicode_reference_canonicalization_and_meaningful_order_are_preserved():
    raw = _sample_registry_dicts()
    raw[0]["formula_expression"] = "café orders — customer’s first purchase €"
    raw[0]["source_references"] = list(reversed(raw[0]["source_references"]))
    raw[6]["changed_elements"] = ["headline: café offer", "CTA: ‘Shop now’"]
    experiment_id = raw[6]["metric_spec_id"]
    registry = _registry_with(raw)
    before = registry.model_dump(mode="json")
    encoded = serialize_registry(registry)

    reordered = copy.deepcopy(raw)
    reordered[0]["source_references"] = list(reversed(reordered[0]["source_references"]))
    assert serialize_registry(_registry_with(reordered)) == encoded
    assert "café" in encoded and "customer’s" in encoded and "€" in encoded
    serialized_experiment = next(
        spec for spec in json.loads(encoded)["specifications"]
        if spec["metric_spec_id"] == experiment_id
    )
    assert serialized_experiment["changed_elements"] == ["headline: café offer", "CTA: ‘Shop now’"]
    assert registry.model_dump(mode="json") == before

    reversed_meaningful_order = copy.deepcopy(raw)
    reversed_meaningful_order[6]["changed_elements"] = list(reversed(raw[6]["changed_elements"]))
    reverse_json = json.loads(serialize_registry(_registry_with(reversed_meaningful_order)))
    reverse_experiment = next(
        spec for spec in reverse_json["specifications"]
        if spec["metric_spec_id"] == experiment_id
    )
    assert reverse_experiment["changed_elements"] == ["CTA: ‘Shop now’", "headline: café offer"]


def test_secondary_unit_is_part_of_identity():
    original, changed = _sample_registry_dicts()[1], copy.deepcopy(_sample_registry_dicts()[1])
    changed["unit"] = "fraction"
    assert generate_metric_spec_id(original) != generate_metric_spec_id(changed)


def test_financial_currency_is_part_of_identity():
    original, changed = _sample_registry_dicts()[5], copy.deepcopy(_sample_registry_dicts()[5])
    changed["currency"] = "EUR"
    assert generate_metric_spec_id(original) != generate_metric_spec_id(changed)


def test_experiment_delivery_is_part_of_identity():
    original, changed = _sample_registry_dicts()[6], copy.deepcopy(_sample_registry_dicts()[6])
    changed["delivery_id"] = "delivery_999"
    assert generate_metric_spec_id(original) != generate_metric_spec_id(changed)


@pytest.mark.xfail(strict=True, reason="approval attestations need a separately reviewed schema/contract")
def test_source_explicit_approval_requires_an_attestation_not_any_contract_citation():
    spec = _approved_primary(
        _sample_registry_dicts()[0],
        approval_references=[_contract_ref("Family-specific exceptions")],
    )
    with pytest.raises(ValidationError, match="approval attestation"):
        OutcomeMetricSpec.model_validate(spec)


def test_source_paths_reject_traversal_absolute_windows_and_drive_paths(tmp_path):
    references = [
        "../outside.md",
        str((tmp_path / "outside.md").resolve()),
        "C:\\Windows\\win.ini",
        "C:/Windows/win.ini",
        "//server/share/source.md",
    ]
    for source_path in references:
        ref = CampaignBriefReference.model_validate({
            "source_kind": "campaign_brief",
            "path": source_path,
            "section": "Success criteria",
        })
        with pytest.raises(SourceReferenceValidationError):
            validate_source_reference(ref, tmp_path)


def test_source_paths_reject_symlink_escape(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    outside = tmp_path / "outside.md"
    outside.write_text("# Success criteria\nsecret\n", encoding="utf-8")
    link = root / "outside.md"
    try:
        os.symlink(outside, link)
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"symlink creation is unavailable in this Windows environment: {exc}")
    ref = CampaignBriefReference.model_validate({
        "source_kind": "campaign_brief", "path": "outside.md", "section": "Success criteria"
    })
    with pytest.raises(SourceReferenceValidationError, match="escapes repository root"):
        validate_source_reference(ref, root)


def test_malformed_csv_and_ambiguous_headers_fail_as_source_errors(tmp_path):
    root = tmp_path / "repo"
    (root / "dataset").mkdir(parents=True)
    path = root / "dataset/marketing_requests.csv"
    path.write_text('case_id,question\ncase_1,"unfinished\n', encoding="utf-8")
    ref = RequestQuestionReference.model_validate({
        "source_kind": "request_question", "path": "dataset/marketing_requests.csv", "case_id": "case_1",
        "field_name": "question", "span_start": 0, "span_end": 1, "quote": "x",
    })
    with pytest.raises(SourceReferenceValidationError, match="malformed CSV"):
        validate_source_reference(ref, root)

    path.write_text("case_id,case_id,question\ncase_1,case_2,x\n", encoding="utf-8")
    with pytest.raises(SourceReferenceValidationError, match="duplicate or empty header"):
        validate_source_reference(ref, root)


def test_duplicate_sqlite_keys_and_invalid_identifiers_are_rejected(tmp_path):
    db = tmp_path / "duplicate.sqlite"
    with sqlite3.connect(db) as connection:
        connection.execute("CREATE TABLE records (report_id TEXT, value TEXT)")
        connection.executemany("INSERT INTO records VALUES (?, ?)", [("same", "a"), ("same", "b")])
    root = tmp_path / "repo"
    (root / "dataset").mkdir(parents=True)
    copied_db = root / "dataset/duplicate.sqlite"
    copied_db.write_bytes(db.read_bytes())
    ref = SQLiteRecordReference.model_validate({
        "source_kind": "sqlite_record", "database_path": "dataset/duplicate.sqlite", "table": "records",
        "record_key": [{"field": "report_id", "value": "same"}],
    })
    with pytest.raises(SourceReferenceValidationError, match="key is ambiguous"):
        validate_source_reference(ref, root)
    with pytest.raises(ValidationError):
        SQLiteRecordReference.model_validate({
            "source_kind": "sqlite_record", "database_path": "dataset/duplicate.sqlite", "table": "records; DROP TABLE records",
            "record_key": [{"field": "report_id", "value": "same"}],
        })


def test_selector_filter_text_is_never_executed_and_database_stays_read_only():
    registry = load_registry(ROOT / "code/metric_registry/fixtures/registry-v1.0.0.json", project_root=ROOT)
    databases = [ROOT / "dataset" / name for name in (
        "outcome_reports.sqlite", "secondary_reports.sqlite", "delivery_report.sqlite", "ab_tests.sqlite", "video_segment_metrics.sqlite"
    )]
    before = {path: hashlib.sha256(path.read_bytes()).hexdigest() for path in databases}
    validate_registry_sources(registry, ROOT)
    from metric_registry.models import EvidenceSourceSelector
    from metric_registry.source_validation import validate_evidence_selector

    hostile_filter = EvidenceSourceSelector.model_validate({
        "database_path": "dataset/outcome_reports.sqlite",
        "table": "outcome_reports",
        "fields": ["report_id"],
        "required_filters": ["' OR 1=1; DROP TABLE outcome_reports;--"],
    })
    validate_evidence_selector(hostile_filter, ROOT)
    after = {path: hashlib.sha256(path.read_bytes()).hexdigest() for path in databases}
    assert after == before


def test_csv_field_mismatch_and_request_span_off_by_one_fail(tmp_path):
    root = tmp_path / "repo"
    (root / "dataset").mkdir(parents=True)
    csv_path = root / "dataset/requests.csv"
    csv_path.write_text("case_id,budget_usd\ncase_1,140\n", encoding="utf-8")
    from metric_registry.models import CSVFieldReference

    bad_value = CSVFieldReference.model_validate({
        "source_kind": "csv_field", "path": "dataset/requests.csv", "row_key_field": "case_id",
        "row_key": "case_1", "field_name": "budget_usd", "expected_value": "999",
    })
    with pytest.raises(SourceReferenceValidationError, match="does not match row"):
        validate_source_reference(bad_value, root)

    request_path = root / "dataset/marketing_requests.csv"
    request_path.write_text("case_id,question\ncase_1,abcdef\n", encoding="utf-8")
    span = RequestQuestionReference.model_validate({
        "source_kind": "request_question", "path": "dataset/marketing_requests.csv", "case_id": "case_1",
        "field_name": "question", "span_start": 1, "span_end": 4, "quote": "bcd",
    })
    shifted = span.model_copy(update={"span_start": 2, "span_end": 5})
    with pytest.raises(SourceReferenceValidationError, match="question span"):
        validate_source_reference(shifted, root)


def test_released_registry_idempotence_downgrade_and_version_paths(tmp_path):
    released = _registry_with(_sample_registry_dicts(), released=True)
    first = save_registry(released, tmp_path)
    content = first.read_bytes()
    assert save_registry(released, tmp_path) == first
    assert first.read_bytes() == content

    downgraded_raw = copy.deepcopy(_sample_registry_dicts())
    downgraded_raw[0]["unit"] = "changed unit"
    downgraded = _registry_with(downgraded_raw, released=False)
    with pytest.raises(ImmutableRegistryVersionError):
        save_registry(downgraded, tmp_path)
    assert first.read_bytes() == content

    newer_raw = copy.deepcopy(_sample_registry_dicts())
    for spec in newer_raw:
        spec["registry_version"] = "1.0.1"
    newer = _registry_with(newer_raw, registry_version="1.0.1")
    second = save_registry(newer, tmp_path)
    assert second != first
    assert second.exists()


def test_invalid_existing_registry_is_not_overwritten(tmp_path):
    target = tmp_path / "registry-v1.0.0.json"
    original = b"not valid registry json\n"
    target.write_bytes(original)
    with pytest.raises(ImmutableRegistryVersionError, match="cannot safely replace"):
        save_registry(_registry_with(_sample_registry_dicts()), tmp_path)
    assert target.read_bytes() == original


def test_failed_atomic_replace_cleans_temporary_file(tmp_path, monkeypatch):
    import metric_registry.registry as storage

    def fail_replace(source, target):
        raise OSError("simulated replace failure")

    monkeypatch.setattr(storage.os, "replace", fail_replace)
    with pytest.raises(OSError, match="simulated replace failure"):
        save_registry(_registry_with(_sample_registry_dicts()), tmp_path)
    assert list(tmp_path.glob(".metric-registry-*.tmp")) == []


def test_concurrent_release_writers_cannot_publish_different_contents(tmp_path):
    left = _registry_with(_sample_registry_dicts(), released=True)
    changed = copy.deepcopy(_sample_registry_dicts())
    changed[0]["unit"] = "a different unit"
    right = _registry_with(changed, released=True)
    start = threading.Barrier(2)

    def store(registry):
        start.wait(timeout=5)
        try:
            return save_registry(registry, tmp_path)
        except ImmutableRegistryVersionError as exc:
            return exc

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(store, (left, right)))
    assert sum(isinstance(value, ImmutableRegistryVersionError) for value in results) == 1
    loaded = load_registry(tmp_path / "registry-v1.0.0.json", validate_sources=False)
    assert serialize_registry(loaded) in {serialize_registry(left), serialize_registry(right)}


def test_concurrent_process_release_writers_cannot_publish_different_contents(tmp_path):
    left = _registry_with(_sample_registry_dicts(), released=True)
    changed = copy.deepcopy(_sample_registry_dicts())
    changed[0]["unit"] = "different released unit"
    right = _registry_with(changed, released=True)
    left_path = tmp_path / "left.json"
    right_path = tmp_path / "right.json"
    left_path.write_text(serialize_registry(left), encoding="utf-8")
    right_path.write_text(serialize_registry(right), encoding="utf-8")
    output_dir = tmp_path / "registry"
    gate = tmp_path / "start"
    ready_paths = [tmp_path / "left.ready", tmp_path / "right.ready"]
    worker = tmp_path / "writer.py"
    worker.write_text(
        "\n".join([
            "import sys, time",
            "from pathlib import Path",
            "sys.path.insert(0, sys.argv[1])",
            "from metric_registry import load_registry, save_registry",
            "from metric_registry.registry import ImmutableRegistryVersionError",
            "code, source, destination, gate, ready = sys.argv[1:]",
            "Path(ready).write_text('ready', encoding='utf-8')",
            "while not Path(gate).exists(): time.sleep(0.01)",
            "try:",
            "    save_registry(load_registry(source, validate_sources=False), destination)",
            "except ImmutableRegistryVersionError:",
            "    raise SystemExit(23)",
        ]),
        encoding="utf-8",
    )
    inputs = [left_path, right_path]
    processes = [
        subprocess.Popen(
            [sys.executable, str(worker), str(ROOT / "code"), str(source), str(output_dir), str(gate), str(ready)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        for source, ready in zip(inputs, ready_paths)
    ]
    deadline = time.monotonic() + 20
    try:
        while time.monotonic() < deadline and not all(path.exists() for path in ready_paths):
            if any(process.poll() is not None for process in processes):
                break
            time.sleep(0.02)
        assert all(path.exists() for path in ready_paths), "writer processes did not reach the start barrier"
        gate.touch()
        results = [process.communicate(timeout=20) for process in processes]
    finally:
        for process in processes:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=5)
    assert sorted(process.returncode for process in processes) == [0, 23], results
