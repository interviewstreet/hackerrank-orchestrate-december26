# Aggregation Safety Contract

## Hard prohibitions

- Never sum outcome rows simply because `delivery_id` matches.
- Never sum delivery spend after a one-to-many join to outcomes, secondary metrics, experiments or segments.
- Never treat NULL, absent, malformed, pending, unsettled or undefined evidence as zero.
- Never pool reports with different metrics, events, stages, definitions, cohorts, windows, attribution or settlement states without an explicit approved rule.

## Required selection sequence

1. Select request → campaign, case scopes and exact delivery IDs.
2. Select metric specification by role and identity.
3. Filter candidate report rows by exact event/metric, stage and measurement definition requirements.
4. Apply availability and delivery cutoff independently.
5. Determine replacement vs additive semantics per source definition. `latest` is not a universal selection rule.
6. Apply cohort, eligibility, attribution, observation-window and settlement checks.
7. Deduplicate at the source-defined person/order/order-line/unit/workspace key.
8. Aggregate outcomes at their defined grain. Separately aggregate spend once per eligible delivery grain.
9. Combine numerator/denominator only if cohorts are disjoint or a supported pooling rule is explicit.
10. Propagate the least certain status across all required inputs and retain included/excluded source IDs.

## Specific hazards

| Hazard | Safe behavior |
|---|---|
| Multiple outcome rows for one delivery | Group by exact event + stage + report/definition semantics. Rows may be separate funnel steps, separate outcomes or replacement snapshots. Refuse pooling until classified. |
| Multiple event names/stages | Preserve each event/stage as distinct measures. A funnel stage cannot replace the requested qualifying event. |
| Multiple report IDs for the same metric | Inspect definitions/dates; distinguish incremental, cumulative, replacement, provisional and signed reconciliation. If conflicts remain, `insufficient_evidence` or `unresolved_formula`. |
| Repeated/overlapping windows | Do not sum overlapping populations or dates. Need exact bounds, anchor and overlap/deduplication rule. |
| Missing measurement_definition | If required by spec, not eligible for confirmed calculation; if source explicitly says dashboard placeholder, use only as diagnostic. |
| NULL count/numerator | Preserve as missing. A report with `count=NULL` and “qualification review still open” cannot contribute a numeric count. |
| Zero denominator | Ratio undefined/unavailable; never divide or present zero percent. |
| Delivery spend joined to reports | Deduplicate spend to delivery ID before any report aggregation; ensure one spend amount per delivery. |
| Returns/cancellations | Apply only the defined unit/order-level deductions, once, after relevant settlement. Never infer return count from a rate without its denominator. |
| Financial adjustments | Keep terms with basis, unit, currency and included-components flags. Do not double subtract costs embedded in signed net contribution. |
| Partial/unsettled/unknown | Keep status and value separate. Do not call partial result confirmed or infer settlement from `window_days`. |
| Conflicting report records | Include conflict details and IDs; refuse an authoritative result until source precedence is documented. |

## Refusal outcomes

An aggregation is refused when required identity, window, settlement, source precedence, denominator, deduplication or adjustment basis is unresolved. The metric result should have null value and an internal reason status (`unresolved_formula`, `insufficient_evidence`, or `unavailable` as appropriate); do not manufacture a numeric estimate. A future projection is a separate forecast with separate provenance.
