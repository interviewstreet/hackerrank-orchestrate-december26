# Final evidence audit · 13 December 2026

Use revised/output.csv with revised/code.zip. The output at this directory's top level is a replay of the frozen reference. The original checkout's artifacts remain separate. The draft transcript excludes the resumed session. After closing it, run candidate_final\after_close.cmd from the original checkout, review the staged JSONL for privacy and completeness, then run candidate_final\after_close.cmd --reviewed. Use after_close/chat_transcript.zip in this directory. No upload is performed.

| Local measure | Frozen | Revised |
|---|---:|---:|
| PASS / NEEDS_REVIEW / FAIL | 483 / 17 / 0 | 483 / 17 / 0 |
| Fully withheld | 6 | 6 |
| Public allocations | 37/37 | 37/37 |
| Public creative precision and recall | 7/7 each | 7/7 each |
| Public comparison ID precision and recall | 9/9 each | 9/9 each |
| Public citation ID precision and recall | 741/949 and 741/752 | 741/949 and 741/752 |
| Scoring API calls / tokens / cost | 0 / 0 / USD 0 | 0 / 0 / USD 0 |

The public examples are development checks. Internal checks cannot establish hidden accuracy. The unchanged candidate evaluator retains all 17 flags. The earlier legacy checker returns 482 / 17 / 1. Its nonzero exit identifies case_451. The candidate accepts shopping for a named toy's fan as gift-focused copy in the context of the brief. Explicit gift wording is absent. See revised/code/evaluation/review.md for records and competing interpretations.

## How to inspect the evidence

Start with evidence_checklist.csv for all before/after allocations, source IDs, limits, open questions and release requirements. delivery_audit.csv separates deliveries. sensitivity.csv gives conditional count ranges and thresholds. Counts of feasible states are not probabilities. Predictions assume continued historical yield per dollar within the stated caps. changes.csv compares the comparison fields. assignment_retests.csv details the four revised interventions. No spending changed.

* Case_642 stays within 2% at all three possible misroute counts. Case_643 spans 1–3% and can change leaders at the 2% limit. Wait for the scheduled reconciliation.
* Cases 85, 89, 128, 200, 222, 302, 399, 437 and 561 have pending secondary counts. For a positive denominator D and ceiling L percent, the largest compliant integer is floor(D × L / 100). Both zero and D remain feasible under the binary assumption. Changing D cannot establish compliance without a numerator. The D ± 1 examples illustrate threshold sensitivity. The missing reports are scheduled after the decision deadlines.
* Case_58 has two pending primary counts. Standalone break-even tests require at least 34 and 22 events to outperform the funded control. No finite maximum is documented. Do not add provisional snapshots to later reports.
* Cases 52, 219, 541 and 596 exclude ineligible supplemental scopes. Control has lower observed cost in each original eligible pair. No individual roster keys establish disjoint assignment. The revised tests prepend only the recorded opening line. Require roster reconciliation, randomization, power and mature readout before launch. Zero reserve means the full two-arm quote plus setup needs funding. No signed price supports an exact dollar estimate.
* Case_192 uses identical source video, workout copy and Shop now CTA. Review frame_manifest.csv and native frames for deliveries 2072 and 2073. Across 243 frames, the oblique view at 3.066667 seconds remains disputable. The profile at 33.566667 seconds supports ad_201. Its lower cost per order and compliant returns support the same USD 150 booking with or without ad_200.

## Regression scope

Both runs passed 14 unit tests, 500 future-data full-plan checks and 500 false-claim allocation checks. All injected budget breaches and forged causal assertions failed. Each of 66 changed media paths, frame references, descriptions and CTA evidence mutations failed. In separate button substitution tests, 40 failed and 26 required review. Formatting changes had 63 passes and 3 reviews. Tests cover their fixtures only. Two sample OCR diagnostics concerned invalid image boxes. Scoring used local annotations and OCR, with some shared retrieval, phrase checks and build-dependent OCR. No live model was used in the scoring run. The independent audit covers the 17 open rows. Other rows rely on automated checks.


Clean extraction with the same local dependencies reproduced output.csv, traces.jsonl, usage.json, evaluation.md and usage_report.md byte for byte. See revised/assessment_500.csv for 477 verified allocations, six verified full holds and 17 unresolved decisions. All 500 budget, eligibility, cutoff and secondary checks passed. Of 201 experiments, 198 are deferred and three pass feasibility checks.
