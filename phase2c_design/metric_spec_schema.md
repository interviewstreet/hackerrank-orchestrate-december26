# Metric Specification Schema

Specification only; use typed discriminated variants (for example dataclasses or Pydantic unions) rather than one loosely interpreted record. A future persisted registry is versioned and immutable per release.

## Common `MetricSpec` fields

| Field | Type | Required | Validation / allowed values | Source |
|---|---|---:|---|---|
| `metric_spec_id` | string | yes | Stable opaque ID; unique within `registry_version`; never derive by lossy concatenation | Registry |
| `metric_type` | enum | yes | `count`, `ratio`, `cost_per_outcome`, `net_fulfilled_units`, `net_contribution`, `funnel_engagement`, or `custom_unresolved` | Explicit classification with source references |
| `metric_role` | enum | yes | `primary`, `secondary_constraint`, `diagnostic`, `financial_parameter`, `experiment_endpoint` | Request/contract |
| `campaign_id` | string or null | conditional | Required for campaign-specific definitions; null only for truly generic specs | Brief/request |
| `objective` | enum/string or null | primary only | One of observed request objective values or a future validated extension; not a formula | Request CSV |
| `success_event` | string or null | outcome role | Exact event ID from request/report; null for non-outcome parameter | Request/outcome table |
| `secondary_metric` | string or null | secondary only | Exact metric ID; must not be populated for primary spec | Request/secondary table |
| `formula_expression` | string or null | conditional | Null unless a formally reviewed expression is executable and side-effect-free | Registry, traced to source/contract |
| `formula_reference` | string or null | conditional | Normative section ID/version when formula is expressed as rules instead of expression | Registry |
| `formula_provenance` | enum | yes | `source_explicit`, `derived_under_contract_candidate`, `unresolved` | Provenance review; candidates are non-executable until approved |
| `source_references` | list of typed refs | yes | Nonempty for all non-generic specs; each has path/table/field or request quote/source ID | Brief, CSV, DB, output contract |
| `numerator_definition` | object/string/null | family-dependent | Specifies field, filters, grain and units; never inferred from metric name | Source/contract |
| `denominator_definition` | object/string/null | family-dependent | Required for ratio and rate; zero/null behavior explicit | Source/contract |
| `unit` | string or null | yes | Controlled unit/currency; unknown must be explicitly null with unresolved reason | Source/approved derivation |
| `optimization_direction` | enum | yes | `minimize`, `maximize`, `target`, `constraint_only`, `none`, `unresolved` | Request objective/brief |
| `aggregation_method` | enum/string | yes | Exact method: `no_aggregation`, `sum_disjoint`, `latest_replacement`, `ratio_of_sums`, `cost_over_outcome`, `custom`, `unresolved`; `custom` requires rule ref | Source/approved contract |
| `aggregation_grain` | enum/string | yes | Such as `report`, `delivery`, `scope`, `arm`, `case`; specify identity keys and grouping order | DB schema/contract |
| `deduplication_key` | list of fields or null | conditional | Required where counting unique people/orders/units; null means unresolved when uniqueness matters | Definition/source |
| `eligible_evidence_sources` | list of source selectors | yes | Table + allowed fields + required filters; no wildcard table joins | DB and contract |
| `measurement_definition_requirements` | object | yes | Exact match/acceptable definition text IDs, optionality rule, missing behavior | Source/contract |
| `attribution_requirements` | object or null | yes | Explicit event linkage/model and window; null only if irrelevant, not unknown | Brief/request/report definition |
| `measurement_window` | object or null | yes | Start/end or duration plus anchor and completeness rule; `window_days` without anchor is unresolved | Request/report/brief |
| `settlement_requirements` | object | yes | Required flag, authoritative field, completion rule, NULL semantics | DB + contract; unresolved when not established |
| `financial_adjustments` | list of typed parameters | yes | Empty only when none applies; each includes amount, currency, per-unit basis, inclusion/exclusion and effective dates | Request quote/structured fields |
| `null_handling` | enum/map | yes | At minimum distinguish missing record, NULL, malformed, and explicit zero | Output contract + contract |
| `zero_handling` | enum/map | yes | Explicit measured zero vs undefined denominator/zero outcomes | Metric family/source contract |
| `comparability_requirements` | object | yes | Required fixed dimensions, window and definition | Problem statement/contract |
| `constraints` | list of typed constraints | yes | Operator from request (`<`, `<=` where supplied), value, unit, source; no rounded threshold decision | Request CSV |
| `unresolved_questions` | list of strings | yes | Empty only after review; unresolved formula requires at least one concrete issue | Review |
| `registry_version` | semver string | yes | Immutable schema/semantic release; change on meaning changes | Registry |

## Typed variants

1. `OutcomeMetricSpec`: requires `success_event`, unit, permitted outcome source, measurement definition, attribution, window, settlement, grain and deduplication policy where outcome uniqueness is implied.
2. `SecondaryConstraintSpec`: requires `secondary_metric`, numerator/denominator definitions, operator/limit binding, window, cohort, settlement and null/zero behavior.
3. `DiagnosticMetricSpec`: requires source event/field, explicit labeling as non-objective and comparability caveat; must not drive primary selection unless request explicitly promotes it.
4. `FinancialParameterSpec`: separate object with `parameter_id`, kind, `amount`, currency, unit basis, target SKU/order/cohort, effective/reported dates, whether it already includes return/credit/media cost, exact source quote, and provenance. It is not a computed metric.
5. `ExperimentMetricSpec`: references endpoint spec and comparison/arm IDs; additionally requires assignment method, changed element, held-fixed dimensions and report availability. `reported_on` alone does not prove the experiment endpoint settled.

## Validation invariants

- `source_explicit` means the source states the formula core; unresolved source-selection, deduplication, window or eligibility questions may still block execution and must remain listed.
- A `derived_under_contract_candidate` record references the proposed derivation and source fields, and remains non-executable until its rule and missing aggregation/eligibility requirements are approved.
- `unresolved` cannot carry an executable formula.
- Primary and secondary specs are separate records, even when their field names overlap.
- Financial terms never overwrite campaign defaults; preserve the original and resolved request-specific value with source provenance.
- Every metric result must retain the spec ID/version and source report IDs; no aggregation may drop lineage.
