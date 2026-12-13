# Phase 3E — Postman Evidence Closure

## Decision

No real Postman allocation is defensible from the supplied source records. The source-backed formula remains blocked at the evidence and operations gates. The deliverables distinguish the real result from the isolated synthetic pipeline test; the synthetic result is not campaign evidence.

The original Phase 3E implementation had material limitations: its “all schemas” claim was not backed by a deterministic eight-database inventory, settlement audit calls hardcoded linkage and reporting states, the accepted-definition helper treated any non-open text as accepted when no key was supplied, and the synthetic test injected in-memory events plus prepared spend/secondary/capacity values. This remediation replaces those shortcuts with source-derived audit fields, explicit definition keys, timezone-safe cutoff handling, and an isolated SQLite event/report/capacity path.

## Source findings

The source join is valid only through `request → eligible case_scope → delivery_report → campaign-owned ad → exact outcome report`. Postman has delivery-level `clicks` and aggregate outcome `count`, but none of the inspected schemas contains a person ID, user ID, anonymous ID, click ID, download ID, guide ID, attribution ID, event timestamp, cohort ID, or snapshot/version ID. The aggregate counts cannot establish first download per person, click-to-download timing, intended guide identity, or a unique denominator.

All eight SQLite databases were inspected with `PRAGMA table_info`: `ab_tests`, `ad_limits`, `ads`, `case_scopes`, `delivery_report`, `outcome_reports`, `secondary_reports`, and `video_segment_metrics`. The deterministic inventory is in `postman_schema_inventory.csv`; source joins and their cutoff checks are in `postman_source_linkage_audit.csv`.

The brief requires an intended-guide PDF delivered within 48 hours of an assigned-ad click and one qualifying download per person. `reported_on` is publication time, not event time. `window_days` on secondary reports is not evidence that an attribution window completed. Cohort boundaries, timezone and exact-boundary policy are absent.

## Settlement and snapshots

A report is settled only when its non-NULL authoritative `settles_on` is at or before that request's `as_of`. Usable settled outcome evidence additionally requires a non-NULL count, finalized accepted measurement definition, valid linkage, reporting and attribution completion, and a resolved snapshot policy. The audit found two Postman outcome rows with `settles_on`; one is an open qualification review with a NULL count, and the available finalized rows do not resolve identity, attribution, or repeated snapshot semantics. Repeated delivery/event groups have no version identifier or replacement/additivity rule, so they are not summed and no later row is selected merely because it is newer.

## Secondary and capacity gates

Postman requests require `failed_guide_delivery_rate`, `guide_delivery_failure_rate`, or `intended_audience_share_of_delivered_guides`. The source has descriptive numerator/denominator rows for some metrics, but no approved request-level formula, population/deduplication rule, completed window, or settled usable evidence. The secondary gate remains blocked.

The applicable `ad_limits` rows contain `max_spend_usd`, but `remaining_capacity` has no authoritative unit column or source contract. It cannot be treated as USD, and historical delivery spend is not remaining capacity. The capacity gate therefore remains blocked.

## Synthetic proof

The synthetic test creates isolated SQLite fixtures for request, scope, delivery, ad, click/download events, outcome, settlement, secondary evidence, and USD capacity. It includes two people, repeated clicks, a repeated qualifying download for one person, a non-qualifying guide, an outside-48-hour download, and cutoff filtering. The calculator reads `synthetic_events.sqlite`; spend, secondary rate, and candidate caps are independently read from the synthetic delivery, secondary, and ad-limit tables. It derives one unique qualifying person and a USD 10 metric, validates the settled secondary constraint, applies USD 15 capacity, and reaches a USD 15 allocation through the normal RecommendationEngine path and output writer. Its approval and records are isolated to the test fixture.

## Results

- Identity evidence: unavailable.
- Unique-download denominator: unavailable.
- Attribution/cohort completion: unresolved.
- Snapshot policy: unresolved.
- Usable settled primary outcomes: 0.
- Secondary readiness: blocked.
- USD capacity readiness: false.
- Real allocations: 0.
- Synthetic allocation test: passed, USD 15.00.
- Future evidence used: false.

Validation runs:

```text
python -m pytest -p no:cacheprovider -q code/tests
159 passed, 1 skipped, 1 xfailed

python -m recommendation.run --source sample --output outputs/phase3e/sample_output_validation.csv
37 requests, 37 successful, 0 failed

python -m recommendation.run --source scored --output outputs/phase3e/scored_output_validation.csv
500 requests, 500 successful, 0 failed
```

Required source-owner confirmations are listed in `outputs/phase3e/postman_metric_execution.json` and the field-level CSV audits. No metric formula, approval reference, settlement, capacity unit, or real allocation was invented.
