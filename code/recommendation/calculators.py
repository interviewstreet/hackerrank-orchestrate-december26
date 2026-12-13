"""Strict, source-backed primary metric calculators.

These calculators are deliberately generic and remain behind the registry's
approval and evidence gates. A formula is never confirmed merely because a
calculator exists.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

from evidence.models import CaseEvidencePackage


def build_default_calculators(registry) -> dict[str, Any]:
    """Register only formulas whose source fields have deterministic semantics."""
    calculators: dict[str, Any] = {}
    for spec in registry.specifications:
        if spec.metric_role != "primary":
            continue
        if spec.objective == "cost_per_outcome":
            calculators[spec.metric_spec_id] = calculate_cost_per_outcome
        elif spec.objective == "max_confirmed_outcomes":
            calculators[spec.metric_spec_id] = calculate_max_confirmed_outcomes
    return calculators


def calculate_cost_per_outcome(spec, package: CaseEvidencePackage) -> Decimal:
    deliveries = _linked_deliveries(spec, package)
    outcomes = _linked_outcomes(spec, package, deliveries)
    spend = _sum_non_null(deliveries, "spend_usd", "delivery spend")
    count = _sum_non_null(outcomes, "count", "outcome count")
    if count <= 0:
        raise ValueError("cost_per_outcome requires a positive settled outcome denominator")
    return spend / count


def calculate_max_confirmed_outcomes(spec, package: CaseEvidencePackage) -> Decimal:
    deliveries = _linked_deliveries(spec, package)
    outcomes = _linked_outcomes(spec, package, deliveries)
    count = _sum_non_null(outcomes, "count", "outcome count")
    if count < 0:
        raise ValueError("confirmed outcome counts cannot be negative")
    return count


def calculate_net_value(spec, package: CaseEvidencePackage) -> Decimal:
    """Net value needs an authoritative value/revenue field absent from current sources."""
    raise ValueError("net_value has no authoritative source value field")


def _linked_deliveries(spec, package: CaseEvidencePackage):
    campaign_id = package.request.get("campaign_id")
    if campaign_id != spec.campaign_id:
        raise ValueError("request campaign does not match metric specification")
    if not package.deliveries:
        raise ValueError("no delivery rows are available")
    seen: set[str] = set()
    for delivery in package.deliveries:
        if delivery.source_id in seen:
            raise ValueError("duplicate delivery IDs cannot be aggregated")
        seen.add(delivery.source_id)
        if delivery.raw.get("spend_usd") is None:
            raise ValueError("delivery spend is NULL")
    return package.deliveries


def _linked_outcomes(spec, package: CaseEvidencePackage, deliveries):
    delivery_ids = {d.source_id for d in deliveries}
    rows = [r for r in package.outcomes if r.metric_name == spec.success_event]
    if not rows:
        raise ValueError("no exact success-event rows are available")
    if any(r.delivery_id not in delivery_ids for r in rows):
        raise ValueError("outcome row is not linked to a retrieved delivery")
    return rows


def _sum_non_null(rows, field: str, label: str) -> Decimal:
    total = Decimal("0")
    for row in rows:
        value = row.raw.get(field)
        if value is None:
            raise ValueError(f"{label} is NULL")
        try:
            numeric = Decimal(str(value))
        except (ArithmeticError, InvalidOperation, TypeError, ValueError) as exc:
            raise ValueError(f"{label} is invalid: {exc}") from exc
        if not numeric.is_finite():
            raise ValueError(f"{label} is non-finite")
        total += numeric
    return total
