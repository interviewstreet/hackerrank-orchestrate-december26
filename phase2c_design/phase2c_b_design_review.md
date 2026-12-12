# Phase 2C-B Metric Registry Contract Design Review

Status: specification only; corrections complete and awaiting review. Do not begin Phase 2C-C.

## Final contract decisions

1. Separate primary, secondary, diagnostic, financial-parameter and experiment-endpoint identities. Keep request parameters separate from campaign metric definitions.
2. Formula provenance is one of `source_explicit`, `derived_under_contract_candidate` or `unresolved`. Formula provenance does not by itself authorize execution.
3. Use typed metric families; require only the fields applicable to that family.
4. Keep evidence availability, measurement-period completion, settlement, definition knowledge and metric eligibility separate.
5. Preserve each input evidence status and source ID. Select one deterministic metric summary status using the ordered gates in `metric_status_propagation_contract.md`.
6. Formula uncertainty takes precedence over numeric operations. No incomplete input combination can produce `confirmed`.
7. Keep Phase 2B `settlement_unknown` internal and map it to output-contract `unavailable` with an explicit caveat and preserved evidence references.
8. Aggregate only at declared source grain after selection and deduplication. Count delivery spend once; do not multiply it through report joins.
9. Treat text-detected values as search leads only. Validate each request parameter against its exact request, scope, effective date and source.

## Evidence policy reconciliation

`evidence_eligibility_contract.md` is the normative downstream eligibility policy. `metric_status_propagation_contract.md` is normative for computed result status and output serialization. `evidence_status_policy.md` remains a historical Phase 2C-A summary and identifies the older statements superseded by the current contracts.

Phase 2B's `confirmed` status for A/B and video rows means `reported_on <= as_of` in the retrieval layer. These rows are available by cutoff; because they have no settlement field, they do not independently prove a settled primary result. A/B assignment/design records may support experiment metadata. Video segments may support a metric-specific engagement diagnostic if its population and period are defined. Primary outcomes must come from eligible outcome/secondary endpoint evidence.

Translate Phase 2B status into metric-specific eligibility dimensions. A record-level `confirmed` is only a candidate; verify metric identity, definition, cohort, period, settlement and all other MetricSpec requirements. Keep `pending` out of as-of values. Retain `partial_window` only under an explicit partial diagnostic contract. Retain `settlement_unknown` as a limitation and never label a settled primary result confirmed from it. Missing/NULL values remain distinct from measured zero.

No Phase 2B retrieval or cutoff code was changed.

## Deterministic result status and serialization

The result status is separate from every evidence-record status. The result procedure checks unresolved formula first, then missing/ambiguous specification, then missing/NULL/invalid required data, then `pending`, `settlement_unknown`, and `partial_window`. It reaches `confirmed` only when every required input passes eligibility, definition, availability, completion and settlement requirements. It preserves every limiting source ID and status, plus explicit missing-input keys where no source ID exists.

The `output_json.md` decision metric status set is exactly `confirmed`, `pending`, `unavailable`, `partial_window` and `projected`. Internal `settlement_unknown`, unresolved formula and insufficient evidence serialize as `unavailable` with a null value and explanatory detail. The contract sorts IDs and emits one result per metric/scope/arm identity. Pairwise comparability remains a finding, not an unsupported decision-metric status.

## Population findings

The reproducible matrix is `metric_registry_population_plan.md`. It uses the campaign metric catalog, all 30 briefs, the 500-row scored request catalog and request-parameter catalog, 37 sample requests, and read-only outcome and secondary report tables.

- **30 brief-level primary metrics:** 3 `source_explicit`, 25 `derived_under_contract_candidate`, 2 `unresolved`. The three explicit formulas are Cadbury, Postman and AT&T. Their core spend/outcome arithmetic and matched group/window are stated in their briefs; each remains unsafe until record definitions, source grain, deduplication and temporal eligibility pass.
- **Request-specific objective variants:** shown separately by campaign and event, with their own class and missing formula components.
- **33 distinct secondary names in scored requests:** 5 have explicit audited numerator/denominator semantics in request text; 28 remain `unresolved`. The five explicit definitions are approved poster share, assigned practice-organization workflow share, first-attempt test-link share, intended-audience delivery share and target-company demo-booking share. All 33 remain unsafe to calculate now because report rows have no measurement-definition field linking stored numbers to those semantics, and cohort/window/settlement selection remains necessary.
- The 37 sample requests add 20 names not in the scored request catalog. The secondary database has 8 more names referenced by neither request set. The plan lists these separately rather than silently adding them to the 33 scored metrics.
- **Safe to implement from this evidence inventory: 0**. This is not because all campaign formulas are absent: several are explicit or derivable candidates. It reflects remaining source linkage and eligibility gates.

Outcome reports expose a nullable count and nullable `measurement_definition`; the discovery inventory found 4,049 of 4,571 rows without a measurement definition and 4,509 with NULL `settles_on`. Secondary reports expose numerator, denominator, `window_days`, `reported_on` and nullable `settles_on`, but have no measurement-definition column; prior read-only inspection found 77 NULL numerators and 2,116 NULL settlement dates. A missing settlement date remains unknown. `window_days` has no documented anchor, so it cannot supply a settlement date.

The request-parameter catalog carries structured request values and broad question-text numeric flags. Those flags do not verify that a number is a budget, limit, fee, value or effective term. Request wording must be resolved case by case with provenance.

## Source-backed rules and unresolved semantics

- `reported_on` controls availability at the request cutoff; it is not proof the event period has completed.
- A non-NULL `settles_on` is the authoritative settlement field in the inspected outcome/secondary schemas. Its exact relationship to measurement-period completion remains metric-specific. NULL remains unknown; no date is inferred from `window_days`.
- Replacement snapshots, provisional dashboards, incomplete exports and signed reconciliations cannot be summed or treated as latest-wins without a metric-specific selection rule.
- Report IDs, delivery IDs, event/metric, stage, nullable counts and definitions must remain available for traceability. There is no universal row-level person/order key in these report tables to deduplicate across reports.
- Historical delivery spend, request budget, scope spending cap and future allocation are different concepts. No historical spend sum becomes the new request's available budget.
- A secondary metric name ending in `_rate` or containing `_share` does not establish its numerator, denominator or population.

## Remaining decisions before implementation

1. Approve metric-specific source selectors, definition selection and replacement/snapshot precedence.
2. Define deduplication keys and cross-delivery pooling per metric where source reports do not expose a stable entity key.
3. Define period start/anchor, completeness and settlement rules for each metric; determine whether any metric explicitly permits a partial diagnostic.
4. Link the five request-explicit secondary audit formulas to report rows or supply authoritative definitions in the source schema. Define the remaining 28 scored secondary formulas.
5. Adjudicate whether `reported_on` denotes initial publication or refreshed snapshot in each report family.
6. Approve how output evidence references carry internal statuses and limiting source IDs while remaining within the published JSON contract.
7. Validate request-scoped money, thresholds, effective dates, currency and zero/NULL behavior before any economic computation.

## Validation performed for this specification pass

- Regenerated the population plan from catalogs, request files and read-only SQLite queries; verified 30 campaign rows, 33 scored secondary names, 20 sample-only names and 8 report-only names.
- Checked that the status serialization list exactly matches `dataset/output_json.md` and that the evidence policy cross-references designate the new eligibility contract as normative.
- No calculator, recommendation engine, Phase 2B implementation, challenge dataset, source database or scored `output.csv` was modified or generated.

## Sources examined

All 30 files under `dataset/campaign_briefs/`; `dataset/marketing_requests.csv`; `dataset/sample_marketing_requests.csv`; `dataset/output_json.md`; `phase2c_design/campaign_metric_catalog.csv`; `phase2c_design/request_parameter_catalog.csv`; read-only `outcome_reports.sqlite` and `secondary_reports.sqlite`; Phase 1 audit artifacts; Phase 2B evidence models, cutoff, repository, engine, README, tests, sample evidence and all-case report; and Phase 2C-A discovery catalogs and contracts.
