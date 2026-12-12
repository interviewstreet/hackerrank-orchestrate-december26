# Request Parameter Resolution Contract

Request parameters are not metric definitions. Store them in a separate immutable, provenance-bearing `ResolvedRequestParameters` object.

## Parameter sources and precedence

| Rank | Source | Examples | Rule |
|---:|---|---|---|
| 1 | Explicit structured request CSV | budget_usd, objective, success_event, outcome_value_usd, incentive_cost_usd, secondary metric/operator/limit, as_of, decision_deadline | Authoritative for its named field unless malformed; never override silently. |
| 2 | Explicit request question term | signed contribution by SKU, threshold “at least N confirmed outcomes”, fee, credit, cost basis, cap date, fixed cohort/unresolved maximum | Apply only when semantically understood and attributable to a named parameter. Save exact quote/span, units, dates, target, parsing rationale and confidence/review state. |
| 3 | Campaign brief default | general budget/test allowance, qualifying language, deadline | Context/default only if request does not override and parameter is not request-scoped. Preserve both original and selected value. |
| 4 | Database-derived record | reported spend/outcome count, current cap, effective date, report status | Value is evidence with source ID and as_of eligibility; not a request instruction. |
| 5 | Missing/ambiguous | conflicting terms, unclear value basis, incidental number | Mark unresolved; no fallback to zero or inferred campaign default when scope differs. |

“Precedence” resolves identical parameter semantics only. If sources refer to different scopes (campaign budget versus current remaining request budget), retain both. If same parameter conflicts and no explicit override language/effective date rule resolves it, return conflict/unresolved.

## Text extraction contract

The 288/500 flag from Phase 2C-A is a broad lexical detector, not 288 verified parameter sets. It must not be consumed as truth. A semantic extraction must:

- classify parameter kind (currency amount, per-unit contribution, incentive, fee, percentage, threshold, duration, cohort size, effective date, cap, stock/availability bound, etc.);
- retain exact quote and character offsets in original UTF-8 request text;
- normalize value and unit without losing original surface form;
- bind to ad/SKU/market/arm/cohort and effective/reported date when stated;
- state included/excluded components (returns, credits, media spend) when stated;
- distinguish a request instruction from cited historical fact or hypothetical question;
- record parser provenance and require review when ambiguity remains.

Do not classify years, IDs, timestamps, arbitrary counts, or dates as financial parameters merely because they are numeric.

## Net value safety

For `net_value`, require an explicit signed value basis per unit/order/cohort and explicit handling of media, incentive, credits, returns and cancellations. If the signed term says it already includes returns or offer credits, do not subtract them again. If any required term or scope is unknown, metric is unresolved/insufficient; missing `outcome_value_usd` or `incentive_cost_usd` is not zero. Request text cases with signed per-unit terms or offer/media costs require case-specific interpretation, not campaign-level hardcoding.

## Output object fields

`parameter_id`, `case_id`, `campaign_id`, `name`, `raw_value`, `normalized_value`, `unit`, `currency`, `scope`, `effective_from`, `effective_to`, `source_kind`, `source_ref`, `source_quote`, `span_start`, `span_end`, `precedence_rank`, `resolution_status` (`resolved`, `ambiguous`, `conflict`, `missing`), `included_components`, `excluded_components`, `parser_version`, `review_note`.

No unresolved/conflicting parameter may be silently emitted as an executable numeric input.
