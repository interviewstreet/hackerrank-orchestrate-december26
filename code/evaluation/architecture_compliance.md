# Architecture compliance

One entry point: `python code/main.py`. Status of each component for the submitted run.

| Component | Status | Evidence | Limit |
| --- | --- | --- | --- |
| Parser, temporal retrieval, solvers, comparisons | Active | all 500 traces | Keyed on request wording families |
| Screening and completeness | Active | `completeness` step | Rules cannot judge quality |
| Multimodal advisor with repair | Active | `creative_advice` attempts | One visibility miss found by hand |
| Decision 1 routing and evidence screening | Rejected, off (`AGENTIC=1`) | `consolidated_report.md` section 5 | 30/37 intents against the parser's 36/37 |
| Deep Agent recovery | Rejected, off (`AGENTIC=1`) | `results/benchmark.json`, `results/review.json` | 6/25 factual and useful against 21/25 |
| Cited-time reconciliation | Active | `timestamp_reconcile` step, `results/timestamps.json` | Only frame-verified elements |
| Candidate selection | Active | `creative_advice.selection`, `tests/test_runtime.py` | |
| Claim-level provenance | Active, partial coverage | `claim_provenance` step, `analysis.md` | Many factual sentences unattributed |
| Quota broker | Active | `agent/quota.py`, failover test | One process |
| Bounded concurrency | Active | `WORKERS`, concurrency test | Threads, not async |
| Recovery from network, quota, invalid replies | Active | `tests/test_runtime.py` | Fault tests use fake calls |
| Certificates, sensitivity, uncertainty | Active, written by the run | `certificates.jsonl`, `analysis.md` | Observational data; sampling noise only |
| Metamorphic tests | Active (tests) | `tests/test_metamorphic.py` | Twelve relations; solvers without clearance verdicts |
| Independent allocation verification | Active in evaluator | `verify_discrete.py`, `checks.py` | Not inside the run |
| Independent model review | Partial | `evaluation/judge.py` | Subset of cases |

No model output overrides eligibility, money, metrics or evidence dates.
