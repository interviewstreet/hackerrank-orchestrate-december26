# Phase 3 MVP — Implementation Report

## What works

The deterministic pipeline is implemented in `code/recommendation/` and reuses the Phase 2B `EvidenceEngine`, repository readers, cutoff semantics, and typed metric registry. Requests retain their raw source row; required IDs/objective/success event/budget/as_of are validated; optional secondary constraints and free-text parameters are preserved. The retrieved request’s case/campaign/cutoff/objective/event/budget and secondary fields must match the input row before evidence is used.

Candidate screening requires a campaign-owned ad, a request scope explicitly marked eligible, a non-NULL scope spend cap, and exactly one ad/scope limit published and effective by the cutoff with positive known remaining capacity and a positive USD cap. It excludes peer ads, ineligible/unknown scopes, future limits, missing capacity, zero capacity, ambiguous repeated limits, and campaign mismatches. Candidates are deterministically ordered; equal candidates are not arbitrarily ranked.

The metric executor checks registry identity, provenance, population classification, execution readiness, approval reference, report linkage, cutoff, scope eligibility, settlement status, non-NULL count, measurement definition, duplicate IDs, report repetition, delivery grain, aggregation grain/method, deduplication key, and window completion. It accepts injected calculators only after every gate passes. The current registry has no `approved_for_calculation` primary specs, no approved secondary specs, and no registered calculators, so metric computation is correctly blocked.

The output writer produces the exact eight challenge columns, JSON arrays, one row per input request, numeric budget strings, traceable request/scope/ad/limit references, and checks nonnegative unallocated funds and budget bounds. Historical spend is not used as the new request budget. Outputs are written outside `dataset/`.

## Executions and validation

| Run | Requests | Processed successfully | Case failures | Allocated cases | Positive unallocated budgets | Metrics calculated | Primary blocked | Secondary blocked | Total metric evaluations blocked |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Sample | 37 | 37 | 0 | 0 | 36 (one case has a zero budget) | 0 | 37 | 37 | 74 |
| Scored | 500 | 500 | 0 | 0 | 500 | 0 | 500 | 500 | 1,000 |

Across both runs, **0/1,074** metric evaluations were calculated: 537 primary metric evaluations and 537 secondary constraint evaluations were blocked by registry readiness. The operational screen found one explicit-capacity ad/scope candidate in the sample set and none in the scored set; the sample candidate was not funded because primary and secondary metric gates did not pass. This is a safety-conservative execution, not evidence that the challenge budgets have no useful placements.

Generated files:

- `outputs/phase3_mvp/sample_output.csv` — all 37 sample requests.
- `outputs/phase3_mvp/output.csv` — all 500 scored requests, in development location only; the dataset and root submission output were not overwritten.

Structural checks confirmed exact request ID coverage/order, exact output columns, valid JSON arrays in all JSON columns, nonnegative unallocated budgets, and no overspend. All 240 nonempty creative media paths (including newline-separated paths) resolved to local files; this MVP did not visually or audibly inspect the assets.

The 37 worked examples include 35 cases with nonempty allocations. This MVP intentionally differs on those allocations because the registry remains unreleased and no metric is approved for calculation. Decision metrics differ in all 37 cases because this engine emits explicit blocked/unavailable results rather than copying worked values. Seven worked outputs contain creative recommendations and seven contain comparisons; these were withheld because this implementation does not yet analyze creative content or establish approved primary/secondary endpoint calculations. It makes no causal creative claims and does not hardcode sample answers.

## Tests

Command: `$env:PYTHONDONTWRITEBYTECODE='1'; python -m pytest -q code/tests`

Result after the Phase 3A corrective pass: **123 passed, 0 failed, 1 skipped, 1 xfailed; exit code 0.** The existing skipped and xfailed cases remain unchanged. New tests cover request parsing, cutoff mismatch, scope/ad eligibility, campaign ownership, missing/future/ambiguous/zero capacity, registry readiness, unsettled and NULL reports, missing definitions, repeated report and delivery IDs, budget limits, output schema/JSON, and a real sample request vertical slice. See `phase3a_blocker_resolution_report.md` for the latest blocker analysis and rerun totals.

## Files created or modified

- Added `code/recommendation/` request parser, candidate filter, metric gate/executor, output validator/writer, and CLI.
- Added `code/tests/test_recommendation_engine.py`.
- Modified `code/evidence/repository.py` with a campaign-scoped ad lookup reused by the recommender.
- Added the two generated CSVs under `outputs/phase3_mvp/` and this report.

No registry, Phase 2B behavior, campaign brief, dataset, SQLite database, challenge sample output, or root `output.csv` was changed. `log.txt` remains the pre-existing user modification and was not edited, staged, or committed.

## Remaining blockers

- No primary metric is approved for calculation; all secondary metrics also lack approved executable specifications. Consequently the allocation engine has no authorized performance/limit signal and leaves the budgets unallocated.
- The request question parser preserves text and extracts ad-ID tokens but does not semantically resolve arbitrary free-text constraints such as SKU terms, custom cohorts, test prices, or result deadlines.
- Completed A/B analyses, proposed test feasibility/costs, video/image interpretation, and creative recommendations are not implemented. A/B rows are not promoted into endpoint evidence.
- Candidate-to-scope feasibility relies on explicit ad-limit pairs because historical delivery alone is not proof of eligibility. The current scored requests have no candidate pair passing this strict screen.
- The one supported sample candidate has a media-empty ad record; no media-backed recommendation was produced.

This branch contains an implementation and successful 37/500 request execution paths, but it is not a useful spend optimizer until metric and constraint specifications are approved and creative/comparison analysis is added.
