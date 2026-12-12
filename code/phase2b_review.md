# Phase 2B independent review and corrective pass

## Work performed

Reviewed the actual retrieval code, tests, raw brief bytes, SQLite schemas and case package. The original briefs are UTF-8. The `Target` brief contains U+2019, U+201C/U+201D, an em dash and `Target’s`; it contains no UTF-8 replacement-character sequence. The loader used `Path.read_text(encoding="utf-8")`, which preserves these characters. The earlier sample JSON was captured through PowerShell's default output redirection, introducing a UTF-16/console encoding artifact. The CLI now writes JSON directly with UTF-8 and the package is regenerated from it.

Warnings now identify report rows with unknown settlement, reports unavailable by cutoff, missing measurement definitions, absent outcome/secondary evidence, unknown scope eligibility, missing ads and ad/campaign mismatches. Empty video and experiment results remain valid empty results. Required database/table/query failures raise typed retrieval errors; invalid identifiers raise `ValueError` and unknown cases raise `KeyError`.

## Temporal semantics

`delivery_date` is treated as event time. `reported_on` is treated as evidence availability under the challenge's reporting contract. Outcome and secondary tables have nullable `settles_on`; where absent, evidence remains `settlement_unknown`. The secondary table's `window_days` is a duration but has no start or end timestamp. Outcome rows do not have a generic observation duration. No settlement date is inferred from `window_days`.

Rows reported after `as_of` are status `pending`, and historical deliveries after `as_of` are excluded from the package. The data does not document whether `reported_on` means first publication or a later snapshot timestamp; this remains an assumption for Phase 2B.

## Budget concepts

`request_budget_usd` is exposed separately from historical delivery `spend_usd`. Scope `max_spend_usd` remains in scope evidence. No future `allocation_usd` is produced. These fields must not be substituted for one another.

## Case validation

The regenerated `sample_evidence_case_36.json` is checked for matching request/brief campaign IDs, unique scopes/deliveries/reports, delivery-to-scope and delivery-to-ad linkage, campaign-consistent client ads, evidence source IDs, cutoff statuses, warnings and separate budget/spend concepts. Cases 01, 36 and 37 are covered by integration tests. No recommendation or scored output is generated.

## Unresolved ambiguities

- The authoritative meaning of `reported_on` (publication versus snapshot) is not formally defined in the database schema.
- NULL `settles_on` cannot be resolved from `window_days`; a metric-specific completion rule is not supplied for every report.
- A/B and video-segment tables have no settlement field. Their evidence is marked available by `reported_on`, but completion semantics remain unknown.
- A report may have `count=NULL`; this is preserved as raw unavailable information and never converted to zero.
- Missing report rows are warned about, but the data contract does not guarantee that every delivery must have an outcome or secondary row.

## Test results

Full suite command: `python -m pytest -q code/tests` — **13 passed**.

The regenerated case 36 package has matching `case_36` / `campaign_02` request and brief identifiers; 1 eligible scope, 0 ineligible scopes, 0 unknown-eligibility scopes, 2 historical deliveries, 2 same-campaign ads, 4 outcomes, and 2 secondary reports. All package deliveries are at or before the request cutoff; report IDs and delivery IDs are unique; delivery spend remains separate from request budget. The package preserves `Target’s`, includes 10 evidence-derived warnings, and retains `settlement_unknown` statuses. Cases 36, 37, and 38 are exercised by integration tests.
