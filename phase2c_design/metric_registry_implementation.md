# Phase 2C-C-A Metric Registry Infrastructure

Status: infrastructure and representative fixtures only. No metric values are calculated by this package.

## Package layout

| File | Responsibility |
|---|---|
| `code/metric_registry/models.py` | Frozen, strict Pydantic models; common fields, typed source references, five discriminated metric variants and registry integrity gates. |
| `code/metric_registry/identifiers.py` | Canonical structured identity documents and deterministic SHA-256 specification IDs. |
| `code/metric_registry/source_validation.py` | Read-only checks for repository-relative citations, request quote spans, structurally valid CSV row/field values, SQLite row keys and evidence table/column selectors. |
| `code/metric_registry/registry.py` | Schema-version checks, JSON loading, canonical serialization and atomic, locked, released-version-safe storage. |
| `code/metric_registry/fixtures/registry-v1.0.0.json` | Seven explicitly non-executable examples spanning each requested specification role. |
| `code/tests/test_metric_registry.py`, `code/tests/test_metric_registry_audit.py` | Registry model, lineage, adversarial validation, serialization, version/concurrency and no-side-effect regression tests. |

Pydantic 2 was already installed in the environment, so no package dependency was added. The project has no dependency manifest or configured type checker/linter/test configuration. Python 3.11 is used by the existing suite.

## Models and role-specific gates

`MetricSpec` is the shared, non-instantiable base. Its common fields preserve identity, source lineage, formula provenance, population classification, execution readiness, units, aggregation, deduplication, eligible sources, measurement definitions, attribution, windows, settlement, financial adjustments, null/zero handling, comparability, constraints, unresolved questions and versions. Optional numerator/denominator definitions remain optional for count and financial parameter specifications.

The registry parses `specifications` as a discriminated union on `metric_role`:

- `OutcomeMetricSpec` requires an objective and exact success event. It cannot carry a secondary metric or absorb secondary constraints.
- `SecondaryConstraintSpec` requires an exact secondary metric, a ratio or explicitly unresolved custom type, and one or more sourced request constraints. It cannot carry primary objective/event fields.
- `DiagnosticMetricSpec` records its source and must carry a comparability caveat when it remains diagnostic-only. Promotion requires a request-question reference and a non-diagnostic population classification.
- `FinancialParameterSpec` carries amount, currency, basis, target and effective/reported dates separately from metric results. A request-scoped value requires its case ID. It cannot be approved as an executable metric result.
- `ExperimentMetricSpec` requires exactly one primary or secondary endpoint identity, an endpoint spec ID, comparison/arm/delivery context, assignment method and changed elements. Registry validation resolves that ID and checks endpoint campaign, type and metric identity.

All models reject unknown fields. A specification also rejects invalid identity hashes, missing source references, missing blockers on non-approved records, duplicate registry IDs and spec/registry version mismatches.

## Provenance, classification and readiness

Three independent fields are retained:

| Field | Values | Meaning |
|---|---|---|
| `formula_provenance` | `source_explicit`, `derived_under_contract`, `unresolved` | What source/contract support exists for the formula core. |
| `population_classification` | `source_explicit`, `derived_under_contract_candidate`, `unresolved`, `diagnostic_only`, `not_applicable` | How the population plan classifies the metric role. |
| `execution_readiness` | `blocked`, `requires_source_linkage`, `requires_contract_approval`, `approved_for_calculation` | Whether later calculation gates have passed. |

The names are intentionally not interchangeable. In particular, a derivation candidate has unresolved formula provenance until an approved, versioned derivation reference is present. A source-explicit formula can remain blocked for source linkage, attribution, measurement-definition, window, settlement, aggregation or deduplication reasons. A record becomes approved only after its formula, source approvals, selectors and required family fields validate. Approved primary outcomes require explicit attribution, measurement-definition and settlement requirements, a resolved non-diagnostic population, and family-specific numerator/deduplication semantics. Approved secondary constraints require an explicit attribution decision, cohort/evidence filters, sourced operator and limit values from the same request row, numerator/denominator definitions, deduplication and settlement requirements. An approved experiment endpoint cannot outpace its approved primary/secondary definition. A promoted diagnostic needs a concrete objective and request citation; if approved as an objective it also needs a resolved population. These gates validate specification readiness only; they do not create or confirm evidence results. Formula strings are serialized as data and are never evaluated here.

The existing Phase 2B `settles_on` policy is not changed. The fixture reflects it as a required, authoritative outcome/secondary settlement field and preserves unknown settlement as a blocker. A/B and video source records remain design/diagnostic references; neither establishes a settled primary outcome.

## Source references and validation

Typed reference forms cover campaign brief sections and optional exact quotes, exact request question spans, CSV row/field values, SQLite table keys/report IDs, contract sections and versioned derivation rules. SQLite keys permit a composite key; a `report_id` must match the corresponding key component.

`load_registry` reads UTF-8 JSON and rejects malformed JSON, unsupported schema versions, unknown fields, invalid role variants, duplicate IDs and broken experiment endpoint references. With source validation enabled (the default), it additionally:

1. Resolves existing POSIX repository-relative files, refuses traversal, Windows drive/absolute paths and paths outside the repository (including symlink escapes where the filesystem allows link creation).
2. Checks brief/contract headings and keeps brief quotes inside the cited section.
3. Checks request spans against the exact question text and rejects ambiguous request IDs.
4. Parses UTF-8 CSV strictly, rejects duplicate/empty headers and ragged rows, then checks row keys and field values, rejecting missing or ambiguous rows.
5. Opens SQLite databases with a read-only URI, validates each cited key as exactly one row, and checks every declared evidence table/column selector against its schema.

This validation proves that a citation resolves; it does not prove a join, metric population, formula interpretation, campaign eligibility or evidence sufficiency. Those remain human/contract gates. Selectors list individual source tables and fields; they do not encode or execute SQL joins.

## Identity, storage and versioning

Specification IDs use canonical UTF-8 JSON with explicit field boundaries and SHA-256. Identity format V1 keeps the legacy `ms-{role}-{sha256}` namespace and its original role field sets. Identity format V2 uses `ms-v2-{role}-{sha256}` and adds secondary `unit`, financial parameter `currency`, and experiment endpoint `delivery_id` to their respective identities. The namespace and hashed `identity_format_version` make a V2 ID self-identifying. New ID generation defaults to V2; callers can request V1 explicitly to reproduce historical IDs. The model validator selects the hash rules from the ID namespace, so existing V1 fixture/release IDs remain verifiable and serialization does not silently rewrite them.

Both formats use the same canonical UTF-8 JSON encoding, stable role-specific identity field sets, and `specification_version`; registry versions are not identity fields. JSON object key ordering is canonicalized, Unicode is encoded as UTF-8, and unrelated fields such as formula text, source references and request registry version do not enter identity. V2 changes the namespace/hash for each new V2 spec, including roles whose field set did not change. V1 and V2 IDs can be read by schema `1.0.0`; the registry JSON schema itself did not change.

Registry JSON uses schema version `1.0.0`; each registry and spec records an explicit semantic version. Serialization sorts specifications and set-like references/records by canonical JSON, preserves Unicode, and preserves ordered experiment `changed_elements`. `save_registry` serializes same-target writers with a process-local thread lock and an OS file lock, writes atomically, and refuses to replace different content once the existing version is marked released. A semantic change to a released registry requires a new registry version; a changed spec meaning also requires a bumped specification version under the contract. Only schema `1.0.0` is currently accepted. Locking was exercised with concurrent threads and separate writer processes on the audit runtime; guarantees still depend on the host filesystem honoring the platform lock and atomic-replace primitives.

## Representative fixture inventory

The fixture is not a campaign-wide population and contains no prediction or calculated result.

| Example | Evidence basis | Classification/readiness |
|---|---|---|
| Cadbury cost per confirmed gift claim | Brief success criteria and outcome report `outcome-report_130`. | Source-explicit; requires source linkage. Measurement definition, window and settlement are unresolved. |
| Case `case_380` approved-poster QR share | Exact request question span, request CSV fields and secondary report `secondary-report_2511`. | Source-explicit; requires source linkage. The report's seven-day field does not supply an anchor and its settlement is unknown. |
| Amazon first fulfilled grocery order cost | Amazon brief and outcome report `outcome-report_1318`. | Derived-under-contract candidate; formula provenance stays unresolved and contract approval is required. |
| Barnes & Noble retained playset-order net contribution | Campaign brief. | Unresolved and blocked; no signed value or adjustment formula is supplied. |
| Starbucks video segment CTA clicks | Segment report `video-segment_01`. | Diagnostic-only and blocked; it cannot establish a settled outcome. |
| Case `case_642` request budget | Structured `budget_usd` CSV field. | Request-scoped USD 140 financial parameter; not a metric result or historical delivery spend. |
| Cadbury A/B test `ab-test_41`, `arm_01` endpoint | Composite comparison/arm/delivery record and Cadbury brief. | Source-explicit endpoint definition; requires endpoint evidence linkage and settlement. The design record is not an outcome. |

References use original source identifiers. The example request constraint is attached to its metric specification for this fixture; a later request-parameter resolution layer still owns reusable request-specific resolution. No values from these source rows are calculated or emitted as recommendations.

## Deferred work and limitations

- No metric calculators, outcome aggregation, report selection/replacement, joins for scoring, request-language extraction, allocation, recommendations, predictions or scored output are included.
- The fixture does not populate all 30 campaigns or all 33 scored secondary names. That inventory remains in `metric_registry_population_plan.md`; full population is deferred to C-B.
- The source validator verifies resolvable citations and table schemas, but does not validate join semantics or campaign-level business meaning.
- Source-explicit formula text is evidence of a stated formula core, not automatic approval. The source-backed fixtures remain blocked where key evidence gates are unresolved.
- Registry data format migrations beyond schema `1.0.0`, external approval workflows and a production registry release process are not implemented.
- Identity format V1 intentionally remains available and retains its historical omissions. V2 resolves them without rewriting V1 IDs. See [phase2c_c_a2_identity_v2.md](phase2c_c_a2_identity_v2.md) for migration guidance and regression evidence.
- `DerivationRuleReference.approved` is a registry assertion backed by a generic contract-document citation, not a verifiable human approval attestation. There is no signer/authority or attestation schema.
- The family-level aggregation compatibility table rejects obvious mismatches but cannot prove that a particular aggregation is valid for a campaign's snapshot, population, deduplication and window semantics.
- CSV and SQLite validation proves structural/source-record resolution only. It does not establish business semantics, join correctness, report snapshot behavior or source authenticity.
- The symlink-escape regression test was skipped on the Windows audit runtime because creating symlinks required unavailable privileges; the implementation resolves and containment-checks the path, but this runtime could not exercise that branch end to end.
