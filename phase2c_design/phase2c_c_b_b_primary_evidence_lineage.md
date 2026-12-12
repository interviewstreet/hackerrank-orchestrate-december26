# Phase 2C-C-B-B — Primary Evidence Lineage and Contract Resolution Design

## 1. Executive summary

This is a read-only investigation of the unreleased 30-spec primary registry at `code/metric_registry/registries/registry-v1.0.0.json`. The two accompanying CSVs contain exactly one row per primary campaign. They distinguish key-value matches observed in the source data from referential integrity or authorization, which the databases do not enforce.

The validated path is: campaign catalog/request campaign ID → request case ID → case scope → observed scope/ad pair in a delivery row → ad campaign ID and delivery ID → outcome report delivery ID. The key values match along these intermediates, with no campaign mismatch on request-linked deliveries. However, none of the SQLite databases declares foreign keys; outcome reports carry neither campaign ID nor case ID; and delivery co-occurrence does not establish that an ad was eligible for a scope. There are 723 delivery rows on request scopes marked ineligible. Therefore this is an empirically checked key path with material caveats, not an authoritative report-to-campaign relationship.

Outcome evidence is insufficient for calculation approval: for each campaign’s exact success event, only 1 report is both settled by the relevant request cutoff among the eligible exact-event set; definitions are sparse; entity-level deduplication keys and independent cohort-completion fields are absent. Repeated report rows cannot be safely summed. All 30 registry specs remain unreleased and unapproved. Three source-explicit formula cores can enter human contract review, but **0 metrics have complete evidence sufficient for calculation approval**.

Deliverables:

- `primary_metric_evidence_linkage_matrix.csv` — 30 rows, checked event-level linkage and evidence diagnostics.
- `primary_metric_contract_gap_matrix.csv` — 30 rows, registry-backed contract values and remaining gaps.

## 2. Baseline and methodology

- Repository: `pandeydevangshu12/hackerrank-orchestrate-december26`.
- Investigation baseline: remediation commit `def8fa343d722d6fc4c19f3c89f8992643e9743f`; task branch `feat/phase2c-c-b-b-primary-evidence-lineage`.
- Registry version/schema: 1.0.0; `released=false`; 30 primary specs. Registry and source-reference validation were read-only.
- Population used to verify request/scope relationships: 500 full marketing requests plus 37 sample requests, 537 distinct request cases across all 30 campaigns.
- SQLite inspection used read-only connections and schema pragmas, followed by key-value joins in memory. No DB files were changed.
- Campaign/event diagnostics in the matrix use each registry spec’s exact `success_event`, `stage=outcome`, request-linked delivery chain, scope eligibility and request `as_of`. `reported_on` is treated as availability only; delivery date is evaluated separately. The campaign catalog’s campaign_27 brand string contains a replacement character; the readable campaign name in the matrix is taken from the UTF-8 campaign brief title, which preserves `Hershey’s`.
- References in each CSV row point to the source tables/columns and governing contracts. Counts are observations of this dataset, not generalized business rules.

## 3. Database schema inventory

All eight databases contain one relevant table; **all have zero declared foreign keys**. Primary and unique constraints protect local identifiers, not cross-database relationships.

| Database/table | Rows | Relevant identity and fields | Null/duplicate observations | Relationship evidence |
|---|---:|---|---|---|
| `ads.sqlite:ads` | 221 | `ad_id` PK; `campaign_id`, copy, CTA, media path | ad IDs unique; `ad_copy` NULL 3, `cta` NULL 18; 30 campaigns | Delivery `ad_id` values match ads PK; `campaign_id` is present here only. |
| `case_scopes.sqlite:case_scopes` | 1,239 | `scope_id` PK; `case_id`, dimensions, `eligible`, `max_spend_usd` | 45 global rows have NULL case/eligibility; request-specific rows include 593 NULL caps | `case_id` connects 537/537 requests to 1–4 scopes each. |
| `delivery_report.sqlite:delivery_report` | 2,155 | `delivery_id` PK; `scope_id`, `ad_id`, `delivery_date`, delivery counts, `spend_usd` | `video_starts` NULL 1,252; 10 scope/ad pairs have repeated deliveries (max 2) | All scope/ad IDs match local source keys. No campaign or request ID. |
| `outcome_reports.sqlite:outcome_reports` | 4,571 | `report_id` PK; `delivery_id`, `event`, `stage`, nullable `count`, `reported_on`, `settles_on`, `measurement_definition` | count NULL 62; settlement NULL 4,509; definition NULL 4,049. 167 delivery/event groups repeat across dates (169 extra rows; max 3). | Every `delivery_id` matches a delivery PK. No campaign/request ID or physical entity key. |
| `secondary_reports.sqlite:secondary_reports` | 2,193 | `report_id` PK; `delivery_id`, `metric`, numerator, denominator, `window_days`, `reported_on`, `settles_on` | numerator NULL 77; no denominator NULL; settlement NULL 2,116. 76 delivery/metric groups repeat (77 extra; max 3). | Every delivery ID matches; no measurement-definition field; window anchor absent. |
| `ad_limits.sqlite:ad_limits` | 792 | `limit_id` PK; scope/ad IDs, cap, remaining capacity, `effective_on`, `reported_on`, reason | remaining capacity NULL 774; 194 scope/ad pairs repeat (368 extra rows; max 3) | Scope/ad keys match; 608 request-linked rows are both effective and reported by their request cutoff. |
| `ab_tests.sqlite:ab_tests` | 210 | composite PK `(comparison_id,arm_id,delivery_id)`; assignment/design fields, `reported_on` | Multi-arm comparison IDs are expected; all delivery IDs match | No settlement or endpoint-completion field; design metadata only. |
| `video_segment_metrics.sqlite:video_segment_metrics` | 594 | `segment_report_id` PK; delivery ID, segment bounds, playback counts, CTA clicks, `reported_on` | 270 delivery IDs repeat due to multiple segments; no duplicate segment key or invalid bounds/counts observed | All delivery IDs match; no settlement field; diagnostic segment data only. |

Date strings are day-granularity, not event timestamps. Outcome `reported_on` spans 2025-02-19 through 2026-12-22; delivery dates span 2025-02-18 through 2026-12-09. A `reported_on` later than a request’s `as_of` makes that report unavailable at cutoff even where delivery predates cutoff.

## 4. Actual relationship graph and join validation

```text
campaign_metric_catalog.campaign_id ─┐
                                     ├─ marketing_requests.campaign_id
campaign brief/catalog reference ────┘         │ case_id
                                               ▼
                                      case_scopes.case_id → scope_id, eligible
                                               │
                         observed pair only: delivery_report.scope_id + ad_id
                                               │ delivery_id
                ads.ad_id ←────────────────────┘
                  │ campaign_id                       │ delivery_id
                  └──── checked against request       ▼
                                           outcome_reports.delivery_id
```

| Edge | Validation result | Interpretation / caveat |
|---|---|---|
| Catalog/brief → request | 30 campaign IDs are represented in requests and catalog; request `campaign_id` is explicit. | Direct semantic campaign identity in source CSV/catalog. |
| Request → scope | 537/537 request cases have matching scope rows; each case has 1–4 scopes. | Direct key match on `case_id`, but not FK-enforced. Eligibility is row-specific. |
| Scope → ad | No independent scope/ad authorization relation exists. 2,155 deliveries carry both IDs. | Co-occurrence proves only that delivery was recorded for the pair. It is not eligibility or authorization. Of 2,110 request-linked deliveries, 1,387 are on eligible scopes and 723 on ineligible scopes. |
| Ad → delivery | All 2,155 delivery ad IDs match `ads.ad_id`; request-linked ad campaign IDs agree with request campaign IDs. | Exact local key match checked by value, but no FK; does not repair ineligible scope or global-scope cases. |
| Delivery → outcome | All 4,571 outcome delivery IDs match a unique delivery ID. | Exact local key match checked by value, no FK. The outcome row itself does not carry campaign/request identity. |
| Outcome → campaign/request | Traversed through report delivery → delivery scope/ad → scope case and ad campaign. 4,481 outcome rows traverse request-specific scope; 90 reference global/no-case scopes. | Derived multi-table path, not direct attribution. The 90 global-scope rows cannot be assigned to a request. Exact primary-event subsets have 4 global/no-case rows for campaign_03 and 4 for campaign_19; remaining campaigns’ exact-event rows link to request scopes. |

The chain has zero observed campaign/ad mismatches on request-linked deliveries, but **does not establish an authoritative outcome attribution policy**. The status intentionally preserves this distinction. A future design needs an owner-approved rule for tying an outcome to request/campaign and for excluding ineligible and global scopes.

## 5. Cardinality and duplicate analysis

- Request-specific scopes: 1,194 across 537 requests; 45 additional global scopes. Scopes per request: 1–4.
- Request-linked deliveries: 2,110; 1,387 eligible-scope and 723 ineligible-scope. No request-linked delivery date is after its request cutoff.
- Outcome reports: unique `report_id`; unique `(delivery_id,event,reported_on)` under the observed index/constraint. This does not make `(delivery_id,event)` unique: 167 pairs have repeats at different report dates.
- Repeated report definitions include explicit phrases such as “Qualification review still open,” “Final unique qualifying outcomes after reconciliation,” and “Signed review replacing the cumulative snapshot.” These are evidence that report semantics vary. They do not establish a universal `latest` or additive policy. For example, campaign_28 includes repeated reports whose definition explicitly describes replacement; this rule cannot be generalized to every event.
- Stage does not progress in repeated groups; primary event rows inspected are `stage=outcome`. Distinct events/stages remain distinct measures.
- Entity-level person/order/order-line/unit/household keys do not exist in `outcome_reports`; `report_id` identifies a report, not a qualifying entity. Registry deduplication keys remain null.
- Delivery `delivery_id` is unique. Repeated scope/ad pairs are separate delivery IDs; no evidence supports merging them.
- One-to-many join fanout is material: delivery spend sums to $1,113,375.40 at unique delivery grain, while a raw join to all outcome reports repeats spend to $2,370,978.04 (2.13×). Spend must be deduplicated at delivery grain before any outcome combination.

## 6. Delivery and outcome semantics

The database schema alone does not label delivery rows as increments or snapshots. Each has a unique `delivery_id` and a date/summary of counts and spend, but no version field. Treat each delivery ID as an observed delivery record; do not infer additive semantics across scope/ad/time without an approved grain rule.

Outcome reports can repeat a delivery/event at later `reported_on` dates. Their definitions can mark a review open, final, or replacing a cumulative snapshot. Some replacement meaning is explicit per row, but table-wide selection precedence is absent. Do not sum these repetitions, and do not choose latest universally. A campaign-specific source precedence/reconciliation rule is required.

`reported_on` establishes publication/availability, not when the qualifying event occurred. `settles_on` is the authoritative settlement field when non-NULL under `evidence_eligibility_contract.md`; 4,509/4,571 are NULL. There is no event timestamp, cohort start/end, or generic completion field. A non-NULL settlement date is not independent proof of measurement-window completion; a NULL date remains unknown. Neither attribution durations in briefs nor `secondary_reports.window_days` supplies missing event anchors/bounds.

Never cast NULL outcome count/numerator to zero. `count` is NULL on 62 outcome rows. For each campaign’s eligible exact-event rows available by `as_of`, the matrix records count presence and definitions. The single settled-by-cutoff record observed per campaign is not sufficient to validate the whole campaign metric or all request cohorts.

## 7. Evidence availability for all 30 primary events

In the table below: `rows` = exact event reports; `linked` = request/campaign path rows; `eligible` = request scope marked eligible; `as-of` = eligible event reports published by request `as_of`; `defs` = such reports with non-NULL measurement definition; `settled` = all exact-event reports with settlement date; `settled≤cutoff` = reports settled by request `as_of`; `future` = eligible exact-event rows published after cutoff; `repeat` = repeated `(delivery_id,event)` groups among eligible as-of rows. These are event diagnostics, not computed metric values.

| Campaign | Metric | Event | Rows | Linked | Eligible | As-of | Defs | Settled | Settled ≤ cutoff | Future | Repeat |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| campaign_01 | IKEA | `confirmed_eligible_kit_request` | 82 | 82 | 56 | 54 | 14 | 2 | 1 | 2 | 7 |
| campaign_02 | Target | `net_fulfilled_featured_apple_unit` | 84 | 84 | 56 | 54 | 4 | 2 | 1 | 2 | 2 |
| campaign_03 | Starbucks | `first_fulfilled_attributed_app_order` | 89 | 85 | 58 | 56 | 8 | 2 | 1 | 2 | 6 |
| campaign_04 | Cadbury | `confirmed_eligible_gift_claim` | 78 | 78 | 54 | 52 | 4 | 2 | 1 | 2 | 2 |
| campaign_05 | Postman | `unique_confirmed_intended_guide_download` | 70 | 70 | 49 | 47 | 9 | 2 | 1 | 2 | 6 |
| campaign_06 | AT&T | `four_distinct_lines_active_and_ports_complete` | 78 | 78 | 56 | 54 | 8 | 2 | 1 | 2 | 6 |
| campaign_07 | DailyObjects | `retained_eligible_stack_case_order` | 68 | 68 | 50 | 48 | 4 | 2 | 1 | 2 | 2 |
| campaign_08 | Apple | `first_completed_eligible_trade_in_estimate` | 72 | 72 | 48 | 47 | 7 | 2 | 1 | 1 | 5 |
| campaign_09 | Samsung | `retained_eligible_fold8_switcher_order` | 70 | 70 | 53 | 51 | 8 | 2 | 1 | 2 | 6 |
| campaign_10 | NVIDIA | `unique_confirmed_ai_factory_guide_download` | 68 | 68 | 48 | 47 | 3 | 2 | 1 | 1 | 1 |
| campaign_11 | Barnes & Noble | `retained_eligible_playset_order` | 80 | 80 | 58 | 56 | 4 | 2 | 1 | 2 | 2 |
| campaign_12 | Ramp | `attended_qualified_token_spend_demo` | 68 | 68 | 48 | 46 | 4 | 2 | 1 | 2 | 2 |
| campaign_13 | Fanout | `first_confirmed_two_channel_cross_post` | 76 | 76 | 48 | 46 | 4 | 2 | 1 | 2 | 2 |
| campaign_14 | DraftKings | `eligible_attributed_first_app_open` | 64 | 64 | 46 | 45 | 3 | 2 | 1 | 1 | 1 |
| campaign_15 | Red Bull | `fulfilled_featured_multipack_order` | 74 | 74 | 50 | 49 | 3 | 2 | 1 | 1 | 1 |
| campaign_16 | Amul | `verified_eligible_in_store_purchase` | 76 | 76 | 51 | 49 | 4 | 2 | 1 | 2 | 2 |
| campaign_17 | Renault | `attended_eligible_kangoo_e_tech_test_drive` | 68 | 68 | 48 | 46 | 6 | 2 | 1 | 2 | 2 |
| campaign_18 | Amazon | `fulfilled_eligible_first_grocery_order` | 76 | 76 | 50 | 48 | 8 | 2 | 1 | 2 | 6 |
| campaign_19 | Flipkart | `first_paid_delivered_eligible_app_order` | 87 | 83 | 55 | 54 | 7 | 2 | 1 | 1 | 5 |
| campaign_20 | Nike | `retained_eligible_air_monarch_iv_order` | 71 | 71 | 55 | 53 | 9 | 2 | 1 | 2 | 7 |
| campaign_21 | PUMA | `fulfilled_first_app_order_from_new_install` | 62 | 62 | 46 | 45 | 3 | 2 | 1 | 1 | 1 |
| campaign_22 | CHAGEE | `fulfilled_paid_featured_tiramisu_drink_order` | 80 | 80 | 54 | 52 | 5 | 2 | 1 | 2 | 2 |
| campaign_23 | Stripe | `first_completed_assigned_test_mode_checkout` | 76 | 76 | 54 | 52 | 8 | 2 | 1 | 2 | 6 |
| campaign_24 | Lovable | `verified_first_published_working_project` | 76 | 76 | 52 | 50 | 8 | 2 | 1 | 2 | 6 |
| campaign_25 | JBL | `retained_eligible_soundgear_clips_order` | 72 | 72 | 50 | 49 | 7 | 2 | 1 | 1 | 5 |
| campaign_26 | Bose | `retained_eligible_coastal_collection_order` | 80 | 80 | 58 | 56 | 4 | 2 | 1 | 2 | 2 |
| campaign_27 | Hershey’ss | `retained_order_with_featured_creme_bar` | 74 | 74 | 54 | 52 | 8 | 2 | 1 | 2 | 6 |
| campaign_28 | LinkedIn | `verified_first_sandbox_campaign_published` | 74 | 74 | 48 | 44 | 6 | 4 | 1 | 4 | 2 |
| campaign_29 | Cursor | `first_submitted_review_of_passing_agent_change` | 72 | 72 | 50 | 49 | 7 | 2 | 1 | 1 | 5 |
| campaign_30 | GitHub | `first_verified_assigned_workflow_after_install` | 80 | 80 | 53 | 51 | 12 | 2 | 1 | 2 | 6 |

Every campaign has exactly one observed report settled by its request cutoff within the eligible exact-event set. This is a sparse record-level observation and does not mean the campaign metric is settled or complete. Counts by event are available in the matrix. Four exact-event records for campaign_03 and four for campaign_19 use global/no-case scopes and are not request evidence. Reports published after cutoff are excluded from as-of evidence even when their delivery is earlier.

## 8. Family-level contract analysis

The governing contracts are `metric_family_contracts.md`, `metric_family_catalog.md`, `aggregation_safety_contract.md`, `evidence_eligibility_contract.md`, `metric_status_propagation_contract.md`, `metric_comparability_policy.md`, `calculation_edge_cases.md`, and `request_parameter_resolution_contract.md`. They establish preconditions and refusal behavior; they do not approve campaign-specific executable formulas.

| Family | Established by current contract | Evidence/decision still required | Campaign-specific exception |
|---|---|---|---|
| `cost_per_outcome` | Spend comes from delivery records and is deduplicated once by delivery ID; qualifying outcomes use exact event/stage/definition and valid source grain; divide aligned spend by aligned qualifying outcomes; zero denominator is undefined, missing is not zero. | Approved request/campaign attribution path; authoritative report replacement/additivity and selection; event/entity dedupe key; complete window and settlement; same cohort/population across spend and outcomes; comparability. | Cadbury, Postman, AT&T provide source-explicit formula cores but remain gated. Postman cohort boundaries and AT&T activation evidence completion need resolution. Other cost metrics are unapproved candidates. Starbucks has sequential click→install and install→order windows and order/customer exclusions; both windows and dedupe semantics need evidence. |
| `net_fulfilled_units` | Count paid/fulfilled units, apply explicit cancellation/return deductions once, use unit/order-line grain, and require settled return window; order counts do not substitute for units. | Target order-line evidence, attributed SKU relation, return/cancellation records and complete window; entity key and report reconciliation; campaign-specific population. | Target requires featured Apple units and explicit cancellations/returns. Current outcome schema contains only aggregate count and no line/unit identity or adjustment stream. |
| `net_contribution` | Signed economic terms, currency/unit basis, included/excluded components, effective dates, and no double subtraction are required. Request parameters remain separate from historical spend and scope limits. | Signed basis and adjustment rules, qualifying-order attribution and return evidence, term-to-SKU/case binding, media/incentive inclusion, currency and cutoff resolution. | Barnes & Noble (`campaign_11`) and Bose (`campaign_26`) stay blocked pending signed financial basis and adjustment rules; no margin or contribution value is inferred. |

No family contract can standardize campaign-specific qualifying populations, attribution or return windows. Formal approval requires an explicit approver decision on the rule and its provenance; evidence availability alone does not grant approval.

## 9. Special campaign findings

- **Cadbury — campaign_04:** registry preserves “same assigned poster areas and reporting dates”; brief says count each eligible participant’s confirmed gift claim once. There is no participant key in outcome reports. Reporting-period completion, area linkage, report selection, and unique-claim evidence remain open.
- **Postman — campaign_05:** aggregation grain remains “same reporting cohort”; 48-hour assigned-click qualification window is separately recorded. The cohort’s reporting boundaries and source click/assignment-to-download identity are unresolved. Do not substitute delivery-date matching for cohort membership.
- **AT&T — campaign_06:** qualifying households from tested delivery dates; seven-day activation from attributed click remains specified. No household key, event timestamp, or independent window-completion field is present in outcome schema. `settles_on` alone cannot establish seven-day completion.
- **Barnes & Noble — campaign_11:** execution readiness remains blocked. No signed contribution basis or adjustment rule supports net value.
- **Bose — campaign_26:** execution readiness remains blocked. No signed contribution basis or adjustment rule supports net value.

## 10. Remaining blockers and proposed next-phase review gates

Before any metric becomes calculation-ready, obtain and record:

1. Authoritative campaign/request/report linkage semantics, including handling of global scopes, mismatched or ineligible scopes and ad assignment.
2. Source-defined qualifying entity keys (person, household, order, order line, unit, workspace or campaign) and deduplication scope.
3. Per event/campaign report semantics: provisional vs final, replacement vs additive, revisions and deterministic selection, supported by source documentation.
4. Measurement period anchors/bounds and completion logic. Do not infer from `reported_on`, `settles_on`, attribution duration alone, or `window_days`.
5. Explicit policy mapping settlement requirements and late publication to each metric and request cutoff.
6. Aligned populations and aggregation rules for outcome counts and delivery spend, with one-to-many fanout protection.
7. Campaign-specific comparability dimensions, return/cancellation treatment, and null/zero/undefined behavior.
8. For Target: order-line attribution and returns/cancellations. For Barnes & Noble and Bose: signed financial basis and included/excluded adjustments.
9. Human approval references and registry release procedure after all source/contract gaps close.

Proposal only: add explicit source relationship constraints or an authoritative bridge carrying request/campaign and qualifying-entity IDs, plus report version/period metadata. This is a proposal for a future source/contract design, not a claim that such links exist or an instruction to modify the source databases.

## 11. Risks and limitations

- Key-value matches are measured against this data snapshot; no FK enforces them, and future data may violate them.
- A matching ad campaign does not establish scope eligibility. The data contains ineligible-scope deliveries.
- Event string equality identifies a candidate measure, not attribution. Request-level linkage traverses multiple IDs and lacks direct report campaign/request identity.
- Sparse definitions, settlement, repeated reports and absent entity keys prevent robust aggregation.
- Publication and settlement dates use day precision; intraday cutoff ordering cannot be reconstructed.
- The registry already contains controlled values and source references, but does not carry all evidence diagnostics. Matrices are an investigation artifact, not a new registry or approved specification.
- No causal inference follows from observed joins or A/B design rows; endpoint completion is separately required.

## 12. Final recommendation

Proceed only to a human contract-resolution/approval review. The three source-explicit formula cores (Cadbury, Postman, AT&T) are the only primary metrics suitable to enter that review as explicit formulas. **None of the 30 has complete evidence sufficient for calculation approval today.** The other 25 remain derived candidates requiring contract approval, and Barnes & Noble/Bose remain blocked. Keep the registry unreleased (`released=false`); do not calculate, score, or infer missing values from the observed key path.

## 13. Validation results

- Command: `$env:PYTHONDONTWRITEBYTECODE='1'; python -m pytest -q code/tests` (PowerShell).
- Result: **96 passed, 0 failed, 1 skipped, 1 xfailed; exit code 0**.
- The skipped case is the documented Windows symlink-escape test; the strict xfail is the approval-attestation schema/contract limitation. No CI status was checked.
- The two CSVs each contain exactly 30 unique campaign rows. Registry identity/readiness was checked read-only: 30 distinct V2 IDs; 3 `requires_source_linkage`, 25 `requires_contract_approval`, 2 `blocked`; registry `released=false`. No registry, fixture, implementation, dataset, brief, or database was changed.
- `git diff --check` passed.

## Appendix A — Controlled matrix status vocabulary

The matrices use these controlled values (with a short evidence explanation in the cell):

- **`direct_validated` / direct validated** — exact declared source fields were matched by value across the observed request/catalog population; not a claim of FK enforcement.
- **`validated_via_intermediate_keys_with_caveats` / key path validated with caveats** — every stated intermediate key check passed where applicable, but the relationship is indirect or eligibility/attribution is not established.
- **`partial`** — only a subset meets the named property, such as non-NULL definitions or settled records.
- **`absent_from_schema` / absent from outcome schema** — required ID/field does not exist in the inspected relation.
- **`unresolved`** — source fields or contract do not determine the rule.
- **`sparse`** — field exists but is absent on most relevant rows.
- **`source_explicit`**, **`derived_candidate`**, **`not_applicable`**, and **`blocked`** — describe registry formula/contract state only. A derived candidate is non-executable.
- **`no`** in `safe_for_calculation` — this review approved zero metrics for calculation.

## Appendix B — Source references

Primary sources: `phase2c_design/campaign_metric_catalog.csv`; `phase2c_design/request_parameter_catalog.csv`; `dataset/marketing_requests.csv`; `dataset/sample_marketing_requests.csv`; `dataset/campaign_briefs/*.md`; the eight SQLite tables listed in Section 3; `code/metric_registry/registries/registry-v1.0.0.json`.

Normative design sources inspected: `phase2c_design/metric_family_contracts.md`, `metric_family_catalog.md`, `aggregation_safety_contract.md`, `evidence_eligibility_contract.md`, `metric_status_propagation_contract.md`, `metric_comparability_policy.md`, `calculation_edge_cases.md`, `request_parameter_resolution_contract.md`, `metric_registry_population_plan.md`, and `metric_spec_schema.md`.
