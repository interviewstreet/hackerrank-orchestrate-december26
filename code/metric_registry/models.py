"""Pydantic models for typed, versioned metric registry specifications."""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from enum import Enum
from typing import Annotated, Literal, Union

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from .identifiers import generate_metric_spec_id, identity_format_version_from_id


NonEmpty = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
SemVer = Annotated[
    str,
    StringConstraints(pattern=r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$"),
]
_SAFE_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


class FrozenModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, validate_default=True)


class MetricType(str, Enum):
    COUNT = "count"
    RATIO = "ratio"
    COST_PER_OUTCOME = "cost_per_outcome"
    NET_FULFILLED_UNITS = "net_fulfilled_units"
    NET_CONTRIBUTION = "net_contribution"
    FUNNEL_ENGAGEMENT = "funnel_engagement"
    CUSTOM_UNRESOLVED = "custom_unresolved"
    FINANCIAL_PARAMETER = "financial_parameter"


class FormulaProvenance(str, Enum):
    SOURCE_EXPLICIT = "source_explicit"
    DERIVED_UNDER_CONTRACT = "derived_under_contract"
    UNRESOLVED = "unresolved"


class PopulationClassification(str, Enum):
    SOURCE_EXPLICIT = "source_explicit"
    DERIVED_UNDER_CONTRACT_CANDIDATE = "derived_under_contract_candidate"
    UNRESOLVED = "unresolved"
    DIAGNOSTIC_ONLY = "diagnostic_only"
    NOT_APPLICABLE = "not_applicable"


class ExecutionReadiness(str, Enum):
    BLOCKED = "blocked"
    REQUIRES_SOURCE_LINKAGE = "requires_source_linkage"
    REQUIRES_CONTRACT_APPROVAL = "requires_contract_approval"
    APPROVED_FOR_CALCULATION = "approved_for_calculation"


class OptimizationDirection(str, Enum):
    MINIMIZE = "minimize"
    MAXIMIZE = "maximize"
    TARGET = "target"
    CONSTRAINT_ONLY = "constraint_only"
    NONE = "none"
    UNRESOLVED = "unresolved"


class AggregationMethod(str, Enum):
    NO_AGGREGATION = "no_aggregation"
    SUM_DISJOINT = "sum_disjoint"
    LATEST_REPLACEMENT = "latest_replacement"
    RATIO_OF_SUMS = "ratio_of_sums"
    COST_OVER_OUTCOME = "cost_over_outcome"
    CUSTOM = "custom"
    UNRESOLVED = "unresolved"


_ALLOWED_AGGREGATIONS: dict[MetricType, frozenset[AggregationMethod]] = {
    MetricType.COUNT: frozenset({
        AggregationMethod.NO_AGGREGATION, AggregationMethod.SUM_DISJOINT,
        AggregationMethod.LATEST_REPLACEMENT, AggregationMethod.CUSTOM, AggregationMethod.UNRESOLVED,
    }),
    MetricType.RATIO: frozenset({
        AggregationMethod.NO_AGGREGATION, AggregationMethod.RATIO_OF_SUMS,
        AggregationMethod.CUSTOM, AggregationMethod.UNRESOLVED,
    }),
    MetricType.COST_PER_OUTCOME: frozenset({
        AggregationMethod.NO_AGGREGATION, AggregationMethod.COST_OVER_OUTCOME,
        AggregationMethod.CUSTOM, AggregationMethod.UNRESOLVED,
    }),
    MetricType.NET_FULFILLED_UNITS: frozenset({
        AggregationMethod.NO_AGGREGATION, AggregationMethod.SUM_DISJOINT,
        AggregationMethod.LATEST_REPLACEMENT, AggregationMethod.CUSTOM, AggregationMethod.UNRESOLVED,
    }),
    MetricType.NET_CONTRIBUTION: frozenset({
        AggregationMethod.NO_AGGREGATION, AggregationMethod.SUM_DISJOINT,
        AggregationMethod.LATEST_REPLACEMENT, AggregationMethod.CUSTOM, AggregationMethod.UNRESOLVED,
    }),
    MetricType.FUNNEL_ENGAGEMENT: frozenset({
        AggregationMethod.NO_AGGREGATION, AggregationMethod.SUM_DISJOINT,
        AggregationMethod.LATEST_REPLACEMENT, AggregationMethod.RATIO_OF_SUMS,
        AggregationMethod.CUSTOM, AggregationMethod.UNRESOLVED,
    }),
    MetricType.CUSTOM_UNRESOLVED: frozenset({AggregationMethod.UNRESOLVED}),
    MetricType.FINANCIAL_PARAMETER: frozenset({AggregationMethod.NO_AGGREGATION}),
}


class ConstraintOperator(str, Enum):
    LT = "<"
    LTE = "<="
    EQ = "="
    GTE = ">="
    GT = ">"


class SourceReferenceBase(FrozenModel):
    source_kind: str


class CampaignBriefReference(SourceReferenceBase):
    source_kind: Literal["campaign_brief"]
    path: NonEmpty
    section: NonEmpty
    quote: str | None = None


class RequestQuestionReference(SourceReferenceBase):
    source_kind: Literal["request_question"]
    path: NonEmpty
    case_id: NonEmpty
    field_name: Literal["question"] = "question"
    span_start: int = Field(ge=0)
    span_end: int = Field(gt=0)
    quote: str = Field(min_length=1)

    @model_validator(mode="after")
    def span_matches_quote_length(self) -> RequestQuestionReference:
        if self.span_end - self.span_start != len(self.quote):
            raise ValueError("question quote span length must equal the quote's character length")
        return self


class CSVFieldReference(SourceReferenceBase):
    source_kind: Literal["csv_field"]
    path: NonEmpty
    row_key_field: NonEmpty
    row_key: NonEmpty
    field_name: NonEmpty
    expected_value: str

    @model_validator(mode="after")
    def safe_column_names(self) -> CSVFieldReference:
        for name in (self.row_key_field, self.field_name):
            if not _SAFE_NAME.fullmatch(name):
                raise ValueError(f"unsafe CSV field name: {name!r}")
        return self


class DatabaseKey(FrozenModel):
    field: NonEmpty
    value: NonEmpty

    @model_validator(mode="after")
    def safe_field_name(self) -> DatabaseKey:
        if not _SAFE_NAME.fullmatch(self.field):
            raise ValueError(f"unsafe SQLite key field: {self.field!r}")
        return self


class SQLiteRecordReference(SourceReferenceBase):
    source_kind: Literal["sqlite_record"]
    database_path: NonEmpty
    table: NonEmpty
    record_key: tuple[DatabaseKey, ...] = Field(min_length=1)
    report_id: str | None = None

    @model_validator(mode="after")
    def safe_table_and_report_id(self) -> SQLiteRecordReference:
        if not _SAFE_NAME.fullmatch(self.table):
            raise ValueError(f"unsafe SQLite table name: {self.table!r}")
        names = [key.field for key in self.record_key]
        if len(names) != len(set(names)):
            raise ValueError("SQLite record key fields must be unique")
        if self.report_id is not None:
            matching = [key.value for key in self.record_key if key.field == "report_id"]
            if matching != [self.report_id]:
                raise ValueError("report_id must match the report_id key in record_key")
        return self


class ContractDocumentReference(SourceReferenceBase):
    source_kind: Literal["contract_document"]
    path: NonEmpty
    section: NonEmpty


class DerivationRuleReference(SourceReferenceBase):
    source_kind: Literal["derivation_rule"]
    rule_id: NonEmpty
    version: SemVer
    approved: bool
    approval_reference: ContractDocumentReference


SourceReference = Annotated[
    Union[
        CampaignBriefReference,
        RequestQuestionReference,
        CSVFieldReference,
        SQLiteRecordReference,
        ContractDocumentReference,
        DerivationRuleReference,
    ],
    Field(discriminator="source_kind"),
]


class EvidenceSourceSelector(FrozenModel):
    database_path: NonEmpty
    table: NonEmpty
    fields: tuple[NonEmpty, ...] = Field(min_length=1)
    required_filters: tuple[NonEmpty, ...] = ()

    @model_validator(mode="after")
    def safe_identifiers(self) -> EvidenceSourceSelector:
        if not _SAFE_NAME.fullmatch(self.table):
            raise ValueError(f"unsafe table name: {self.table!r}")
        if any(not _SAFE_NAME.fullmatch(name) for name in self.fields):
            raise ValueError("evidence source fields must be simple identifiers")
        return self


class MeasurementDefinitionRequirements(FrozenModel):
    required: bool
    accepted_definition_keys: tuple[NonEmpty, ...] = ()
    missing_behavior: Literal["block_confirmed", "unavailable", "not_applicable"]


class AttributionRequirements(FrozenModel):
    required: bool
    model: str | None = None
    window: str | None = None

    @model_validator(mode="after")
    def required_attribution_is_described(self) -> AttributionRequirements:
        if self.required and not (self.model and self.window):
            raise ValueError("required attribution needs both a model and a window")
        return self


class MeasurementWindow(FrozenModel):
    kind: Literal["anchored_interval", "duration", "not_applicable", "unresolved"]
    start_anchor: str | None = None
    end_anchor: str | None = None
    duration_days: int | None = Field(default=None, gt=0)
    completion_rule: str | None = None

    @model_validator(mode="after")
    def window_has_required_bounds(self) -> MeasurementWindow:
        if self.kind == "anchored_interval" and not (self.start_anchor and self.end_anchor and self.completion_rule):
            raise ValueError("anchored intervals require start, end and completion rule")
        if self.kind == "duration" and not (self.duration_days and self.start_anchor and self.completion_rule):
            raise ValueError("duration windows require days, start anchor and completion rule")
        if self.kind == "not_applicable" and any((self.start_anchor, self.end_anchor, self.duration_days, self.completion_rule)):
            raise ValueError("not_applicable windows cannot carry bounds or a completion rule")
        return self


class SettlementRequirements(FrozenModel):
    required: bool
    authoritative_field: str | None = None
    completion_rule: str | None = None
    null_behavior: Literal["unknown", "unavailable", "not_applicable"]

    @model_validator(mode="after")
    def required_settlement_is_described(self) -> SettlementRequirements:
        if self.required and not (self.authoritative_field and self.completion_rule):
            raise ValueError("required settlement needs an authoritative field and completion rule")
        if self.required and self.null_behavior == "not_applicable":
            raise ValueError("required settlement cannot use not_applicable null behavior")
        if not self.required and self.null_behavior != "not_applicable":
            raise ValueError("settlement that is not required must use not_applicable null behavior")
        return self


class FinancialAdjustment(FrozenModel):
    parameter_id: NonEmpty
    kind: NonEmpty
    amount: Decimal | None = None
    currency: str | None = None
    unit_basis: str | None = None
    target: str | None = None
    effective_from: str | None = None
    effective_to: str | None = None
    included_components: tuple[NonEmpty, ...] = ()
    excluded_components: tuple[NonEmpty, ...] = ()
    source_references: tuple[SourceReference, ...] = ()

    @model_validator(mode="after")
    def currency_code_is_valid(self) -> FinancialAdjustment:
        if self.currency is not None and not re.fullmatch(r"[A-Z]{3}", self.currency):
            raise ValueError("currency must be a three-letter uppercase code")
        return self


class NullHandling(FrozenModel):
    missing_record: Literal["unavailable", "insufficient_evidence"] = "unavailable"
    null_value: Literal["unavailable", "insufficient_evidence"] = "unavailable"
    malformed_value: Literal["unavailable", "insufficient_evidence"] = "unavailable"
    explicit_zero: Literal["preserve", "undefined", "not_applicable"] = "preserve"


class ZeroHandling(FrozenModel):
    zero_outcomes: Literal["preserve", "undefined", "unavailable", "not_applicable"] = "preserve"
    zero_denominator: Literal["unavailable", "unresolved", "not_applicable"] = "unavailable"


class ComparabilityRequirements(FrozenModel):
    dimensions: tuple[NonEmpty, ...] = ()
    causal_claim_allowed: bool = False
    caveat: str | None = None


class MetricConstraint(FrozenModel):
    name: NonEmpty
    operator: ConstraintOperator
    limit: Decimal
    unit: NonEmpty
    source_references: tuple[SourceReference, ...] = Field(min_length=1)


class MetricSpec(FrozenModel):
    """Common, immutable fields shared by each discriminated specification."""

    metric_spec_id: str = Field(pattern=r"^ms(?:-v2)?-[a-z_]+-[0-9a-f]{64}$")
    metric_type: MetricType
    metric_role: Literal[
        "primary", "secondary_constraint", "diagnostic", "financial_parameter", "experiment_endpoint"
    ]
    campaign_id: str | None = None
    objective: str | None = None
    success_event: str | None = None
    secondary_metric: str | None = None
    metric_definition_key: NonEmpty
    specification_version: SemVer = "1.0.0"
    formula_expression: str | None = None
    formula_reference: str | None = None
    formula_provenance: FormulaProvenance | None
    population_classification: PopulationClassification
    execution_readiness: ExecutionReadiness
    source_references: tuple[SourceReference, ...] = Field(min_length=1)
    numerator_definition: str | None = None
    denominator_definition: str | None = None
    unit: str | None = None
    optimization_direction: OptimizationDirection = OptimizationDirection.UNRESOLVED
    aggregation_method: AggregationMethod = AggregationMethod.UNRESOLVED
    aggregation_grain: str | None = None
    deduplication_key: tuple[NonEmpty, ...] | None = None
    eligible_evidence_sources: tuple[EvidenceSourceSelector, ...] = ()
    measurement_definition_requirements: MeasurementDefinitionRequirements = Field(
        default_factory=lambda: MeasurementDefinitionRequirements(
            required=False, missing_behavior="not_applicable"
        )
    )
    attribution_requirements: AttributionRequirements | None = None
    measurement_window: MeasurementWindow | None = None
    settlement_requirements: SettlementRequirements = Field(
        default_factory=lambda: SettlementRequirements(required=False, null_behavior="not_applicable")
    )
    financial_adjustments: tuple[FinancialAdjustment, ...] = ()
    null_handling: NullHandling = Field(default_factory=NullHandling)
    zero_handling: ZeroHandling = Field(default_factory=ZeroHandling)
    comparability_requirements: ComparabilityRequirements = Field(default_factory=ComparabilityRequirements)
    constraints: tuple[MetricConstraint, ...] = ()
    unresolved_questions: tuple[NonEmpty, ...] = ()
    approval_references: tuple[SourceReference, ...] = ()
    registry_version: SemVer

    @model_validator(mode="after")
    def validate_common_gates(self) -> MetricSpec:
        if type(self) is MetricSpec:
            raise ValueError("instantiate a role-specific MetricSpec variant, not the common base")
        identity_format_version = identity_format_version_from_id(self.metric_spec_id)
        expected_id = generate_metric_spec_id(
            self.model_dump(mode="python"),
            identity_format_version=identity_format_version,
        )
        if self.metric_spec_id != expected_id:
            raise ValueError(f"metric_spec_id does not match stable identity; expected {expected_id}")

        if self.aggregation_method not in _ALLOWED_AGGREGATIONS[self.metric_type]:
            raise ValueError(
                f"aggregation_method {self.aggregation_method.value!r} is incompatible with metric_type {self.metric_type.value!r}"
            )
        if self.aggregation_method == AggregationMethod.CUSTOM and not self.formula_reference:
            raise ValueError("custom aggregation requires formula_reference")
        if self.metric_type == MetricType.CUSTOM_UNRESOLVED and self.execution_readiness == ExecutionReadiness.APPROVED_FOR_CALCULATION:
            raise ValueError("custom_unresolved cannot be approved for calculation")
        if (
            self.formula_provenance == FormulaProvenance.UNRESOLVED
            and self.execution_readiness == ExecutionReadiness.REQUIRES_SOURCE_LINKAGE
        ):
            raise ValueError("unresolved formula cannot use requires_source_linkage")
        if (
            self.execution_readiness == ExecutionReadiness.APPROVED_FOR_CALCULATION
            and self.metric_role in {"primary", "secondary_constraint", "experiment_endpoint"}
            and self.population_classification in {
                PopulationClassification.UNRESOLVED,
                PopulationClassification.DIAGNOSTIC_ONLY,
                PopulationClassification.NOT_APPLICABLE,
            }
        ):
            raise ValueError("approved outcome endpoints need a resolved, non-diagnostic population")

        if self.metric_role != "financial_parameter" and self.formula_provenance is None:
            raise ValueError("metric results require formula_provenance")
        if self.formula_provenance == FormulaProvenance.UNRESOLVED:
            if self.formula_expression is not None or self.formula_reference is not None:
                raise ValueError("unresolved formula cannot contain an executable formula or formula reference")
            if self.execution_readiness == ExecutionReadiness.APPROVED_FOR_CALCULATION:
                raise ValueError("unresolved formula cannot be approved for calculation")
        if self.formula_provenance == FormulaProvenance.SOURCE_EXPLICIT:
            if not (self.formula_expression or self.formula_reference):
                raise ValueError("source_explicit provenance needs its source-stated formula core")
            if self.metric_type in {MetricType.RATIO, MetricType.COST_PER_OUTCOME} and not (
                self.numerator_definition and self.denominator_definition
            ):
                raise ValueError("source_explicit ratio/cost formulas need numerator and denominator definitions")
        if self.execution_readiness == ExecutionReadiness.BLOCKED and not self.unresolved_questions:
            raise ValueError("blocked specifications must state at least one blocking reason")
        if self.execution_readiness in {
            ExecutionReadiness.REQUIRES_SOURCE_LINKAGE,
            ExecutionReadiness.REQUIRES_CONTRACT_APPROVAL,
        } and not self.unresolved_questions:
            raise ValueError("non-approved specifications must list their remaining requirements")
        if self.execution_readiness == ExecutionReadiness.REQUIRES_CONTRACT_APPROVAL:
            if self.population_classification != PopulationClassification.DERIVED_UNDER_CONTRACT_CANDIDATE:
                raise ValueError("requires_contract_approval is reserved for a derivation candidate")
        if self.population_classification == PopulationClassification.DERIVED_UNDER_CONTRACT_CANDIDATE:
            if (
                self.execution_readiness == ExecutionReadiness.REQUIRES_CONTRACT_APPROVAL
                and self.formula_provenance != FormulaProvenance.UNRESOLVED
            ):
                raise ValueError("a derivation candidate stays unresolved until its rule is approved")
            if self.execution_readiness == ExecutionReadiness.APPROVED_FOR_CALCULATION:
                approved_rule = any(
                    isinstance(ref, DerivationRuleReference) and ref.approved
                    for ref in self.approval_references
                )
                if self.formula_provenance != FormulaProvenance.DERIVED_UNDER_CONTRACT or not approved_rule:
                    raise ValueError("a candidate requires an explicitly approved derivation before calculation")
        if self.formula_provenance == FormulaProvenance.DERIVED_UNDER_CONTRACT:
            has_approved_rule = any(
                isinstance(ref, DerivationRuleReference) and ref.approved
                for ref in self.approval_references
            )
            if not has_approved_rule:
                raise ValueError("derived_under_contract provenance requires a versioned approved derivation reference")

        if (
            self.metric_role == "financial_parameter"
            and self.execution_readiness == ExecutionReadiness.APPROVED_FOR_CALCULATION
        ):
            raise ValueError("financial parameters are values, not executable metric results")

        if self.execution_readiness == ExecutionReadiness.APPROVED_FOR_CALCULATION:
            if self.unresolved_questions:
                raise ValueError("approved specifications cannot retain unresolved questions")
            if self.formula_provenance not in {
                FormulaProvenance.SOURCE_EXPLICIT,
                FormulaProvenance.DERIVED_UNDER_CONTRACT,
            }:
                raise ValueError("approved specifications need source_explicit or approved derived provenance")
            if not (self.formula_expression or self.formula_reference):
                raise ValueError("approved specifications need a formula expression or normative formula reference")
            if not self.approval_references:
                raise ValueError("approved specifications need approval references")
            if self.formula_provenance == FormulaProvenance.SOURCE_EXPLICIT and not any(
                isinstance(ref, ContractDocumentReference) for ref in self.approval_references
            ):
                raise ValueError("source_explicit approval needs a contract document reference")
            if self.metric_role != "financial_parameter":
                if not self.unit or not self.aggregation_grain:
                    raise ValueError("approved metrics need unit and aggregation grain")
                if self.aggregation_method == AggregationMethod.UNRESOLVED:
                    raise ValueError("approved metrics need an approved aggregation method")
                if not self.eligible_evidence_sources:
                    raise ValueError("approved metrics need explicit eligible evidence sources")
                if self.measurement_definition_requirements.required and not self.measurement_definition_requirements.accepted_definition_keys:
                    raise ValueError("approved metrics need accepted measurement definitions")
                if self.measurement_window is None or self.measurement_window.kind == "unresolved":
                    raise ValueError("approved metrics need an explicit, resolved measurement window")
                if (
                    self.metric_role in {"primary", "secondary_constraint", "experiment_endpoint"}
                    and self.measurement_window.kind == "not_applicable"
                ):
                    raise ValueError("approved temporal metrics require an applicable measurement window")
                if self.settlement_requirements.required and not self.settlement_requirements.completion_rule:
                    raise ValueError("approved metrics need a settlement completion rule")
        return self


class OutcomeMetricSpec(MetricSpec):
    metric_role: Literal["primary"]
    objective: NonEmpty
    success_event: NonEmpty

    @model_validator(mode="after")
    def primary_fields_are_separate(self) -> OutcomeMetricSpec:
        if self.metric_type == MetricType.FINANCIAL_PARAMETER:
            raise ValueError("primary outcomes cannot use the financial_parameter metric type")
        if self.secondary_metric is not None:
            raise ValueError("primary outcome specs cannot contain secondary_metric")
        if self.constraints:
            raise ValueError("primary outcome specs cannot absorb secondary request constraints")
        if self.population_classification == PopulationClassification.NOT_APPLICABLE:
            raise ValueError("primary outcomes cannot be classified not_applicable")
        if self.metric_type in {MetricType.RATIO, MetricType.COST_PER_OUTCOME} and not (
            self.numerator_definition and self.denominator_definition
        ) and self.formula_provenance != FormulaProvenance.UNRESOLVED:
            raise ValueError("ratio/cost specs with a supported formula need numerator and denominator definitions")
        if self.execution_readiness == ExecutionReadiness.APPROVED_FOR_CALCULATION:
            if self.measurement_definition_requirements.required is False:
                raise ValueError("approved primary outcomes must state their measurement-definition requirement")
            if self.attribution_requirements is None:
                raise ValueError("approved primary outcomes need an explicit attribution requirement")
            if not self.settlement_requirements.required:
                raise ValueError("approved primary outcomes need an explicit settlement requirement")
            if self.metric_type == MetricType.COUNT and not self.deduplication_key:
                raise ValueError("approved unique-count specs need a deduplication key")
            if self.metric_type == MetricType.COST_PER_OUTCOME and not self.deduplication_key:
                raise ValueError("approved cost-per-outcome specs need a denominator deduplication key")
            if self.metric_type == MetricType.NET_FULFILLED_UNITS and not self.numerator_definition:
                raise ValueError("approved net-fulfilled-units specs need an explicit qualifying-unit numerator")
            if self.metric_type == MetricType.NET_CONTRIBUTION:
                if not self.numerator_definition:
                    raise ValueError("approved net_contribution needs an explicit component definition")
                if not (self.financial_adjustments or self.formula_reference):
                    raise ValueError("approved net_contribution needs typed adjustments or a normative formula reference")
        return self


class SecondaryConstraintSpec(MetricSpec):
    metric_role: Literal["secondary_constraint"]
    secondary_metric: NonEmpty

    @model_validator(mode="after")
    def secondary_fields_are_separate(self) -> SecondaryConstraintSpec:
        if self.metric_type not in {MetricType.RATIO, MetricType.CUSTOM_UNRESOLVED}:
            raise ValueError("secondary constraints must be ratio or custom_unresolved metrics")
        if self.objective is not None or self.success_event is not None:
            raise ValueError("secondary constraints must remain separate from primary objective/event fields")
        if self.population_classification == PopulationClassification.NOT_APPLICABLE:
            raise ValueError("a secondary constraint cannot be classified not_applicable")
        if not self.constraints:
            raise ValueError("secondary constraints require request operator/limit information")
        constraint_names = [constraint.name for constraint in self.constraints]
        if len(constraint_names) != len(set(constraint_names)):
            raise ValueError("secondary constraint names must be unique")
        if self.execution_readiness == ExecutionReadiness.APPROVED_FOR_CALCULATION:
            if not (self.numerator_definition and self.denominator_definition):
                raise ValueError("approved secondary ratios need numerator and denominator definitions")
            if not self.deduplication_key:
                raise ValueError("approved secondary ratios need an explicit aggregation/deduplication key")
            if not self.settlement_requirements.required:
                raise ValueError("approved secondary constraints need an explicit settlement requirement")
            if self.attribution_requirements is None:
                raise ValueError("approved secondary constraints need an explicit attribution requirement")
            if not any(selector.required_filters for selector in self.eligible_evidence_sources):
                raise ValueError("approved secondary constraints need explicit cohort/evidence filters")
        for constraint in self.constraints:
            operator_refs = [
                ref for ref in constraint.source_references
                if isinstance(ref, CSVFieldReference) and ref.field_name.lower().endswith("operator")
            ]
            limit_refs = [
                ref for ref in constraint.source_references
                if isinstance(ref, CSVFieldReference) and "limit" in ref.field_name.lower()
            ]
            for ref in operator_refs:
                if ref.expected_value != constraint.operator.value:
                    raise ValueError("constraint operator does not match its CSV source")
            for ref in limit_refs:
                try:
                    source_limit = Decimal(ref.expected_value)
                except InvalidOperation as exc:
                    raise ValueError("constraint limit source is not numeric") from exc
                if source_limit != constraint.limit:
                    raise ValueError("constraint limit does not match its CSV source")
                if ref.field_name.lower().endswith("_pct") and constraint.unit.lower() not in {"percent", "%"}:
                    raise ValueError("percentage limit source requires a percent constraint unit")
            if self.execution_readiness == ExecutionReadiness.APPROVED_FOR_CALCULATION:
                operator_rows = {(ref.path, ref.row_key_field, ref.row_key) for ref in operator_refs}
                limit_rows = {(ref.path, ref.row_key_field, ref.row_key) for ref in limit_refs}
                if not operator_refs or not limit_refs or not operator_rows.intersection(limit_rows):
                    raise ValueError("approved constraints need operator and limit CSV fields from the same request row")
        return self


class DiagnosticMetricSpec(MetricSpec):
    metric_role: Literal["diagnostic"]
    diagnostic_source: NonEmpty
    is_objective: bool = False
    promotion_reference: RequestQuestionReference | None = None

    @model_validator(mode="after")
    def diagnostic_stays_non_objective_without_request(self) -> DiagnosticMetricSpec:
        if self.metric_type == MetricType.FINANCIAL_PARAMETER:
            raise ValueError("diagnostics cannot use the financial_parameter metric type")
        if self.is_objective:
            if self.promotion_reference is None:
                raise ValueError("a diagnostic promoted to objective needs a request source reference")
            if not self.objective:
                raise ValueError("a promoted diagnostic needs an objective identifier")
            if self.population_classification == PopulationClassification.DIAGNOSTIC_ONLY:
                raise ValueError("a request-promoted diagnostic cannot remain diagnostic_only")
            if (
                self.execution_readiness == ExecutionReadiness.APPROVED_FOR_CALCULATION
                and self.population_classification in {
                    PopulationClassification.UNRESOLVED,
                    PopulationClassification.NOT_APPLICABLE,
                }
            ):
                raise ValueError("an approved promoted diagnostic needs a resolved population")
        elif self.population_classification != PopulationClassification.DIAGNOSTIC_ONLY:
            raise ValueError("non-objective diagnostics must use diagnostic_only population classification")
        elif self.objective is not None or self.success_event is not None:
            raise ValueError("non-objective diagnostics cannot carry primary objective/event identity")
        if not self.is_objective and not self.comparability_requirements.caveat:
            raise ValueError("diagnostic-only metrics need an explicit comparability caveat")
        if self.secondary_metric is not None:
            raise ValueError("diagnostic identity cannot be merged with a secondary metric")
        return self


class FinancialParameterSpec(MetricSpec):
    metric_role: Literal["financial_parameter"]
    formula_provenance: None = None
    parameter_id: NonEmpty
    parameter_scope: Literal["campaign", "request"]
    case_id: str | None = None
    parameter_kind: NonEmpty
    amount: Decimal
    currency: Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")]
    unit_basis: NonEmpty
    target: NonEmpty
    effective_from: str | None = None
    effective_to: str | None = None
    reported_on: str | None = None
    included_components: tuple[NonEmpty, ...] = ()
    excluded_components: tuple[NonEmpty, ...] = ()

    @model_validator(mode="after")
    def financial_parameter_is_not_a_metric_result(self) -> FinancialParameterSpec:
        if self.metric_type != MetricType.FINANCIAL_PARAMETER:
            raise ValueError("financial parameters must use metric_type=financial_parameter")
        if self.population_classification != PopulationClassification.NOT_APPLICABLE:
            raise ValueError("financial parameters use not_applicable population classification")
        if self.execution_readiness != ExecutionReadiness.BLOCKED:
            raise ValueError("financial parameters are values, not executable metric results")
        if self.parameter_scope == "request" and not self.case_id:
            raise ValueError("request-scoped financial parameters require case_id")
        if self.parameter_scope == "campaign" and self.case_id is not None:
            raise ValueError("campaign-scoped parameter cannot carry case_id")
        if any((self.objective, self.success_event, self.secondary_metric, self.formula_expression, self.formula_reference)):
            raise ValueError("financial parameters cannot carry metric formulas or metric identity fields")
        if self.numerator_definition is not None or self.denominator_definition is not None:
            raise ValueError("financial parameters do not have numerator or denominator definitions")
        if self.constraints or self.eligible_evidence_sources:
            raise ValueError("financial parameters are not metric constraints or evidence selectors")
        return self


class ExperimentMetricSpec(MetricSpec):
    metric_role: Literal["experiment_endpoint"]
    endpoint_metric_spec_id: NonEmpty
    comparison_id: NonEmpty
    arm_id: NonEmpty
    delivery_id: NonEmpty
    assignment_method: NonEmpty
    changed_elements: tuple[NonEmpty, ...] = Field(min_length=1)
    held_fixed: tuple[NonEmpty, ...] = ()

    @model_validator(mode="after")
    def experiment_endpoint_has_context(self) -> ExperimentMetricSpec:
        if self.metric_type == MetricType.FINANCIAL_PARAMETER:
            raise ValueError("experiment endpoints cannot use financial_parameter metric type")
        if (self.secondary_metric is None) == (self.success_event is None):
            raise ValueError("an experiment endpoint must identify exactly one primary or secondary metric")
        if self.success_event is not None and self.objective is None:
            raise ValueError("a primary experiment endpoint needs its objective")
        if self.secondary_metric is not None and (self.objective is not None or self.success_event is not None):
            raise ValueError("a secondary experiment endpoint cannot carry primary objective fields")
        matches_source = any(
            isinstance(ref, SQLiteRecordReference)
            and ref.table == "ab_tests"
            and {key.field: key.value for key in ref.record_key}.get("comparison_id") == self.comparison_id
            and {key.field: key.value for key in ref.record_key}.get("arm_id") == self.arm_id
            and {key.field: key.value for key in ref.record_key}.get("delivery_id") == self.delivery_id
            for ref in self.source_references
        )
        if not matches_source:
            raise ValueError("experiment context does not match a cited ab_tests row")
        return self


MetricSpecType = Annotated[
    Union[
        OutcomeMetricSpec,
        SecondaryConstraintSpec,
        DiagnosticMetricSpec,
        FinancialParameterSpec,
        ExperimentMetricSpec,
    ],
    Field(discriminator="metric_role"),
]


class RegistryVersion(FrozenModel):
    schema_version: SemVer
    registry_version: SemVer
    released: bool


class MetricRegistry(FrozenModel):
    version: RegistryVersion
    specifications: tuple[MetricSpecType, ...] = Field(min_length=1)

    @property
    def registry_version(self) -> str:
        return self.version.registry_version

    @model_validator(mode="after")
    def validate_registry_integrity(self) -> MetricRegistry:
        ids = [spec.metric_spec_id for spec in self.specifications]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate metric_spec_id in registry")
        if any(spec.registry_version != self.version.registry_version for spec in self.specifications):
            raise ValueError("each metric specification registry_version must match the registry version")
        by_id = {spec.metric_spec_id: spec for spec in self.specifications}
        for spec in self.specifications:
            if isinstance(spec, ExperimentMetricSpec):
                endpoint = by_id.get(spec.endpoint_metric_spec_id)
                if endpoint is None:
                    raise ValueError(f"experiment endpoint references missing metric spec {spec.endpoint_metric_spec_id}")
                if not isinstance(endpoint, (OutcomeMetricSpec, SecondaryConstraintSpec)):
                    raise ValueError("experiment endpoint must reference an outcome or secondary specification")
                if endpoint.campaign_id != spec.campaign_id or endpoint.metric_type != spec.metric_type:
                    raise ValueError("experiment endpoint campaign and metric_type must match its endpoint spec")
                if (
                    endpoint.objective != spec.objective
                    or endpoint.success_event != spec.success_event
                    or endpoint.secondary_metric != spec.secondary_metric
                ):
                    raise ValueError("experiment endpoint identity must match its referenced endpoint spec")
                if (
                    spec.execution_readiness == ExecutionReadiness.APPROVED_FOR_CALCULATION
                    and endpoint.execution_readiness != ExecutionReadiness.APPROVED_FOR_CALCULATION
                ):
                    raise ValueError("experiment spec cannot be calculation-ready while its endpoint is blocked")
        return self
