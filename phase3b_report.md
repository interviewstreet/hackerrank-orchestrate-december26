# Phase 3B — Source Evidence Recovery

## Decision

The worked outputs reveal intended ad/scope choices, but their claimed performance results do not pass the source settlement checks. I kept the allocation gates closed. Phase 3B adds request-driven, descriptive video-segment diagnostics and opening-test proposals for two sample requests and one scored request, plus more precise candidate-rejection explanations; it does not fabricate primary or secondary values.

## Worked-output review

All 37 worked cases were paired with the preserved pre-Phase-3B output and the worked output. That preserved file is the Phase 3A rerun at `outputs/phase3_mvp/sample_output.csv`. A separate original Phase 3 MVP CSV snapshot was not present, so a distinct MVP-versus-Phase-3A comparison cannot be reconstructed without fabricating an artifact. The case comparison CSV labels the available pre-change file as Phase 3A. The worked file has 59 allocation records across 35 cases; `case_13` and `case_34` have no allocation. It contains 270 decision-metric tuples, 7 creative recommendations, and 9 comparisons (2 marked analyzed, 7 proposed). Allocations commonly split budget across eligible scopes; the selected ad/scope pairings vary by campaign and request. The allocations sum to $4,407. These are observed output patterns, not reusable allocation rules.

For all 59 worked allocations, the scope ID resolves to the request's own scope row marked eligible and the ad ID resolves to an ad owned by the requested campaign. Every selected pair has a delivery and exact-event and secondary reports published by the request cutoff. These are value-matched joins, not FK-enforced relationships; the report tables have no request or campaign ID.

None of the 59 selected pairs has an exact-event report settled by `as_of`, and none has a matching secondary report settled by `as_of`. All 270 worked primary claims are marked `confirmed` despite lacking a settled pair-level outcome report; all 206 worked secondary claims marked `confirmed` lack a settled matching secondary report. No worked allocation is directly supported as a performance-based decision. The lineage classifications are 58 `inferred_but_unverified` (no current matching limit or unknown capacity) and 1 `supported_with_explicit_caveats` (current positive-capacity and USD-cap record, but unsettled primary/secondary evidence and undocumented capacity units). Zero are directly supported.

The two worked “analyzed” A/B tests (`ab-test_01`, `ab-test_32`) have design records published by their cutoffs and as-of outcome/secondary reports, but no settled endpoints. The CHAGEE test changes flavor and image composition together, so it cannot isolate the claimed cup-count effect. The seven proposed tests have no observed results. Their cost, timing and fit are not assumed.

Machine-readable detail is in `outputs/phase3b/worked_decision_comparison.csv`, `worked_allocation_lineage_audit.csv`, `worked_metric_claim_audit.csv`, `worked_ab_test_audit.csv`, and `source_evidence_summary.json`.

## Capacity and spend

`ad_limits` is the only table with `remaining_capacity`; its schema defines it as a nonnegative integer but gives no unit. It has 792 rows: 774 NULL, 17 zero, and 1 positive. The one positive row (`ad-limit_01`) has remaining capacity 12, a $55 `max_spend_usd`, and an operations reason explicitly clearing up to $55 of additional spend. The USD cap is distinct from the undocumented capacity unit; no conversion is made. `case_scopes.max_spend_usd` is another independent USD cap. Request budget is separate again. Historical `delivery_report.spend_usd` is never used as available new budget.

There are 194 repeated `(scope_id, ad_id)` limit pairs, up to three rows per pair. Rows carry `effective_on`, `reported_on`, and operational reasons including “Updated operations approval”; the engine selects the unique latest row effective and published by `as_of`, excludes future rows, and rejects ties. No other database contains an alternate capacity field. Delivery counts or historical spend are not capacity.

The worked Starbucks allocation of $55 to `ad_12` / `scope_110` matches the current $55 ad USD cap and $70 scope cap; its remaining capacity is 12 with undocumented units. This operational check does not validate the worked outcome or uninstall metrics. The other 58 worked allocations have 53 no-applicable-limit cases and 5 unknown-capacity cases.

For the 500 scored requests, the final filter considered 4,506 eligible scope/ad pairs: 3,465 had no applicable ad limit after the scope-cap check, 557 had no scope USD cap, 138 had a zero scope cap, 333 had unknown capacity or USD cap, and 13 had zero ad capacity. There were no tied-current limits and no positive-capacity scored candidates. The filter was not relaxed.

## Metric and creative behavior

The registry remains unreleased and unchanged: 0 primary metrics are approved for calculation, 3 require source linkage, 25 require contract approval, and 2 are blocked. The 24 request-level objective variants (`max_confirmed_outcomes` and `net_value`) remain distinct from campaign registry objectives and have no separate approved specifications. No primary metric became executable.

None of the 33 secondary metric names became executable. The five request-explicit formulas still lack report-definition binding, complete settlement, an anchored window, and an approved repeated-report policy; the other 28 remain without source-backed numerator/denominator semantics.

All 240 media references (148 JPG, 92 MP4) resolve across 213 ads. I reviewed the CHAGEE still and Starbucks video frames around 1s, 3s, and 5.5s. These show content only and do not establish effectiveness. For `case_34`, the request itself asks for CTA clicks per 100 playbacks. Published by cutoff, `video-segment_443` reports 7/980 (0.71 per 100) for 0–3s and `video-segment_473` reports 29/549 (5.28 per 100) for 4–7.8s. The later segment contains the pickup-time selector. This is a descriptive engagement diagnostic; segment populations differ due to playback drop-off, so it is not a causal comparison or conversion metric.

The engine emits a diagnostic only when the request asks for an opening test/edit and a unique eligible, campaign-owned video delivery has complete segment observations published by cutoff. This produced three descriptive diagnostics and test proposals: `case_01` (1.19 vs 5.22 CTA clicks per 100; selected 3.00–4.00s), `case_34` (0.71 vs 5.28; selected 4.00–7.80s), and scored `case_236` (0.90 vs 3.60; selected 4.00–7.80s). The reviewed video frame confirms the later selected segment contains the pickup-time selector for the Starbucks asset; this labels content, not effectiveness. Test decision rules use settled primary and secondary metrics. All three seven-day secondary windows cannot settle by their decision deadlines from the request cutoffs, so each marks `fits_deadline=false`. No allocation follows from these diagnostic ratios.

## Implementation and outputs

- Candidate screening now records examined eligible scope/ad pairs and separates missing scope cap, zero scope cap, missing ad limit, unknown capacity/spend cap, zero capacity and ambiguous limit counts. Rationale strings explain those blockers.
- Evidence references now exclude outcome and secondary reports published after `as_of`; the Phase 2B package may retain pending records internally, but generated decisions do not cite future report IDs.
- A video-segment diagnostic and controlled-test proposal are generated only from the request's explicit diagnostic request and eligible campaign-owned delivery evidence.
- No primary/secondary calculator was registered, no metric formula or registry approval was invented, and no allocation was made from historical volume or unsettled metrics.

Generated files are under `outputs/phase3b/`: `sample_output.csv` (37 requests), `output.csv` (500 requests), and the lineage/comparison audits above. Validation found exact output columns and case coverage/order, valid JSON arrays and references, no future report/limit/video references, no negative unallocated budgets, and no overspend. Since no allocation is made, all request budgets remain unallocated (within the output's $0.01 reconciliation tolerance).

| Run | Processed | Failures | Allocations | Primary/secondary values calculated | Proposed creative tests |
|---|---:|---:|---:|---:|---:|
| Sample | 37/37 | 0 | 0 | 0 | 2 |
| Scored | 500/500 | 0 | 0 | 0 | 1 |

No worked allocation was reproduced with valid settled evidence. Sample allocation count did not increase, but two sample cases now have source-cited, non-causal segment comparisons and test proposals; one scored request receives the same bounded diagnostic. Candidate rejection counts are also available per request in rationale and in run diagnostics. All 500 scored cases still abstain from funding.

Full test command: `python -m pytest -q code/tests` with `PYTHONDONTWRITEBYTECODE=1`.

Result: **128 passed, 0 failed, 1 skipped, 1 xfailed; exit code 0.**

## Remaining decisions

- Approve or resolve primary metric contracts, report selection, attribution, entity-level deduplication, measurement windows and settlement semantics before calculation.
- Define secondary populations and numerator/denominator linkage; establish a window anchor, completion, settlement and snapshot policy.
- Document the unit and operational meaning of `remaining_capacity`, and whether positive capacity can be paired with a USD spend amount under a separate cap.
- Obtain source-owner confirmation that delivery/scope/ad/report key matches are valid semantic attribution relationships; no database foreign keys enforce them.
- The case 34 test is proposed only. Test cost, traffic feasibility and approval were not available, and the result cannot settle by its decision deadline.

Challenge data, SQLite databases, campaign briefs, registry, Phase 2B behavior, original worked output, and the pre-existing `outputs/phase3_mvp/` files were not modified. `log.txt` was preserved.
