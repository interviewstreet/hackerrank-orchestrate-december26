# Metric Status Propagation Contract

This document is normative for downstream metric-result status selection. `evidence_eligibility_contract.md` is normative for whether an input may participate. Individual evidence status is never overwritten by a computed summary.

## 1. Separate evidence and result status

Every input evidence record keeps its own source ID, raw value (including NULL), report/delivery IDs, availability, period completeness, settlement state, definition-known state, metric eligibility, and evidence status. A computed metric has a separate summary `result_status`, selected by the deterministic procedure below, plus `limiting_inputs[]` containing **every** required source ID and each limiting status/reason. The metric must not rewrite input statuses to match its summary.

Evidence statuses: `confirmed`, `pending`, `partial_window`, `settlement_unknown`, `unavailable`.

Metric-result statuses: the evidence statuses plus `unresolved_formula`, `insufficient_evidence`; `not_comparable` is only for a pairwise comparison. `projected` is for a separately supported forecast, not historical evidence.

## 2. Deterministic result selection

Evaluate these gates in order. Stop at the first applicable result; retain all inputs and their statuses even when a higher-priority gate determines the summary.

1. **Formula gate:** if provenance is `unresolved`, required formula components conflict, or the spec is not executable, select `unresolved_formula`. Do not compute or expose a numeric result even if some operands are numeric.
2. **Specification/definition gate:** if the formula is known but a required definition, request parameter, population or source selector is missing/ambiguous, select `insufficient_evidence`.
3. **Required-value gate:** if a required value is NULL, a required record is absent, arithmetic is undefined (including denominator zero), malformed, or otherwise unusable, select `unavailable`.
4. **Pending gate:** otherwise, if any required input is `pending`, select `pending`.
5. **Settlement-unknown gate:** otherwise, if any required input is `settlement_unknown`, select `settlement_unknown`.
6. **Partial-window gate:** otherwise, if any required input is `partial_window`, select `partial_window`.
7. **Confirmed gate:** select `confirmed` only if every required input is eligible, available by as_of, measurement period complete under a known rule, settled when required, definition-known, numeric and valid.
8. Otherwise select `insufficient_evidence`; an unclassified state must never default to confirmed.

This order intentionally makes `unavailable` outrank `pending` when both exist: a known required operand is missing/unusable now, even if another expected report may arrive later. It makes `settlement_unknown` outrank `partial_window` because the latter has a known future settlement date while the former has no established completion date. The full statuses remain visible in `limiting_inputs[]`.

| Required input statuses/condition | Metric summary | Required retained detail |
|---|---|---|
| confirmed + settlement_unknown | settlement_unknown | Both input IDs/statuses; name the NULL/malformed settlement field |
| confirmed + partial_window | partial_window | Both IDs/statuses and known window/settlement date |
| pending + unavailable | unavailable | Keep pending and unavailable IDs; say which required value/report is missing and which is future |
| settlement_unknown + partial_window | settlement_unknown | Keep both; unknown settlement prevents declaring the composite's window complete |
| confirmed + NULL required value | unavailable | Keep the source ID, raw NULL and reason; NULL is never zero |
| any numeric inputs + unresolved formula | unresolved_formula | No computed value; list missing formula rules and all inspected source IDs |
| all required inputs confirmed | confirmed only if all eligibility and formula gates pass | List all contributing IDs and formula version |

No combination containing pending, partial_window, settlement_unknown, unavailable, unresolved_formula, or insufficient_evidence can produce `confirmed`.

## 3. Composite details

The summary is one deterministic status, not a replacement for input states. `limiting_inputs` contains all records failing any required gate, ordered by `(source_table, source_id)` for determinism. `included_source_ids` and `excluded_source_ids` are stable sorted lists. A missing report has no source ID; record the expected selector/key and reason in `missing_inputs[]`. A metric with one available numerator and one unavailable denominator cannot be computed as a partial ratio unless the MetricSpec explicitly defines that partial computation.

For a comparison, compute each arm metric independently first. If either side is not eligible for the comparison criteria, the comparison status is `not_comparable` or `insufficient_evidence`; do not alter the arm metric statuses.

## 4. Serialization to `dataset/output_json.md`

Allowed decision metric output statuses are exactly `confirmed`, `pending`, `unavailable`, `partial_window`, `projected`.

| Internal metric summary | Output `status` | Value behavior and explanation |
|---|---|---|
| confirmed | `confirmed` | Emit value only with fully eligible and complete evidence refs |
| pending | `pending` | Value must be `null` unless output contract and source clearly support a separately labeled partial value; explain future input |
| partial_window | `partial_window` | Emit a partial value only if the metric contract defines what it represents; explain incomplete bounds |
| settlement_unknown | `unavailable` | Value `null`; detail explicitly “settlement unknown”; preserve internal status and source IDs in evidence refs |
| unavailable | `unavailable` | Value `null`; explain missing/NULL/undefined input |
| unresolved_formula | `unavailable` | Value `null`; detail formula unresolved and list required decision |
| insufficient_evidence | `unavailable` | Value `null`; detail exact missing evidence/definition/parameter |
| not_comparable | No special decision-metric status | Keep each arm's permitted status; express comparison limitation in comparison finding/rationale |
| projected | `projected` | Only for supported forecast; include assumptions/model and uncertainty, not historical evidence |

Serialization is deterministic and follows the output object shape: always provide `name`, `value`, `unit` and an allowed `status`; `value` is numeric only when that status and metric contract permit it, otherwise it is JSON `null`. For a secondary metric, also provide the request's `operator` and `limit`, and set `meets_limit` to `null` unless eligible evidence establishes true or false. Do not add internal-only status literals or extra keys to a decision-metric object.

Emit one result object per decision-relevant ad/scope/metric identity (and per arm where the comparison contract requires arm metrics). Sort deterministically by metric identity, then scope ID, ad ID and arm ID, with NULL identifiers ordered last. Keep `source_id` and concise support/limitation detail in `evidence_refs_json`; put comparison-level caveats in the supported `comparisons_json` fields. Do not invent a `detail`, `limiting_inputs` or internal-status field inside the decision-metric object. The mapping does not convert internal uncertainty into confirmation.
