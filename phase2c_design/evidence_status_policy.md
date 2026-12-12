# Evidence Status Policy — legacy summary and supersession notice

**Normative downstream policy:** use `evidence_eligibility_contract.md` to decide if evidence may enter a metric, and `metric_status_propagation_contract.md` to summarize computed metric status. This file is retained as a Phase 2C-A historical summary; where it conflicts with the two contracts, those contracts supersede it.

## Statements that remain valid

- Internal Phase 2B statuses are `confirmed`, `pending`, `partial_window`, `settlement_unknown`, and `unavailable`.
- The output guide does not permit `settlement_unknown`; it permits `confirmed`, `pending`, `unavailable`, `partial_window`, and `projected`.
- Future reports are not available at as_of. A known future settlement date means not settled at cutoff. NULL settlement cannot be assumed complete.
- Multiple reports remain distinct by report ID, metric/event, stage and definition until snapshot/additivity behavior is established.
- `window_days` has no supplied anchor and cannot be used to infer a settlement date.
- A/B/video evidence without settlement fields cannot independently establish a settled outcome metric.

## Statements superseded or narrowed

- The older table mapping “confirmed” for any non-settling record published by cutoff is superseded for downstream metric computation. The current Phase 2B engine marks A/B and video rows `confirmed` on `reported_on <= as_of`; that is a retrieval-layer availability label only. For A/B design metadata, settlement is not required for that role; for a linked endpoint, evaluate endpoint settlement separately. For video diagnostics, settlement may be not applicable while period completion remains a separate gate. If either is used as a settled primary outcome, represent settlement as unknown. Never propagate the retrieval label as proof that a primary endpoint settled.
- “Missing report / NULL metric / zero denominator → unavailable” remains appropriate for a metric result, but an absent report, a NULL value and a denominator of zero are distinct reasons and must remain distinguishable in diagnostics.
- The older simple internal-to-output table is superseded by deterministic multi-input precedence in `metric_status_propagation_contract.md`, including formula uncertainty and all limiting inputs.

## A/B and video treatment

For A/B rows and video segment rows, if `reported_on <= as_of`, mark the record available by cutoff. The existing engine's `confirmed` status for those rows must be interpreted as legacy retrieval status, not settlement confirmation. For an A/B design row, settlement is not required for its design-metadata role; linked endpoint settlement is checked on outcome/secondary evidence. A video segment may support a defined engagement diagnostic where settlement is not required, but its observation-period completion still needs a known rule. If either source is used as evidence for a settled primary conversion outcome, its missing settlement field means settlement is unknown and confirmed eligibility is blocked.

## Translation into metric eligibility

Phase 2B source status is one input to metric-specific eligibility, not the eligibility decision itself:

- outcome/secondary `confirmed` is eligible only if the MetricSpec's exact definition, cohort, window, settlement and other requirements pass;
- `settlement_unknown` is ineligible for a confirmed settled metric, though it remains visible and may support a separately specified partial diagnostic;
- `partial_window` can enter only a metric contract that explicitly permits that partial observation, retaining partial status;
- `pending` is excluded from as-of values;
- `unavailable` does not become zero;
- A/B/video retrieval `confirmed` means available-by-cutoff only. Diagnostic use is permitted when the diagnostic specification says so; primary metric use requires primary evidence from eligible endpoint reports.

The phrase “diagnostic use” does not authorize a causal claim or financial allocation. Comparability requirements still apply.
