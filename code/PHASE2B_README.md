# Phase 2B evidence and retrieval engine

Run from the repository root:

```powershell
python code/evidence_cli.py case_36 --output code/sample_evidence_case_36.json
python code/audit_all_samples.py
python -m pytest -q code/tests
```

The complete 37-sample retrieval audit is written to `phase2b_audit/all_cases_summary.csv`, `phase2b_audit/all_cases_report.md`, and `phase2b_audit/failure_cases.json`. Sample requests are added to the retrieval index alongside scored requests so worked examples can be retrieved by the same engine.

`EvidenceEngine.build_case_evidence(case_id)` returns a typed, JSON-serializable evidence package. SQLite files are opened with `mode=ro`; queries are parameterized; report rows are retrieved independently by `delivery_id` to prevent report joins from multiplying delivery metrics. The package preserves source identifiers and raw records. `request_budget_usd` is the new decision budget; `DeliveryEvidence.raw.spend_usd` is historical spend; scope caps remain on the scope records; future allocation amounts are not calculated in this phase.


Briefs are read as UTF-8 without replacement decoding. The JSON CLI writes UTF-8 directly. Retrieval failures raise typed exceptions with database/table/query context; a successful zero-row experiment or video query remains an ordinary empty collection. Warnings cover missing reports, unknown settlement, missing measurement definitions, and broken source relationships.

`reported_on` is treated as report availability based on the challenge's reporting language. `delivery_date` is the delivery event date. Outcome and secondary evidence require `settles_on` to be present and no later than `as_of` for `confirmed`; future settlement is `partial_window`, a later `reported_on` is `pending`, and NULL settlement is `settlement_unknown`. This conservative state avoids inferring completion from `window_days`. The schema has 4,509/4,571 outcome and 2,116/2,193 secondary rows with NULL settlement dates; `window_days` describes a duration but the data does not establish the window start or authorize deriving a settlement date. Video segment and A/B rows have no settlement field, so only their `reported_on` cutoff is applied. Ambiguities and operational details are in `phase1_audit/independent_review.md`.

The engine is retrieval and evidence packaging only. It does not calculate recommendations, optimize allocations, or generate the scored output.
