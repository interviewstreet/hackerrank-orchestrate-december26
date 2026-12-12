# Metric Comparability Contract

Comparability is a pairwise decision with its own status: `direct`, `caveated`, `insufficient_evidence`, or `not_comparable`. Evaluate every required dimension and store evidence for the decision.

| Dimension | Direct comparison requirement | Caveat or refusal condition |
|---|---|---|
| Success event/definition | Exact same qualifying event, stage, definition, counting unit and exclusions | Different or missing definition; upstream funnel event vs outcome => not comparable for primary outcome |
| Attribution | Same attribution model, qualifying attribution window and eligibility rule | Missing/different model => insufficient or not comparable |
| Measurement window | Same anchored start/end or same defined duration anchored identically, with complete windows | Different, overlapping, partial or unknown bounds => caveated/insufficient; never pool blindly |
| Audience/eligibility | Same audience definition and eligible population; no unknown eligibility | Different audience/unknown eligibility => caveated or refuse causal generalization |
| Geography | Same market or an explicit transportability justification | Market changes can alter stock, fulfillment, language, pricing and service; caveat |
| Channel/placement | Same channel and placement for creative isolation | Different placements confound creative comparison |
| Device/OS/language | Same where response/path differs or request tests language/device | If varied, cannot attribute effect to creative element alone |
| Reporting/settlement | Both endpoints available, complete and settled under same rule | pending, partial, settlement_unknown, missing definitions or one-sided reporting => insufficient for final result |
| Volume | Cohort counts, denominator and exposure are known; sample-size adequacy policy exists | No significance/precision policy is currently source-defined; volume alone cannot establish statistical significance |
| Financial basis | Same currency, contribution basis, effective dates, included credits/returns/media and unit | Differing/unresolved economics => not comparable on net value |
| Experiment design | Same comparison ID and assigned arms; assignment method supports inference; variable isolated and held fixed fields match claim | Observational comparison or multiple changed factors supports whole-ad association only, no causal element credit |

## Claim strength

- `direct`: all spec-required dimensions align; comparison may describe the observed metric difference, with uncertainty limits.
- `caveated`: descriptive comparison is possible but at least one nonfatal dimension differs; list each caveat, avoid causal language.
- `insufficient_evidence`: missing/unknown inputs prevent a defensible comparison.
- `not_comparable`: metrics or populations have incompatible definitions/bases.

Completed A/B test arm records do not by themselves provide endpoint results. Match arm delivery IDs to outcome/secondary evidence and apply status policy. Video segment engagement is diagnostic, not conversion evidence. Peer campaigns can inspire creative ideas; benchmark only when objective, audience and measurement window are comparable per challenge statement.
