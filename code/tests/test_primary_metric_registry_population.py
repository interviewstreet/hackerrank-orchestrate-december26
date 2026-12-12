from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "code"))

from metric_registry import (  # noqa: E402
    ExecutionReadiness,
    FormulaProvenance,
    PopulationClassification,
    generate_metric_spec_id,
    load_registry,
)


REGISTRY_PATH = ROOT / "code/metric_registry/registries/registry-v1.0.0.json"
V1_FIXTURE_PATH = ROOT / "code/metric_registry/fixtures/registry-v1.0.0.json"
EXPECTED_V1_FIXTURE_IDS = {
    "ms-diagnostic-692e24c914f7c9bfe6eaf3de0b0025724ffd82b0bc6b9184a047626bd0242701",
    "ms-experiment_endpoint-da745ee75211246c83c15fccef94d5bece37940ed4e1596b980697d1cc849d49",
    "ms-financial_parameter-59aea7d192084bcc352abd558fa61aa64d04f4822d1433be188f46f30d712de5",
    "ms-primary-0af2deed1318e8da5f71231e6ffd85609aa53bcdd5353db59bd9225d6f35515a",
    "ms-primary-7b5a74732065e56a2d9d2acbffdafb9b77ae56478841434708b59ff1de77a22a",
    "ms-primary-a596751fa29c224c142282cb89a1a88da483aedc57c62b14b0f378eb1530754e",
    "ms-secondary_constraint-c83df2e3151aab6c9b40bf270c2a3389dae52a4c62cfb92f9e46a05d6a38c0ee",
}


@pytest.fixture(scope="module")
def registry():
    # Default loading performs both typed-model and read-only source validation.
    return load_registry(REGISTRY_PATH, project_root=ROOT)


def test_populated_registry_has_exact_primary_campaign_coverage(registry):
    specs = registry.specifications
    assert len(specs) == 30
    assert all(spec.metric_role == "primary" for spec in specs)
    assert all(spec.campaign_id for spec in specs)
    assert len({spec.campaign_id for spec in specs}) == 30
    assert len({spec.metric_spec_id for spec in specs}) == 30
    assert all(spec.metric_spec_id.startswith("ms-v2-primary-") for spec in specs)
    assert all(spec.registry_version == "1.0.0" for spec in specs)
    assert registry.version.schema_version == "1.0.0"
    assert registry.version.registry_version == "1.0.0"
    assert registry.version.released is False


def test_classification_and_readiness_populations_are_exact(registry):
    assert Counter(spec.population_classification for spec in registry.specifications) == {
        PopulationClassification.SOURCE_EXPLICIT: 3,
        PopulationClassification.DERIVED_UNDER_CONTRACT_CANDIDATE: 25,
        PopulationClassification.UNRESOLVED: 2,
    }
    assert Counter(spec.execution_readiness for spec in registry.specifications) == {
        ExecutionReadiness.REQUIRES_SOURCE_LINKAGE: 3,
        ExecutionReadiness.REQUIRES_CONTRACT_APPROVAL: 25,
        ExecutionReadiness.BLOCKED: 2,
    }
    assert all(
        spec.execution_readiness != ExecutionReadiness.APPROVED_FOR_CALCULATION
        for spec in registry.specifications
    )


def test_source_explicit_specs_preserve_brief_formula_core(registry):
    by_campaign = {spec.campaign_id: spec for spec in registry.specifications}
    expected = {
        "campaign_04": (
            "Divide paid ad spend by confirmed free-gift claims in the same assigned poster areas and reporting dates.",
            "Paid ad spend in the same assigned poster areas and reporting dates.",
            "Confirmed free-gift claims in the same assigned poster areas and reporting dates.",
        ),
        "campaign_05": (
            "Divide ad spend by confirmed downloads from the same reporting cohort.",
            "Ad spend from the same reporting cohort.",
            "Confirmed downloads from the same reporting cohort.",
        ),
        "campaign_06": (
            "Divide campaign spend for the tested delivery dates by the number of qualifying households from those dates. Use cohorts whose seven-day activation window has closed.",
            "Campaign spend for the tested delivery dates.",
            "Qualifying households from those tested delivery dates whose seven-day activation window has closed.",
        ),
    }
    assert set(expected) == {
        spec.campaign_id
        for spec in registry.specifications
        if spec.formula_provenance == FormulaProvenance.SOURCE_EXPLICIT
    }
    for campaign_id, (formula, numerator, denominator) in expected.items():
        spec = by_campaign[campaign_id]
        assert spec.formula_provenance == FormulaProvenance.SOURCE_EXPLICIT
        assert spec.formula_expression == formula
        assert spec.numerator_definition == numerator
        assert spec.denominator_definition == denominator
        assert spec.execution_readiness == ExecutionReadiness.REQUIRES_SOURCE_LINKAGE


def test_source_explicit_aggregation_grains_preserve_campaign_cohorts(registry):
    by_campaign = {spec.campaign_id: spec for spec in registry.specifications}
    assert by_campaign["campaign_04"].aggregation_grain == (
        "same assigned poster areas and reporting dates"
    )
    assert by_campaign["campaign_05"].aggregation_grain == "same reporting cohort"
    assert by_campaign["campaign_05"].measurement_window.duration_days == 2
    assert "reporting-cohort boundaries remain to be established" in (
        by_campaign["campaign_05"].measurement_window.completion_rule
    )
    assert by_campaign["campaign_06"].aggregation_grain == (
        "qualifying households from the tested delivery dates"
    )
    assert by_campaign["campaign_06"].measurement_window.duration_days == 7
    assert all(
        by_campaign[campaign_id].execution_readiness == ExecutionReadiness.REQUIRES_SOURCE_LINKAGE
        for campaign_id in ("campaign_04", "campaign_05", "campaign_06")
    )


def test_candidates_keep_formula_unresolved_and_two_campaigns_blocked(registry):
    candidates = [
        spec for spec in registry.specifications
        if spec.population_classification == PopulationClassification.DERIVED_UNDER_CONTRACT_CANDIDATE
    ]
    assert len(candidates) == 25
    assert all(spec.formula_provenance == FormulaProvenance.UNRESOLVED for spec in candidates)
    assert all(spec.formula_expression is None and spec.formula_reference is None for spec in candidates)
    assert all(spec.approval_references == () for spec in candidates)

    unresolved = {spec.campaign_id: spec for spec in registry.specifications
                  if spec.population_classification == PopulationClassification.UNRESOLVED}
    assert set(unresolved) == {"campaign_11", "campaign_26"}
    for spec in unresolved.values():
        assert spec.formula_provenance == FormulaProvenance.UNRESOLVED
        assert spec.execution_readiness == ExecutionReadiness.BLOCKED
        assert spec.formula_expression is None and spec.formula_reference is None
        assert spec.unresolved_questions


def test_v2_ids_recompute_and_v1_fixture_ids_remain_unchanged(registry):
    for spec in registry.specifications:
        payload = spec.model_dump(mode="python")
        assert spec.metric_spec_id == generate_metric_spec_id(payload, identity_format_version=2)

    fixture = json.loads(V1_FIXTURE_PATH.read_text(encoding="utf-8"))
    assert {spec["metric_spec_id"] for spec in fixture["specifications"]} == EXPECTED_V1_FIXTURE_IDS
