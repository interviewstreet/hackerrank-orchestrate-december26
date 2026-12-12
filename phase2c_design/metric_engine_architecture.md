# Proposed metric engine architecture (design only)

No calculator is implemented in Phase 2C-A.

1. **Request parameter resolver**: keep CSV fields and question-derived terms as separate provenance-bearing inputs; resolve conflict by explicit precedence rules only after product review.
2. **Metric specification registry**: exact campaign/event/metric key with formula status (`source_explicit`, `derived_under_contract_candidate`, `unresolved`), units, eligibility, dedupe key, windows, and constraints. Candidate formulas are non-executable until an approved derivation and all required gates are present.
3. **Evidence selector**: consume CaseEvidencePackage; filter by case/scope/ad/delivery, exact event or secondary metric, and as_of status before aggregation.
4. **Aggregation planner**: choose count, ratio, cost, units or financial family only when the spec permits; group on original report IDs and preserve delivery-grain spend separately.
5. **Status propagator**: retain all source statuses. A composite metric is no more complete than its limiting required input; explicit precedence is needed when confirmed primary and unknown secondary evidence coexist.
6. **Metric result ledger**: store formula version, input source IDs, values, units, window, cutoff, status, exclusions, and warnings for reproducibility.
7. **Validation**: test zero and NULL separately, unique source IDs, report selection, no duplicate spend, units, boundaries and as_of leakage.

Before Phase 2C-B, obtain decisions on unresolved metric formulas and the mapping from `settlement_unknown` to output statuses. This document specifies architecture only.
