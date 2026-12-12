# Calculation edge cases found in source data

| Case | Observed source evidence | Risk / required handling |
|---|---|---|
| Zero denominators | secondary_reports: 0 | No observed zeros, but guard division; undefined is not zero. |
| Missing numerator/denominator | secondary_reports: 77 NULL numerator; 0 NULL denominator | Preserve unavailable; do not coerce to zero. |
| NULL outcome counts | outcome_reports: 62 | Cannot count as zero or pool as a numeric outcome. |
| Missing measurement definitions | 4049 of 4571 outcome rows | Do not claim qualification or deduplication beyond the request/brief evidence. |
| Multiple outcome rows | 2133 delivery IDs have multiple outcome rows | Mostly distinct funnel/outcome event rows; select exact event/stage/report and avoid duplicate-counting. |
| Missing settlement dates | outcome_reports 4509; secondary_reports 2116 | `settlement_unknown`, not confirmed; `window_days` does not give a start date. |
| Future reports | Filter `reported_on > as_of`; examples include sample rows exposed as pending by Phase 2B validation | Never allow them into historical values. |
| Returns/cancellations | Explicit in briefs and question text for Target/Apple, Bose, toy/product retail and other product campaigns; signed definitions sometimes enumerate exclusions | Respect units versus orders and return-window completion; do not subtract both a net contribution term and a separately accounted cost twice. |
| Natural-language financial terms | Example request IDs: case_36, case_569, case_532 (signed per-unit terms); case_518 (offer credit/media cost); case_626 (first-order credit); case_495/case_500 (effective shared caps) | Parse source text as request-specific terms with dates, units, scope and already-included costs; structured blanks do not mean absent. |
| Provisional/contradictory metrics | Outcome definitions mention dashboard placeholders, partial exports, migration reconciliation and planning-deck attribution | Prefer qualifying reconciled reports; do not select higher counts based on stage/name alone. |
| Secondary limits | Request operator plus limit; 33 distinct secondary metric names across 500 requests and varied operators/limits | Calculate the exact metric/cohort and compare using `<`/`<=` semantics without rounding across the threshold. |
| Multiple windows/deliveries | reports keyed per delivery; secondary `window_days` may vary; request asks sometimes refer to pooled placements | Pool only aligned windows, metric definition, attribution, and disjoint cohorts. Preserve delivery-level evidence. |
| Partial/unknown records | Phase 2B validation aggregates show partial and settlement-unknown statuses | Never downcast to confirmed. |

No formula is inferred where source records omit needed definition, denominator, costs, cohort or settlement information.
