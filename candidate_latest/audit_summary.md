# Candidate latest audit summary

## Result

Fresh planner and unchanged original evaluator ran over all 500 requests. Result is **483 PASS, 17 NEEDS_REVIEW, 0 FAIL**. No case verdict or allocation changed. `output.csv` matches `candidate_final/revised/output.csv` byte-for-byte.

The independent assessment found 477 verified correct allocations, six justified full abstentions, 17 unresolved evidence cases, and no assessment errors. It does not convert the original 17 review flags into PASS.

## Cutoff audit

The audit read the original SQLite campaign sources and briefs. Delivery dates, report publication dates, settlement dates, and approval effective/report dates were checked against each request's `as_of`. Reports with later publication or settlement dates remain unresolved. Source references and denominators were checked, duplicate reports were excluded, and eligible scopes were separated from refill or out-of-scope cohorts.

- `evidence_checklist.csv` records all 17 cases, the original verdict, supporting records, allocation before and after, validity, uncertainty, and release evidence.
- `sensitivity.csv` records 13 pending measurement rows, feasible count bounds, pass thresholds, and winner sensitivity. Count states are not probabilities.
- `assignment_retests.csv` records four retest plans, excluded cohorts, required funding and launch deferral.
- `delivery_audit.csv` records eligible and excluded delivery-level evidence.
- `changes.csv` compares the fresh output with the earlier baseline.

The case split is 12 measurement flags, four contaminated assignment flags, and one visual approval flag. Case_642 is robust over the signed feasible completions. Case_192 has the same selected allocation whether the disputed creative is approved or excluded. Neither result resolves its existing review flag. The four assignment cases still lack roster keys establishing cohort independence. Pending measurement outcomes remain unresolved where they could change the ranking or guardrail result.

## Regression

`regression_audit.log` records successful runs of the 14 unit tests, future-data and false-claim probes, stress, mutation, swap and score checks, and the public sample run. The full planner and original evaluator also completed successfully. Assessment confirms 500/500 budget, eligibility and historical cutoff checks, and reproducibility against the independently generated final candidate.

The run used Python 3.13.17. Python 3.12 was not installed in this environment. OCR-dependent checks used existing cached observations from the same source media because `tesserocr` and the Tesseract CLI were unavailable. A fresh machine should install the documented OCR runtime for an uncached reproduction.

No artifacts were uploaded or submitted. `candidate_final/revised` was not modified.

## Additional media review

Rechecked four consecutive frames from ad_200 at 3.033333–3.133333 seconds, inside its served interval. The blue clip is visible on the wearer's ear while she runs. The camera angle remains three-quarter toward the wearer, so the signed side-on requirement is still open. A comparison frame from ad_201 at 33.566667 seconds shows a clearer side profile. Asset and PNG SHA-256 values are recorded in new_evidence_frames.csv. This supports the uncertainty review and does not justify changing case_192's verdict or allocation.
