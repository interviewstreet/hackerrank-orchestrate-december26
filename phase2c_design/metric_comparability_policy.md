# Metric comparability policy

Metric-name equality is necessary in some comparisons but never sufficient. Apply these checks before pooling or ranking:

| Dimension | Directly comparable | Caveat / not comparable |
|---|---|---|
| Qualifying event and definition | Same exact event, stage, qualifying rule, dedupe unit and definition | Similar label with different fulfillment, retention, eligibility, attribution or product rules is not directly comparable |
| Attribution and measurement window | Same attribution rule and fully aligned observation window | Different or unspecified windows: caveat/insufficient |
| Audience and eligibility | Same approved audience and eligibility logic | Different audiences or an ineligible/NULL-eligibility scope cannot support direct causal comparison |
| Geography, channel, placement, device, OS, language | Held fixed for creative isolation | Differences are confounders; can be operationally comparable only with explicit caveats and support |
| Delivery volume | Adequate and transparably similar exposure/cohort; use source counts | Unequal/small cohorts widen uncertainty; no sample-size significance method is supplied |
| Reporting completion | Both sides available and same settlement state | Pending/partial/settlement unknown against confirmed evidence is not direct comparison |
| Experiment design | Same comparison ID; arms explicitly assigned; changed and held-fixed descriptions support the claim | Different assignment method or multiple simultaneous changes supports whole-ad comparison only, not element-level causality |
| Financial terms | Same basis, effective dates, costs and included deductions | Different contribution/credit/return bases cannot be ranked without normalization supported by the request |

Classify results as `direct`, `caveated`, `not_comparable`, or `insufficient`. This is a design proposal, not an implemented comparator. Peer ads are idea sources; benchmark use additionally requires comparable goal, audience and measurement window per the problem statement.
