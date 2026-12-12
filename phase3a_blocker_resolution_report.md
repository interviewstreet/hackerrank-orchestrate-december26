# Phase 3A — Blocker Resolution and Recommendation Engine Improvement

## Outcome

The deterministic engine now distinguishes registry identity matches from request-level objective variants, selects the current ad/scope limit using the request cutoff, and reports secondary-metric evidence gaps. The engine remains deliberately fail-closed: the current source evidence and released registry state do not support a safe allocation or metric calculation for any scored request.

## Primary metric identity review

The 24 apparent identity mismatches were not incorrect campaign or success-event identities. All 24 map to an existing registry specification for the same campaign and exact success event. The mismatch is the request objective: 12 request `max_confirmed_outcomes` and 12 request `net_value`, while their campaign-level specification uses another objective. These request-level metric variants have no separate approved specifications. The evaluator now states that distinction explicitly and retains the matched registry spec ID for traceability. It does not create metric identities or treat the variants as equivalent. All remain unavailable for calculation.

## Candidate and capacity blockers

All 500 scored requests have at least one eligible scope. Across eligible scopes and campaign-owned advertisements, the candidate screen examined 4,506 pairs. Of these, 4,092 have no matching scope/ad limit row. For repeated limit histories, the engine now selects the unique latest row by `(effective_on, reported_on)` only when both dates are on or before `as_of`; tied latest rows remain ambiguous, and future effective or published rows are excluded.

Among scored pairs with a current applicable limit, 414 rows represent a unique current limit state: 397 have unknown (`NULL`) remaining capacity and 17 have zero capacity. None has positive known remaining capacity, so no scored placement passes the operational capacity gate. Remaining capacity is a separate operational quantity, not USD; the spend cap is independently bounded by the request scope cap and ad-limit USD cap. No capacity-to-dollar conversion is inferred.

One sample request has an explicit-capacity operational placement (`ad_12`, `scope_110`, limit `ad-limit_01`, max spend USD $55, remaining capacity 12). It is not funded because the primary outcome and secondary constraint cannot be verified under the registry and evidence gates. A feasible operational pair alone is not performance evidence.

## Secondary metrics

The scored requests contain 33 distinct secondary metric names. Five request-level names have explicit numerator/denominator semantics in their requests:

1. `approved_poster_share_of_qr_entries`
2. `correct_practice_org_share_of_workflow_starts`
3. `first_attempt_assigned_test_link_share`
4. `intended_audience_share_of_delivered_guides`
5. `target_company_share_of_booked_demos`

The other 28 lack source-backed numerator and denominator definitions. Even for the five explicit request formulas, secondary report rows have no measurement-definition field tying them to the requested population, `window_days=7` has no authoritative anchor, settlement is missing for the observed reports, and report replacement/additivity is not approved. One `correct_practice_org_share_of_workflow_starts` numerator is NULL. Consequently, none of the 33 metrics is safe to calculate. The engine emits a specific diagnostic for the five request-defined formulas and an unresolved-definition diagnostic for the others; it does not infer values.

The detailed 33-row source audit is in [phase3a_secondary_metric_audit.csv](phase3a_secondary_metric_audit.csv). It records request counts, report availability at cutoff, nulls, missing settlement, window values, repeated delivery/metric groups, formula semantics, and source references.

## Media, comparisons, and creative recommendations

All 240 nonempty media path references found across 221 ads resolve to local files, including newline-separated references. Assets were not visually or audibly reviewed, so the engine makes no creative performance claims. No completed comparison or test proposal is emitted where endpoint metrics and evidence are blocked. The seven sample worked cases containing creative recommendations and seven containing comparisons are not copied into generated output.

## Validation

Full test command: `python -m pytest -q code/tests` (run with `PYTHONDONTWRITEBYTECODE=1`).

Result: **123 passed, 0 failed, 1 skipped, 1 xfailed; exit code 0.**

The sample engine run processed 37/37 requests with 0 failures, 0 allocations, 36 positive unallocated budgets, 37 blocked primary evaluations, 37 blocked secondary evaluations, and 0 calculated metrics. The scored run processed 500/500 requests with 0 failures, 0 allocations, 500 positive unallocated budgets, 500 blocked primary evaluations, 500 blocked secondary evaluations, and 0 calculated metrics.

Both generated CSVs were validated for exact required header, complete request ID coverage and order, valid JSON arrays and metric/allocation object structure, and budget reconciliation within $0.01. Every allocation array is empty. The generated artifacts are development outputs under `outputs/phase3_mvp/`; the root submission `output.csv` and `dataset/` were not modified.

## Remaining blockers and decisions

- No primary registry metric is approved for calculation, and there are no reviewed calculator implementations. The 24 request-level objective variants need separate contract and registry decisions before they can be evaluated.
- No secondary metric has a source-bound measurement definition and approved window, settlement, snapshot-selection, and comparability policy. The five request formulas require report-to-definition linkage and temporal semantics; the other 28 also need numerator/denominator semantics.
- All scored current capacity values are unknown or zero, and there are no positive-capacity scored candidates. Source owners must clarify whether a missing `remaining_capacity` is intended as unavailable capacity or whether a separately authoritative capacity source exists.
- The one explicit sample operational candidate still lacks verified performance and secondary-limit evidence.
- Media paths resolve, but visual/auditory review has not occurred. No media-derived recommendations are justified.
- Human review is required to approve metric specifications, evidence population/grain/window/settlement semantics, repeated-report selection, secondary constraints, and the authoritative interpretation/source for remaining capacity. No assumptions have been promoted to approvals.

## Scope and data integrity

The implementation reads the existing Phase 2B EvidenceEngine and registry. It does not implement new formula calculations, create campaign-to-delivery or campaign-to-outcome joins, modify challenge data or SQLite databases, populate the registry, or generate predictions. The pre-existing user modification to `log.txt` was preserved and excluded from the changes.
