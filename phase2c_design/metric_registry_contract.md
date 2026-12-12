# Metric Registry Contract

Status: specification only. This contract defines what a future Phase 2C-C implementation may execute. It does not authorize assumptions to fill incomplete source definitions.

## 1. Registry purpose and identity

The registry resolves a request into distinct metric specifications and request parameters. A single request can require one primary objective metric, one secondary constraint metric, several diagnostics, financial adjustments, and experimental readouts. Do not represent these as one overloaded metric row.

Recommended metric identity is a typed, normalized key:

```text
metric_role
+ campaign_id (when campaign-specific)
+ objective (primary only; nullable for other roles)
+ success_event (primary/outcome metric when applicable)
+ secondary_metric (secondary only)
+ metric_definition_key (exact event/metric definition or explicit UNRESOLVED key)
+ specification_version
```

`campaign_id + objective + success_event + secondary_metric` is not a universal identity: it combines two separate metrics, gives diagnostics and financial terms no place, and can conflate requests whose terms, windows, thresholds, attribution or signed economics differ. Request-specific parameters belong in a separate resolved-parameter object referenced by the metric specification. Request ID is provenance/context, not a reusable metric identity component.

| Type | Required identity components | Inappropriate or optional components |
|---|---|---|
| Primary objective metric | role, objective, exact success_event, metric definition key; campaign context if the definition is campaign-specific | secondary_metric is inappropriate; request terms are separate |
| Secondary constraint metric | role, exact secondary_metric, unit/definition key; campaign context where specific | primary objective and success_event are not identity fields |
| Supporting diagnostic | role, exact source event/stage/field and definition key | success_event may be absent; do not elevate diagnostic to objective implicitly |
| Financial adjustment parameter | parameter kind, currency/unit, value provenance, effective interval and target population/SKU | not a metric result; no outcome event required |
| Experimental/comparative metric | metric role plus exact arm/comparison and endpoint definition; experiment design ID | comparison ID is context, not a formula identity; do not infer causal effect from an observational split |

Two requests for one campaign and event may differ because one requests `cost_per_outcome`, another `net_value`, their secondary metrics or limits differ, distinct confirmation thresholds apply, signed contribution terms changed by date/SKU, or the question constrains a cohort/window. Resolve the campaign definition first; attach each request's terms without mutating the campaign-level definition.

## 2. Provenance classes

- `source_explicit`: source material states the formula's core arithmetic and relevant population. This is provenance, not automatic execution approval; aggregation grain, qualification/deduplication, window, source-row selection and missing/zero behavior must still pass separate readiness gates.
- `derived_under_contract_candidate`: a source-supported formula candidate can be described, but it needs an approved derivation and/or material source, aggregation or temporal gates. It is inventory only and must not produce a numeric result until those gates are approved.
- `unresolved`: no adequately supported formula candidate exists, or a material formula component/attribution/currency basis conflicts or cannot be resolved from available sources.

An explicit or candidate formula with incomplete execution requirements is not executable. An unresolved formula must return no numeric metric value and use internal `unresolved_formula`; retain evidence references and list the exact missing decisions. Do not pick the nearest event or derive values from dashboard counts. A candidate may be promoted only after its derivation and required source/aggregation semantics are documented and approved.

## 3. Source-backed rules and limits

Source-backed: request columns define objective, success_event, secondary metric/operator/limit and as_of; briefs define narrative goals, qualifying language, total budgets, test allowances and deadlines; reports identify delivery, event/metric, count components and report/settlement dates; output JSON accepts only `confirmed`, `pending`, `unavailable`, `partial_window`, and `projected` for decision metrics.

The population review identifies 3 source-explicit campaign formula cores, 25 derived-under-contract candidates and 2 unresolved campaign formulas; none is executable from the current inventory alone. Of the 33 scored-request secondary names, 5 have explicit request-level audited numerator/denominator semantics and 28 remain unresolved. Across the report data, 4,049/4,571 outcome rows have NULL `measurement_definition`; 4,509 outcome and 2,116 secondary reports have NULL `settles_on`; 77 secondary numerators are NULL. Some report definitions describe replacement snapshots, provisional dashboards, incomplete exports, or open reconciliation. Do not treat these as interchangeable.

## 4. Resolution and failure behavior

Resolve a typed metric spec, then its request parameter set, then eligible evidence. Formula provenance must be checked before computation. For `unresolved`, absent/ambiguous request terms, conflicting snapshots, or insufficient evidence, fail closed with no metric value. Record the specification ID/version, provenance, relevant source IDs, excluded IDs and reasons. No recommendation or allocation behavior belongs in this contract.

See `metric_spec_schema.md`, family contracts, eligibility, status and aggregation contracts for normative field-level rules.
