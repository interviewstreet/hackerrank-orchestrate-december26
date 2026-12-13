from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any, Callable

from evidence.models import CaseEvidencePackage, EvidenceStatus
from metric_registry.models import ExecutionReadiness, PopulationClassification

REQUEST_EXPLICIT_SECONDARY_FORMULAS = frozenset({
    "approved_poster_share_of_qr_entries",
    "correct_practice_org_share_of_workflow_starts",
    "first_attempt_assigned_test_link_share",
    "intended_audience_share_of_delivered_guides",
    "target_company_share_of_booked_demos",
})


@dataclass(frozen=True)
class MetricEvaluation:
    name: str
    value: Any
    unit: str | None
    status: str
    calculable: bool
    reason: str
    metric_spec_id: str | None = None
    operator: str | None = None
    limit: Any = None
    meets_limit: bool | None = None
    settled: bool = False

    def to_output(self) -> dict[str, Any]:
        value = float(self.value) if isinstance(self.value, Decimal) else self.value
        result = {"name": self.name, "value": value, "unit": self.unit, "status": self.status}
        if self.operator is not None:
            limit = float(self.limit) if isinstance(self.limit, Decimal) else self.limit
            result.update({"operator": self.operator, "limit": limit, "meets_limit": self.meets_limit})
        return result


@dataclass(frozen=True)
class SecondaryCalculation:
    """A secondary result whose source and completion gates were checked by its calculator."""

    value: Decimal
    source_refs: tuple[str, ...]
    settled: bool
    definition_accepted: bool
    reporting_complete: bool
    attribution_complete: bool
    reason: str
    measurement_definition_valid: bool
    denominator_valid: bool
    aggregation_valid: bool


class MetricExecutor:
    """Readiness gate. No calculator is registered in this MVP."""

    def __init__(self, registry, calculators: dict[str, Callable[[Any, CaseEvidencePackage], Any]] | None = None,
                 secondary_calculators: dict[str, Callable[[dict[str, Any], CaseEvidencePackage], Any]] | None = None):
        self.specs = {spec.campaign_id: spec for spec in registry.specifications if spec.metric_role == "primary"}
        self.secondary_specs = {(spec.campaign_id, spec.secondary_metric): spec
                                for spec in registry.specifications if spec.metric_role == "secondary_constraint"}
        self.calculators = dict(calculators or {})
        self.secondary_calculators = dict(secondary_calculators or {})

    def evaluate_primary(self, package: CaseEvidencePackage) -> MetricEvaluation:
        request = package.request
        spec = self.specs.get(request.get("campaign_id"))
        name = request.get("objective") or "primary_metric"
        if spec is None:
            return MetricEvaluation(name, None, None, "unavailable", False, "No primary metric specification exists for this campaign.")
        if spec.success_event != request.get("success_event"):
            return MetricEvaluation(name, None, spec.unit, "unavailable", False,
                                    "No registry specification matches this campaign and success event.", spec.metric_spec_id)
        if spec.objective != request.get("objective"):
            return MetricEvaluation(name, None, spec.unit, "unavailable", False,
                                    f"Campaign and success event match registry {spec.metric_spec_id}, but request objective "
                                    f"{request.get('objective')!r} differs from registered objective {spec.objective!r}; "
                                    "this request-level metric variant has no separate approved specification.", spec.metric_spec_id)
        if spec.execution_readiness != ExecutionReadiness.APPROVED_FOR_CALCULATION:
            return MetricEvaluation(name, None, spec.unit, "unavailable", False,
                                    f"Registry execution_readiness is {spec.execution_readiness.value}.", spec.metric_spec_id)
        if spec.formula_provenance in {None, "unresolved"}:
            return MetricEvaluation(name, None, spec.unit, "unavailable", False, "Formula provenance is unresolved.", spec.metric_spec_id)
        if spec.population_classification in {
            PopulationClassification.DERIVED_UNDER_CONTRACT_CANDIDATE,
            PopulationClassification.UNRESOLVED,
            PopulationClassification.DIAGNOSTIC_ONLY,
            PopulationClassification.NOT_APPLICABLE,
        }:
            return MetricEvaluation(name, None, spec.unit, "unavailable", False,
                                    f"Population classification is {spec.population_classification.value}.", spec.metric_spec_id)
        if not spec.approval_references:
            return MetricEvaluation(name, None, spec.unit, "unavailable", False,
                                    "No approval reference is recorded.", spec.metric_spec_id)
        blocker = evidence_blocker(spec, package)
        if blocker:
            return MetricEvaluation(name, None, spec.unit, "unavailable", False, blocker, spec.metric_spec_id)
        calculator = self.calculators.get(spec.metric_spec_id)
        if calculator is None:
            return MetricEvaluation(name, None, spec.unit, "unavailable", False,
                                    "No reviewed calculator is registered for this metric specification.", spec.metric_spec_id)
        try:
            value = calculator(spec, package)
            numeric = Decimal(str(value))
        except (ArithmeticError, InvalidOperation, TypeError, ValueError) as exc:
            return MetricEvaluation(name, None, spec.unit, "unavailable", False,
                                    f"Reviewed calculator returned an invalid numeric value: {exc}", spec.metric_spec_id)
        if not numeric.is_finite():
            return MetricEvaluation(name, None, spec.unit, "unavailable", False,
                                    "Reviewed calculator returned a non-finite value.", spec.metric_spec_id)
        return MetricEvaluation(name, numeric, spec.unit, "confirmed", True,
                                "Approved metric specification passed evidence gates and its registered calculator ran.",
                                spec.metric_spec_id, settled=True)

    def evaluate_secondary(self, request: dict[str, Any], package: CaseEvidencePackage | None = None) -> MetricEvaluation | None:
        metric = (request.get("secondary_metric") or "").strip()
        if not metric:
            return None
        unit = "percent" if request.get("secondary_limit_pct") else None
        limit = Decimal(str(request["secondary_limit_pct"])) if request.get("secondary_limit_pct") not in (None, "") else None
        calculator = self.secondary_calculators.get(metric)
        if calculator is not None and package is not None:
            spec = self.secondary_specs.get((request.get("campaign_id"), metric))
            if spec is None:
                return MetricEvaluation(metric, None, unit, "unavailable", False,
                                        "No approved secondary metric contract matches this campaign and metric.",
                                        operator=request.get("secondary_operator") or None, limit=limit)
            if (spec.execution_readiness != ExecutionReadiness.APPROVED_FOR_CALCULATION
                    or not spec.approval_references):
                return MetricEvaluation(metric, None, unit, "unavailable", False,
                                        "Secondary metric contract is not approved for calculation.",
                                        metric_spec_id=spec.metric_spec_id,
                                        operator=request.get("secondary_operator") or None, limit=limit)
            try:
                result = calculator(request, package)
            except (ArithmeticError, InvalidOperation, TypeError, ValueError) as exc:
                return MetricEvaluation(metric, None, unit, "unavailable", False, f"Secondary calculator failed: {exc}",
                                        operator=request.get("secondary_operator") or None, limit=limit)
            if not isinstance(result, SecondaryCalculation):
                return MetricEvaluation(metric, None, unit, "unavailable", False,
                                        "Secondary calculator must return a validated SecondaryCalculation with source refs and completion gates.",
                                        operator=request.get("secondary_operator") or None, limit=limit)
            try:
                value = Decimal(str(result.value))
            except (ArithmeticError, InvalidOperation, TypeError, ValueError) as exc:
                return MetricEvaluation(metric, None, unit, "unavailable", False,
                                        f"Secondary calculator returned an invalid numeric value: {exc}",
                                        operator=request.get("secondary_operator") or None, limit=limit)
            if (not value.is_finite() or not result.source_refs or not result.settled
                    or not result.definition_accepted or not result.reporting_complete
                    or not result.attribution_complete or not result.measurement_definition_valid
                    or not result.denominator_valid or not result.aggregation_valid):
                return MetricEvaluation(metric, None, unit, "unavailable", False,
                                        "Secondary calculator result did not pass source, settlement, definition, reporting, and attribution gates.",
                                        metric_spec_id=spec.metric_spec_id,
                                        operator=request.get("secondary_operator") or None, limit=limit)
            blocker = secondary_evidence_blocker(spec, request, package, result)
            if blocker:
                return MetricEvaluation(metric, None, unit, "unavailable", False, blocker,
                                        metric_spec_id=spec.metric_spec_id,
                                        operator=request.get("secondary_operator") or None, limit=limit)
            meets = _compare(value, request.get("secondary_operator"), limit)
            return MetricEvaluation(metric, value, unit, "confirmed", True,
                                    result.reason or "Validated secondary calculator passed source gates.",
                                    metric_spec_id=spec.metric_spec_id,
                                    operator=request.get("secondary_operator") or None, limit=limit,
                                    meets_limit=meets, settled=True)
        if metric in REQUEST_EXPLICIT_SECONDARY_FORMULAS:
            reason = ("The request provides numerator/denominator semantics, but secondary reports do not bind rows to "
                      "that definition; settlement is missing or unresolved, window_days has no anchor, and repeated "
                      "reports have no approved selection rule.")
        else:
            reason = "No source-backed numerator/denominator specification is available for this secondary metric."
        return MetricEvaluation(metric, None, unit, "unavailable", False,
                                reason,
                                operator=request.get("secondary_operator") or None, limit=limit)

def secondary_evidence_blocker(spec: Any, request: dict[str, Any], package: CaseEvidencePackage,
                               result: SecondaryCalculation) -> str | None:
    """Re-check calculator claims against the retrieved, cutoff-bounded source rows."""
    cutoff = request.get("as_of")
    selected = tuple(result.source_refs)
    if len(selected) != len(set(selected)):
        return "Secondary source references contain duplicate report IDs."
    all_metric_rows = [r for r in package.secondary_reports if r.metric_name == spec.secondary_metric]
    if not all_metric_rows:
        return "No secondary evidence rows match the approved metric contract."
    if any(r.raw.get("reported_on") is None for r in all_metric_rows):
        return "Secondary evidence contains a report with no reporting date."
    available_ids = {r.source_id for r in all_metric_rows
                     if r.raw.get("reported_on") is not None and r.raw["reported_on"] <= cutoff}
    selected_ids = set(selected)
    if selected_ids != available_ids:
        return "Secondary source references are incomplete or include rows outside the reporting cutoff."
    rows = [r for r in all_metric_rows if r.source_id in selected_ids]
    if len(rows) != len(selected):
        return "Secondary source references do not resolve exactly to retrieved evidence rows."
    delivery_by_id = {d.source_id: d for d in package.deliveries}
    ads_by_id = {a.raw.get("ad_id"): a.raw for a in package.advertisements}
    if any(r.metric_name != spec.secondary_metric for r in rows):
        return "Secondary source linkage does not match the approved metric contract."
    for row in rows:
        if row.case_id != request.get("case_id"):
            return "Secondary evidence is linked to a different request."
        delivery = delivery_by_id.get(row.delivery_id)
        if delivery is None or delivery.case_id != request.get("case_id"):
            return "Secondary evidence has no verified delivery linkage for this request."
        if delivery.raw.get("delivery_date") is None or delivery.raw["delivery_date"] > cutoff:
            return "Secondary evidence is outside the request reporting window."
        ad = ads_by_id.get(delivery.ad_id)
        if ad is None or ad.get("campaign_id") != spec.campaign_id or ad.get("ad_source") != "campaign":
            return "Secondary evidence does not resolve to a campaign-owned ad."
    if any(r.status != EvidenceStatus.CONFIRMED for r in rows):
        return "Secondary evidence is not confirmed."
    if any(r.raw.get("reported_on") is None or r.raw["reported_on"] > cutoff for r in rows):
        return "Secondary evidence was not reported by as_of."
    if any(r.raw.get("settles_on") is None or r.raw["settles_on"] > cutoff for r in rows):
        return "Secondary evidence is not settled by as_of."
    for row in rows:
        if row.raw.get("numerator") is None or row.raw.get("denominator") is None:
            return "Secondary evidence has a missing or non-positive denominator."
        try:
            denominator = Decimal(str(row.raw["denominator"]))
        except (ArithmeticError, InvalidOperation, TypeError, ValueError):
            return "Secondary evidence has an invalid denominator."
        if not denominator.is_finite() or denominator <= 0:
            return "Secondary evidence has a missing or non-positive denominator."
    pairs = [(r.delivery_id, r.metric_name) for r in rows]
    if len(pairs) != len(set(pairs)):
        return "Repeated secondary snapshots lack an approved replacement or additivity rule."
    if spec.measurement_definition_requirements.required and any(
            not r.raw.get("measurement_definition") for r in rows):
        return "Secondary evidence lacks the required measurement definition."
    if spec.aggregation_method.value == "unresolved" or not spec.aggregation_grain:
        return "Secondary aggregation policy is unresolved."
    numerator = sum((Decimal(str(r.raw["numerator"])) for r in rows), Decimal("0"))
    denominator = sum((Decimal(str(r.raw["denominator"])) for r in rows), Decimal("0"))
    expected = numerator / denominator
    if spec.unit == "percent":
        expected *= Decimal("100")
    return_value = Decimal(str(result.value))
    if return_value != expected:
        return "Secondary calculator value does not match the approved aggregation of all source rows."
    return None


def _compare(value: Decimal, operator: str | None, limit: Decimal | None) -> bool | None:
    if operator is None or limit is None:
        return None
    return {"<": value < limit, "<=": value <= limit, "=": value == limit,
            ">=": value >= limit, ">": value > limit}.get(operator)


def evidence_blocker(spec: Any, package: CaseEvidencePackage) -> str | None:
    """Fail closed on source identity, temporal, eligibility, NULL and grain hazards."""
    request = package.request
    if request.get("campaign_id") != spec.campaign_id:
        return "Evidence request campaign_id does not match the metric specification."
    cutoff = request.get("as_of")
    eligible_scope_ids = {s.source_id for s in package.eligible_scopes if s.raw.get("eligible") == 1}
    delivery_by_id = {d.source_id: d for d in package.deliveries}
    if len(delivery_by_id) != len(package.deliveries):
        return "Duplicate delivery IDs were retrieved; delivery-grain inputs cannot be trusted."
    ads_by_id = {a.raw.get("ad_id"): a.raw for a in package.advertisements}
    rows = [r for r in package.outcomes if r.metric_name == spec.success_event]
    if not rows:
        return "No exact success-event evidence was retrieved."
    seen_report_ids: set[str] = set()
    repeated_pairs: set[tuple[str | None, str | None]] = set()
    pair_counts: dict[tuple[str | None, str | None], int] = {}
    for report in rows:
        if report.source_id in seen_report_ids:
            return "Duplicate source report IDs were retrieved."
        seen_report_ids.add(report.source_id)
        pair = (report.delivery_id, report.metric_name)
        pair_counts[pair] = pair_counts.get(pair, 0) + 1
        if report.scope_id not in eligible_scope_ids:
            return f"Outcome {report.source_id} is not linked to an eligible request scope."
        delivery = delivery_by_id.get(report.delivery_id)
        if delivery is None or delivery.scope_id != report.scope_id:
            return f"Outcome {report.source_id} has no verified request delivery relationship."
        if delivery.raw.get("delivery_date") is None or delivery.raw["delivery_date"] > cutoff:
            return f"Delivery for outcome {report.source_id} is unavailable at as_of."
        ad = ads_by_id.get(delivery.ad_id)
        if ad is None or ad.get("campaign_id") != spec.campaign_id or ad.get("ad_source") != "campaign":
            return f"Outcome {report.source_id} does not resolve to a campaign-owned ad."
        if report.raw.get("reported_on") is None or report.raw["reported_on"] > cutoff:
            return f"Outcome {report.source_id} was not available by as_of."
        if report.status != EvidenceStatus.CONFIRMED:
            status = report.status.value if report.status else "unknown"
            return f"Outcome {report.source_id} is {status}, not confirmed and settled by as_of."
        if report.raw.get("settles_on") is None or report.raw["settles_on"] > cutoff:
            return f"Outcome {report.source_id} has no settlement by as_of."
        if report.raw.get("count") is None:
            return f"Outcome {report.source_id} has a NULL count; NULL is not zero."
        if spec.measurement_definition_requirements.required and not report.raw.get("measurement_definition"):
            return f"Outcome {report.source_id} lacks a required measurement_definition."
    repeated_pairs = {pair for pair, count in pair_counts.items() if count > 1}
    if repeated_pairs:
        return "Repeated delivery/event reports need an approved replacement/additivity rule before aggregation."
    window = spec.measurement_window
    if window is None or window.kind == "unresolved" or not window.completion_rule:
        return "Measurement window or completion rule is unresolved."
    if spec.aggregation_method.value == "unresolved" or not spec.aggregation_grain:
        return "Aggregation method or grain is unresolved."
    if not spec.deduplication_key:
        return "A source-defined deduplication key is required but absent."
    if spec.measurement_definition_requirements.required and not spec.measurement_definition_requirements.accepted_definition_keys:
        return "No accepted measurement-definition key is registered for this metric."
    return None
