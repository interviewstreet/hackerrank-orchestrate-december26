# Phase 2C-C-B-A1 — Primary Registry Audit Remediation

## Summary

Both low-severity findings from `phase2c_c_b_a_primary_population_audit.md` are addressed. The registry remains an unreleased specification inventory; no metric formula was approved and no calculator or source linkage was implemented.

## Original findings and changes

### F-01 — Aggregation-grain precision

The registry schema represents `aggregation_grain` as an optional descriptive string. That supports source-grounded campaign-specific wording without schema changes.

| Campaign | Before | After |
|---|---|---|
| Cadbury (`campaign_04`) | `matched_reported_cohort_and_delivery_dates` | `same assigned poster areas and reporting dates` |
| Postman (`campaign_05`) | `matched_reported_cohort_and_delivery_dates` | `same reporting cohort` |
| AT&T (`campaign_06`) | `matched_reported_cohort_and_delivery_dates` | `qualifying households from the tested delivery dates` |

Postman’s reporting-cohort boundaries remain unresolved. Its 48-hour assigned-click qualification remains in `measurement_window`. AT&T’s seven-day activation window remains in `measurement_window`; the grain string does not replace or extend that window. Cadbury’s exact area/date cohort wording is preserved.

Only these three `aggregation_grain` values changed. Numerators, denominators, formula expressions, formula provenance, metric IDs, deduplication keys, execution readiness and approval references were not changed.

### F-02 — V1 regression assertion wording

Renamed the test to `test_v2_ids_recompute_and_v1_fixture_ids_remain_unchanged`. Its assertion still compares the set of seven hard-coded V1 metric ID strings. It does not claim to compare the complete fixture file byte-for-byte.

Updated the population report and the historical audit report to describe the assertion accurately and to mark F-01/F-02 as remediated in this follow-up. The V1 fixture was not modified.

## Regression protection

- All 30 primary metric IDs are identical to the registry at audit commit `8d93e3c4c641ff5a2938aaa7892c42bac13a6e25`.
- Registry schema and registry versions remain `1.0.0`; `released` remains `false`.
- Three source-explicit metrics remain `requires_source_linkage`.
- Twenty-five candidates remain `requires_contract_approval` with unresolved formula provenance and no formula expression, formula reference or approval reference.
- Barnes & Noble (`campaign_11`) and Bose (`campaign_26`) remain blocked and unresolved.
- No metric is approved for calculation.
- The seven V1 fixture ID strings remain unchanged. The fixture file itself was compared byte-for-byte with the audit baseline and is identical. SHA-256: `4f9106e28ffe55ed632effa83777b267ea123714d91798f09738c45ce41ba81e`.
- Typed registry loading and read-only source-reference validation passed.

## Test results

Command (PowerShell):

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'; python -m pytest -q code/tests
```

Result: **96 passed, 0 failed, 1 skipped, 1 xfailed; exit code 0.** The skipped symlink-escape test could not create a symlink in this Windows environment. The strict xfail remains the separately documented approval-attestation schema/contract case. No CI status was checked or claimed.

## Remaining limitations

- Campaign-to-delivery and campaign-to-outcome relationships remain unverified; no joins were added.
- Postman’s reporting-cohort bounds remain unresolved. AT&T’s seven-day and Postman’s 48-hour intervals do not by themselves establish source-report completion or settlement.
- Measurement definitions, settlement dates, report replacement/additivity, and physical deduplication keys remain unresolved as documented in the independent audit.
- Barnes & Noble and Bose still require signed financial basis and adjustment rules.
- The registry remains unreleased and no specification is calculation-ready.

## Scope

No formula, identity, registry schema, readiness, approval, dataset, SQLite database, campaign brief, Phase 2B implementation, scored output or prediction file was changed. No campaign join or calculator was introduced.
