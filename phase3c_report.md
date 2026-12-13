# Phase 3C — Executable Allocation Engine

## Result

Phase 3C adds a deterministic allocation gate and production audit outputs. The allocator funds only a unique best candidate when its primary metric is confirmed and settled, the comparison group is aligned, a requested secondary limit passes, lineage is present, and scope/ad spend and capacity constraints are explicit in USD. Ties, incomparable metrics, unsupported metrics, missing limits, and ambiguous capacity preserve the budget as unallocated.

## Metric readiness

`outputs/phase3c/metric_executability_report.csv` records primary registry specifications and every scored request's secondary metric. It separates formula provenance from execution readiness and reports source row availability, null/unsettled counts, unresolved requirements and the blocking reason. The registry has no approved primary calculator; source-explicit formula text does not promote a metric to executable.

## Operational capacity

Candidate exclusions apply request scope eligibility and `as_of` to the latest unambiguous scope/ad limits. `max_spend_usd` is a documented USD ceiling. `remaining_capacity` is integer-valued but has no unit contract, so positive values cannot be converted to spend and do not qualify as verified USD capacity. Excluded pairs and reasons are recorded in `outputs/phase3c/candidate_exclusion_report.csv`.

## Outputs and validation

`outputs/phase3c/output.csv` and `sample_output.csv` use the challenge's exact eight-column schema. `allocation_audit.csv` records each scored request's allocation, remaining budget, constraint checks and rationale. `phase3c_summary.json` reports coverage, abstentions, allocations and exclusion counts. The runner is `python -m phase3c.run` from the `code/` directory, or `python code/phase3c/run.py` from the repository root after adding `code/` to `PYTHONPATH`.

`code/phase3c/evaluate.py` generates one deterministic verdict per scored request at `code/evaluation/evaluation.md`. `code/evaluation/usage_report.md` records that the run used no model provider or model calls.

## Completed run

- Scored: **500/500**, 0 processing failures, **0 allocations**, 500 abstentions, USD **70,136.00** unallocated.
- Sample: **37/37**, 0 allocations.
- Metric readiness: **63 specifications** (30 primary and 33 secondary), **0 ready**. All primary execution states remain blocked, require contract approval, or require source linkage. Five request-level secondary formulas are source-explicit but remain blocked at the report-linkage and settlement gates.
- Candidate exclusion audit: **7,328 scored** scope/ad pairs and **890 sample** pairs. Scored reasons: 3,465 have no limit effective and reported by `as_of`; 2,822 are ineligible scopes; 557 lack a scope spend cap; 338 lack remaining capacity; 138 have a zero scope cap; 13 have a zero ad spend cap. (The CSV includes the full per-pair breakdown and limit lineage.)
- Capacity source: **792** rows across **424** scope/ad pairs; **194** pairs have multiple dated rows and **0** latest-date ties. All rows have a USD spend ceiling; **774** lack `remaining_capacity`, **17** report zero, and **1** reports positive capacity. That positive row is for a sample request and has no documented unit, so it is excluded rather than treated as USD.
- Evaluation: **500 PASS, 0 FAIL**; each case verdict checks case coverage, exact schema, JSON shape, request reference, unconfirmed primary metric, and full budget abstention.
- Validation: `python -m pytest -p no:cacheprovider -q code/tests` → **148 passed, 1 skipped, 1 xfailed**. Independent output validation confirmed exact columns, ordered case coverage, valid JSON arrays, no duplicates or negative amounts, budget reconciliation, no future cited outcome/secondary reports or limits, no unsupported confirmed primary values, and full allocation/readiness audit coverage.

The zero allocation result follows from concrete blockers: no metric spec is approved for execution, and no scored candidate pair passes the as-of capacity and eligibility screen. Historical delivery spend and the numeric `remaining_capacity` value were not used as allocation dollars.
