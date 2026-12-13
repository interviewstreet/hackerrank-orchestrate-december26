"""Source revalidating primary calculators, enabled only by approved specs."""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

from evidence.models import CaseEvidencePackage, EvidenceStatus
from metric_registry.models import AggregationMethod, ExecutionReadiness, FormulaProvenance


def build_default_calculators(registry) -> dict[str, Any]:
    """Register calculators only for fully approved supported contracts."""
    registered = {}
    for spec in registry.specifications:
        if getattr(spec, "metric_role", None) != "primary" or getattr(spec, "objective", None) not in SUPPORTED_FORMULAS:
            continue
        if getattr(spec, "execution_readiness", None) != ExecutionReadiness.APPROVED_FOR_CALCULATION:
            continue
        if getattr(spec, "formula_provenance", None) not in {
            FormulaProvenance.SOURCE_EXPLICIT,
            FormulaProvenance.DERIVED_UNDER_CONTRACT,
        }:
            continue
        if not getattr(spec, "approval_references", None) or getattr(spec, "aggregation_method", None) in {
            None, AggregationMethod.UNRESOLVED,
        }:
            continue
        if not getattr(spec, "aggregation_grain", None) or not getattr(spec, "eligible_evidence_sources", None):
            continue
        settlement = getattr(spec, "settlement_requirements", None)
        if settlement is None or not getattr(settlement, "required", False) or not getattr(spec, "measurement_window", None):
            continue
        definition = getattr(spec, "measurement_definition_requirements", None)
        if definition is None or (definition.required and not definition.accepted_definition_keys):
            continue
        registered[spec.metric_spec_id] = SUPPORTED_FORMULAS[spec.objective]
    return registered


def calculate_cost_per_outcome(spec, package: CaseEvidencePackage) -> Decimal:
    deliveries, outcomes = _validated_rows(spec, package)
    spend = _sum(deliveries, "spend_usd", "spend", nonnegative=True)
    count = _sum(outcomes, "count", "outcome count", nonnegative=True)
    if count <= 0:
        raise ValueError("outcome denominator must be positive")
    return spend / count


def calculate_max_confirmed_outcomes(spec, package: CaseEvidencePackage) -> Decimal:
    _, outcomes = _validated_rows(spec, package)
    return _sum(outcomes, "count", "outcome count", nonnegative=True)


def calculate_net_value(spec, package: CaseEvidencePackage) -> Decimal:
    """Net value needs an authoritative value/revenue field absent from current sources."""
    raise ValueError("net_value has no authoritative source value field")


def _validated_rows(spec, package):
    request = package.request
    cutoff = request.get("as_of")
    if request.get("campaign_id") != spec.campaign_id:
        raise ValueError("request campaign does not match metric specification")
    if request.get("success_event") != spec.success_event:
        raise ValueError("request success_event does not match approved specification")
    deliveries = package.deliveries
    if not deliveries:
        raise ValueError("no retrieved delivery rows")
    delivery_by_id = {}
    ads = {a.raw.get("ad_id"): a.raw for a in package.advertisements}
    eligible_scope_ids = {
        scope.source_id for scope in package.eligible_scopes if scope.raw.get("eligible") == 1
    }
    for delivery in deliveries:
        if delivery.source_id in delivery_by_id:
            raise ValueError("duplicate delivery IDs")
        delivery_by_id[delivery.source_id] = delivery
        if delivery.case_id != request.get("case_id") or delivery.scope_id not in eligible_scope_ids:
            raise ValueError("delivery is not linked to this request's eligible scope")
        ad = ads.get(delivery.ad_id)
        if ad is None or ad.get("campaign_id") != spec.campaign_id or ad.get("ad_source") != "campaign":
            raise ValueError("delivery does not resolve to a campaign-owned ad")
        delivery_date = delivery.raw.get("delivery_date")
        if delivery_date is None or delivery_date > cutoff:
            raise ValueError("delivery is outside request as_of")

    rows = [row for row in package.outcomes if row.metric_name == spec.success_event]
    if not rows:
        raise ValueError("no exact success-event reports")
    for report in rows:
        delivery = delivery_by_id.get(report.delivery_id)
        if delivery is None or report.case_id != request.get("case_id"):
            raise ValueError("outcome report is unlinked to a retrieved request delivery")
        if report.scope_id != delivery.scope_id or report.ad_id != delivery.ad_id:
            raise ValueError("outcome linkage does not match delivery scope and ad")
        if report.status != EvidenceStatus.CONFIRMED:
            raise ValueError(f"outcome {report.source_id} is not confirmed")
        reported = report.raw.get("reported_on")
        settled = report.raw.get("settles_on")
        if reported is None or reported > cutoff:
            raise ValueError(f"outcome {report.source_id} reporting date is missing or after as_of")
        if settled is None or settled > cutoff:
            raise ValueError(f"outcome {report.source_id} is not settled by as_of")
        if spec.measurement_definition_requirements.required:
            definition = (report.raw.get("measurement_definition") or "").casefold()
            accepted = tuple(
                key.casefold() for key in spec.measurement_definition_requirements.accepted_definition_keys
            )
            if not definition or not any(key in definition for key in accepted):
                raise ValueError(f"outcome {report.source_id} measurement definition is not accepted")
        if report.raw.get("stage") != "outcome":
            raise ValueError(f"outcome {report.source_id} has a non-outcome stage")
    _validate_outcome_aggregation(spec, rows)
    return deliveries, rows


def _validate_outcome_aggregation(spec, rows):
    if spec.aggregation_method not in {AggregationMethod.SUM_DISJOINT, AggregationMethod.NO_AGGREGATION}:
        value = getattr(spec.aggregation_method, "value", spec.aggregation_method)
        raise ValueError(f"unsupported source outcome aggregation: {value}")
    # The source has no snapshot/version/replacement key. Multiple rows for an
    # event at a delivery are ambiguous; distinct delivery IDs can only be
    # summed when the registry contract declares disjoint additive rows.
    seen_event_delivery = set()
    for row in rows:
        key = (row.delivery_id, row.metric_name)
        if key in seen_event_delivery:
            raise ValueError("repeated outcome snapshots are ambiguous without an authoritative replacement rule")
        seen_event_delivery.add(key)
    if len(rows) > 1 and spec.aggregation_method != AggregationMethod.SUM_DISJOINT:
        raise ValueError("multiple reports require an approved additive SUM aggregation")
    if spec.aggregation_grain not in {"delivery", "campaign", "request"}:
        raise ValueError("aggregation grain is unsupported for available source linkage")


def _sum(rows, field, label, *, nonnegative):
    total = Decimal("0")
    for row in rows:
        value = row.raw.get(field)
        if value is None:
            raise ValueError(f"{label} is NULL")
        try:
            number = Decimal(str(value))
        except (ArithmeticError, InvalidOperation, TypeError, ValueError) as exc:
            raise ValueError(f"{label} is invalid") from exc
        if not number.is_finite():
            raise ValueError(f"{label} is non-finite")
        if nonnegative and number < 0:
            raise ValueError(f"{label} is negative")
        total += number
    return total


SUPPORTED_FORMULAS = {
    "cost_per_outcome": calculate_cost_per_outcome,
    "max_confirmed_outcomes": calculate_max_confirmed_outcomes,
}
