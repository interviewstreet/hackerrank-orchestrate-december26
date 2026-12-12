"""Stable, lossless metric specification identity generation."""
from __future__ import annotations

import hashlib
import json
import re
from enum import Enum
from typing import Any


IDENTITY_FORMAT_VERSION = 2
SUPPORTED_IDENTITY_FORMAT_VERSIONS = frozenset({1, IDENTITY_FORMAT_VERSION})

_ROLE_FIELDS_V1: dict[str, tuple[str, ...]] = {
    "primary": ("metric_type", "campaign_id", "objective", "success_event", "metric_definition_key"),
    "secondary_constraint": ("metric_type", "campaign_id", "secondary_metric", "metric_definition_key"),
    "diagnostic": ("metric_type", "campaign_id", "diagnostic_source", "metric_definition_key"),
    "financial_parameter": (
        "metric_type", "campaign_id", "parameter_scope", "case_id", "parameter_id", "parameter_kind",
        "target", "unit_basis", "effective_from", "effective_to",
    ),
    "experiment_endpoint": (
        "metric_type", "campaign_id", "endpoint_metric_spec_id", "comparison_id", "arm_id",
        "metric_definition_key",
    ),
}

_ROLE_FIELDS_V2: dict[str, tuple[str, ...]] = {
    **_ROLE_FIELDS_V1,
    "secondary_constraint": (
        "metric_type", "campaign_id", "secondary_metric", "metric_definition_key", "unit",
    ),
    "financial_parameter": (
        "metric_type", "campaign_id", "parameter_scope", "case_id", "parameter_id", "parameter_kind",
        "target", "unit_basis", "currency", "effective_from", "effective_to",
    ),
    "experiment_endpoint": (
        "metric_type", "campaign_id", "endpoint_metric_spec_id", "comparison_id", "arm_id", "delivery_id",
        "metric_definition_key",
    ),
}

_ROLE_FIELDS_BY_VERSION = {1: _ROLE_FIELDS_V1, IDENTITY_FORMAT_VERSION: _ROLE_FIELDS_V2}


def _validate_identity_format_version(identity_format_version: Any) -> None:
    if (
        type(identity_format_version) is not int
        or identity_format_version not in SUPPORTED_IDENTITY_FORMAT_VERSIONS
    ):
        raise ValueError("Identity format version must be a supported integer")


def identity_format_version_from_id(metric_spec_id: str) -> int:
    """Read the identity format namespace from a stable metric ID."""
    if re.fullmatch(r"ms-v2-[a-z_]+-[0-9a-f]{64}", metric_spec_id):
        return 2
    if re.fullmatch(r"ms-[a-z_]+-[0-9a-f]{64}", metric_spec_id):
        return 1
    raise ValueError(f"Unsupported metric ID namespace: {metric_spec_id!r}")


def _plain(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, dict):
        return {str(k): _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    return value


def metric_identity(
    payload: dict[str, Any],
    *,
    identity_format_version: int = IDENTITY_FORMAT_VERSION,
) -> dict[str, Any]:
    """Return the role-specific identity document hashed into an ID.

    Canonical JSON preserves field boundaries and avoids ambiguous concatenation
    (for example, `ab` + `c` versus `a` + `bc`). Registry versions are recorded
    on specs but are not identity fields; semantic spec changes use a new
    `specification_version` and registry release. V1 remains available to
    reproduce legacy `ms-{role}-...` identifiers; new IDs use V2 by default.
    """
    _validate_identity_format_version(identity_format_version)
    role = _plain(payload.get("metric_role"))
    role_fields = _ROLE_FIELDS_BY_VERSION[identity_format_version]
    if role not in role_fields:
        raise ValueError(f"Unsupported metric role for ID generation: {role!r}")
    fields = role_fields[role]
    missing = [name for name in fields if name not in payload]
    if missing:
        raise ValueError(f"Missing identity fields for role {role!r}: {', '.join(missing)}")
    identity = {name: _plain(payload[name]) for name in fields}
    identity["metric_role"] = role
    identity["specification_version"] = _plain(payload.get("specification_version", "1.0.0"))
    return {"identity_format_version": identity_format_version, "identity": identity}


def generate_metric_spec_id(
    payload: dict[str, Any],
    *,
    identity_format_version: int = IDENTITY_FORMAT_VERSION,
) -> str:
    """Generate a deterministic SHA-256 ID from canonical structured identity."""
    _validate_identity_format_version(identity_format_version)
    document = metric_identity(payload, identity_format_version=identity_format_version)
    canonical = json.dumps(document, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    role = document["identity"]["metric_role"]
    prefix = "ms" if identity_format_version == 1 else "ms-v2"
    return f"{prefix}-{role}-{digest}"
