from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "code"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from metric_registry import (  # noqa: E402
    IDENTITY_FORMAT_VERSION,
    SUPPORTED_IDENTITY_FORMAT_VERSIONS,
    ImmutableRegistryVersionError,
    MetricRegistry,
    generate_metric_spec_id,
    identity_format_version_from_id,
    load_registry,
    metric_identity,
    save_registry,
    serialize_registry,
)
from test_metric_registry import _registry_with, _sample_registry_dicts  # noqa: E402


FIXTURE = ROOT / "code/metric_registry/fixtures/registry-v1.0.0.json"


@pytest.mark.parametrize("version", [1, 2])
def test_identity_entry_points_accept_supported_integer_versions(version):
    spec = _sample_registry_dicts()[1]
    identity = metric_identity(spec, identity_format_version=version)
    metric_id = generate_metric_spec_id(spec, identity_format_version=version)

    assert identity["identity_format_version"] == version
    assert identity_format_version_from_id(metric_id) == version


@pytest.mark.parametrize(
    "version",
    [True, False, 1.0, 2.0, "1", "2", 0, 3],
    ids=["true", "false", "float-one", "float-two", "string-one", "string-two", "zero", "three"],
)
@pytest.mark.parametrize("identity_function", [metric_identity, generate_metric_spec_id])
def test_identity_entry_points_reject_non_integer_or_unsupported_versions(version, identity_function):
    spec = _sample_registry_dicts()[1]
    with pytest.raises(ValueError, match="Identity format version must be a supported integer"):
        identity_function(spec, identity_format_version=version)


def test_v2_identity_version_and_utf8_canonicalization_are_explicit_and_stable():
    spec = _sample_registry_dicts()[1]
    spec["secondary_metric"] = "café click share – π cohort"
    spec["unit"] = "visitors / café sessions"
    equivalent = dict(reversed(list(spec.items())))

    assert IDENTITY_FORMAT_VERSION == 2
    assert SUPPORTED_IDENTITY_FORMAT_VERSIONS == frozenset({1, 2})
    identity = metric_identity(spec)
    assert identity["identity_format_version"] == 2
    assert identity["identity"]["secondary_metric"] == "café click share – π cohort"
    first_id = generate_metric_spec_id(spec)
    assert first_id == generate_metric_spec_id(equivalent)
    assert first_id.startswith("ms-v2-secondary_constraint-")
    assert identity_format_version_from_id(first_id) == 2


def test_v2_unrelated_spec_fields_do_not_change_identity():
    spec = _sample_registry_dicts()[1]
    original_id = generate_metric_spec_id(spec)
    unrelated_change = copy.deepcopy(spec)
    unrelated_change["formula_expression"] = "a documentary note, not an identity field"
    unrelated_change["registry_version"] = "9.9.9"
    unrelated_change["aggregation_grain"] = "a different future aggregation note"
    unrelated_change["source_references"] = list(reversed(unrelated_change["source_references"]))
    assert generate_metric_spec_id(unrelated_change) == original_id


def test_existing_fixture_ids_remain_v1_and_reproduce_exactly():
    source_document = json.loads(FIXTURE.read_text(encoding="utf-8"))
    legacy = load_registry(FIXTURE, project_root=ROOT)
    stored_ids = [spec["metric_spec_id"] for spec in source_document["specifications"]]
    loaded_ids = [spec.metric_spec_id for spec in legacy.specifications]

    assert legacy.version.schema_version == "1.0.0"
    assert loaded_ids == stored_ids
    assert all(not metric_id.startswith("ms-v2-") for metric_id in loaded_ids)
    for spec in legacy.specifications:
        assert identity_format_version_from_id(spec.metric_spec_id) == 1
        assert generate_metric_spec_id(
            spec.model_dump(mode="python"), identity_format_version=1
        ) == spec.metric_spec_id
    assert serialize_registry(legacy) == serialize_registry(load_registry(FIXTURE, project_root=ROOT))


def test_v1_field_omissions_are_preserved_while_v2_distinguishes_them():
    legacy = load_registry(FIXTURE, project_root=ROOT)
    changes = {
        "secondary_constraint": ("unit", "basis points"),
        "financial_parameter": ("currency", "EUR"),
        "experiment_endpoint": ("delivery_id", "delivery_new"),
    }
    for role, (field, changed_value) in changes.items():
        spec = next(item for item in legacy.specifications if item.metric_role == role)
        original = spec.model_dump(mode="python")
        changed = copy.deepcopy(original)
        changed[field] = changed_value
        legacy_id = generate_metric_spec_id(original, identity_format_version=1)
        assert generate_metric_spec_id(changed, identity_format_version=1) == legacy_id
        assert generate_metric_spec_id(changed, identity_format_version=2) != generate_metric_spec_id(
            original, identity_format_version=2
        )


def test_v1_and_v2_registry_releases_coexist_without_rewriting_v1(tmp_path):
    original_fixture_bytes = FIXTURE.read_bytes()
    legacy = load_registry(FIXTURE, project_root=ROOT)
    legacy_release = legacy.model_copy(update={
        "version": legacy.version.model_copy(update={"released": True}),
    })
    legacy_path = save_registry(legacy_release, tmp_path)
    legacy_bytes = legacy_path.read_bytes()
    assert legacy_path.name == "registry-v1.0.0.json"

    changed_legacy = legacy_release.model_dump(mode="python")
    secondary = next(
        spec for spec in changed_legacy["specifications"]
        if spec["metric_role"] == "secondary_constraint"
    )
    secondary["unit"] = "basis points"
    conflicting_v1 = MetricRegistry.model_validate(changed_legacy)
    with pytest.raises(ImmutableRegistryVersionError, match="immutable"):
        save_registry(conflicting_v1, tmp_path)
    assert legacy_path.read_bytes() == legacy_bytes

    v2_specs = _sample_registry_dicts()
    for spec in v2_specs:
        spec["registry_version"] = "2.0.0"
    v2_registry = _registry_with(v2_specs, registry_version="2.0.0", released=True)
    v2_path = save_registry(v2_registry, tmp_path)
    assert v2_path.name == "registry-v2.0.0.json"
    loaded_v2 = load_registry(v2_path, validate_sources=False)
    assert all(identity_format_version_from_id(spec.metric_spec_id) == 2 for spec in loaded_v2.specifications)
    assert serialize_registry(loaded_v2) == serialize_registry(v2_registry)

    reloaded_v1 = load_registry(legacy_path, validate_sources=False)
    assert [spec.metric_spec_id for spec in reloaded_v1.specifications] == [
        spec.metric_spec_id for spec in legacy_release.specifications
    ]
    assert legacy_path.read_bytes() == legacy_bytes
    assert FIXTURE.read_bytes() == original_fixture_bytes
