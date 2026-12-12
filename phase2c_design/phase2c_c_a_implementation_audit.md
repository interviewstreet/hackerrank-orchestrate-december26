# Phase 2C-C-A Independent Implementation Audit

**Verdict: PASS WITH LIMITATIONS**

The audit found and fixed model-validation, experiment-linkage, CSV parsing and concurrent-release defects without changing the registry schema or identity format. At that audit point, versioned identity omissions and the lack of verifiable approval attestations remained limitations. The implementation remains infrastructure only: it does not calculate metrics or produce evidence results.

## Baseline and scope

- Published baseline commit: `8069205f298455d872f3649e61b9d260bd131406`
- Existing annotated tag: `phase2c-c-a-metric-registry-v1.0.0` (left unchanged)
- Audit branch: `audit/phase2c-c-a-implementation`, created at that exact baseline
- Audit base: C-A commit above; audit changes are confined to this branch

Inspected the five model variants and common validators in `models.py`; identity fields and hashing in `identifiers.py`; path, CSV, citation, SQLite and selector validation in `source_validation.py`; serialization, storage and release protection in `registry.py`; the seven-spec fixture; both registry test modules; and the C-A implementation/completion notes. Contract review included the Phase 2C-B evidence eligibility, status propagation and legacy evidence policy documents, plus the registry population plan. Existing Phase 2B source was not edited.

The review used adversarial model payloads and source files, baseline reproductions for accepted invalid combinations, regression tests, read-only database hash comparisons, and concurrent thread/process writers. It checked whether references resolve, not whether business joins or formula semantics are true. No CI run was available or claimed.

## Findings and corrections

### High — calculation-ready specifications could retain unresolved population classification — fixed

At baseline, an otherwise complete `OutcomeMetricSpec` passed validation with `execution_readiness=approved_for_calculation` and `population_classification=unresolved` or `diagnostic_only`. This could label a metric calculation-ready without an established eligible population. The same gap existed for secondary and experiment-endpoint variants; a promoted diagnostic could also remain population-unresolved while approved.

**Reproduction:** start with a valid approved fixture, change only `population_classification` to `unresolved` or `diagnostic_only`, regenerate its stable ID and call the role model's `model_validate`. The baseline accepted outcome cases. The new common and promotion gates reject them. Regression coverage: `test_approved_outcome_endpoints_reject_unresolved_or_diagnostic_populations` and `test_approved_promoted_diagnostic_requires_resolved_population`.

### High — experiment specifications were not bound to their cited arm/delivery row or endpoint readiness — fixed

An experiment spec could name arm/delivery values that disagreed with its cited `ab_tests` record, reference a diagnostic as its endpoint, and be approved while the endpoint metric was blocked. Validation now requires a matching cited `ab_tests` composite key, restricts endpoint roles to primary or secondary metric specs, and prevents an approved experiment spec from outpacing a blocked endpoint.

**Reproduction:** alter `arm_id` or `delivery_id` without changing the cited row; or validate a calculation-ready experiment against a blocked endpoint. The baseline accepted these inconsistencies; the audit tests now require rejection. An experiment design record still represents design metadata, not a confirmed or settled endpoint result.

### High — approved formula and constraint gates accepted incomplete or contradictory specifications — fixed

Baseline probes accepted an approved net-contribution metric with no component definition, an approved net-fulfilled-units metric with no qualifying-unit numerator, and an approved `custom_unresolved` metric. A custom aggregation could omit its normative formula reference; incompatible aggregation/type pairs passed. An approved secondary constraint could omit an attribution decision and cohort filters, and its operator/limit could disagree with the referenced request fields. A diagnostic could be promoted without a concrete objective. Campaign-scoped financial parameters could retain request case IDs. Unresolved formulas could claim they needed only source linkage.

Validation now requires those family-specific components, rejects unresolved custom metrics and incompatible aggregation combinations, requires a formula reference for custom aggregation, ties approved secondary operators/limits to fields from the same request row, requires explicit attribution and cohort/evidence filtering decisions, validates diagnostic promotion identity, rejects request IDs on campaign-scoped parameters, and rejects `unresolved` formula provenance paired only with `requires_source_linkage`.

### Medium — temporal and measurement requirements allowed contradictory states — fixed

`not_applicable` measurement windows could carry a completion rule; settlement could be required while NULL behavior was `not_applicable`; and approved primary/secondary/experiment metrics could use a non-applicable window. These combinations are now rejected. A duration window may retain an additional end anchor; the audit deliberately does not forbid that potentially meaningful combination.

### Medium — CSV and path validation had ambiguity/error-handling gaps — fixed

CSV citation checks used permissive `DictReader` behavior and did not reject duplicate/empty headers or ragged records. Windows drive paths using forward slashes were not uniformly rejected, and path resolution errors could escape without the source-validation error type. The validator now strictly parses UTF-8 CSV, rejects malformed structure and ambiguous headers, rejects Windows absolute/drive paths, and wraps path-resolution failures. It still resolves only repository-contained existing files.

SQLite key values remain parameterized; identifiers are restricted to safe names. Evidence selector filter strings are metadata and are never interpolated into SQL. Database connections use read-only URIs.

### Medium — two released writers could race on first publication — fixed

Two concurrent first-time writers with different content for the same released version could both pass the existence check before atomic replacement. Storage now serializes writers with a per-target thread lock and OS file lock, retaining temporary-file cleanup and atomic replacement. Separate-process and thread race tests verify one writer succeeds and the conflicting release is refused on this runtime.

### Medium — identity format omits three identity-relevant fields — unresolved, intentionally not changed

Identity format version 1 produces the same ID when only these fields change:

- secondary metric `unit`;
- financial parameter `currency`;
- experiment endpoint `delivery_id`.

Strict expected-failure tests reproduce all three collisions. Correcting them changes the identity contract and existing IDs, so this audit does not make that versioned change. Decide whether to introduce identity format version 2 and migrate/release registry IDs before relying on these identities as complete semantic keys.

### Medium — approval references are assertions, not verifiable attestations — unresolved

The schema can require a contract citation or a derivation rule with `approved=true`, but it cannot verify who approved it, that the cited section authorizes the formula, or that the approval is current. A generic contract reference can satisfy the source-explicit gate. The regression is a strict expected failure because implementing attestations requires a separately reviewed schema and authority contract.

### Informational — source validation does not prove joins or business meaning

Source validation confirms that cited rows and selected table fields exist. It does not prove delivery-to-scope/ad joins, report attribution, population eligibility, snapshot/additivity semantics, or that a citation supports a formula. Formula strings remain inert serialized data. These are documented limits, not claims this infrastructure can establish.

## Other adversarial checks

- Verified duplicate SQLite keys are rejected, unsafe identifiers fail validation, missing/ambiguous CSV rows and off-by-one request spans fail, and required-filter text cannot execute SQL.
- Verified reference ordering canonicalizes, Unicode survives serialization, meaningful `changed_elements` order is preserved, and serialization does not mutate the registry model.
- Verified released-version idempotence, changed-content refusal, downgrade refusal, separate-version paths, invalid-existing-file refusal and temporary-file cleanup after replacement failure.
- Verified source/database file hashes are unchanged by validation tests. The loader test confirms formula text remains inert and root `output.csv` is not created.
- A/B and video `confirmed` values remain availability labels from Phase 2B; they do not prove settled primary outcomes. The downstream evidence eligibility contract remains normative. No Phase 2B implementation was changed.

## Tests and checks

| Command | Exit | Passed | Failed | Skipped | Xfailed |
|---|---:|---:|---:|---:|---:|
| `python -m pytest -q code/tests/test_metric_registry.py` | 0 | 22 | 0 | 0 | 0 |
| `python -m pytest -q code/tests/test_metric_registry_audit.py -rs` | 0 | 29 | 0 | 1 | 4 |
| `python -m pytest -q code/tests` | 0 | 64 | 0 | 1 | 4 |

The four strict xfails are deliberate unresolved-limit reproductions: the three identity omissions above and the unattested approval model. The one skipped test is symlink escape validation; Windows returned `WinError 1314` because this runtime lacks permission to create symlinks. Path resolution still performs containment checks, but that branch was not exercised end to end here.

No configured type checker or linter was found in the repository; none was run. No CI run was performed.

## Safety boundaries and remaining decisions

- No calculator, recommendation logic, registry campaign inventory, predictions or scored `output.csv` was created.
- No file under `dataset/` or Phase 2B source file was changed. SQLite files were checked by SHA-256 before/after read-only validation tests. The existing dataset input `dataset/output.csv` was left untouched; root `output.csv` is absent.
- The original C-A baseline commit and annotated tag were not changed.
- Decide whether to version identity format 2 for the three omitted fields and whether to add a human-verifiable approval-attestation contract before treating registry readiness as an authorization boundary.
- OS locking depends on filesystem support for the platform lock and atomic replacement. Validation was exercised with concurrent processes on this Windows runtime, not across network filesystems or hosts.

The audit therefore passes the tested infrastructure checks with the listed identity, approval and environment limitations. C-B and all calculator work remain out of scope.

## Follow-up: identity format V2

The three identity omissions above were resolved in the separate Phase 2C-C-A2 implementation on branch `feat/phase2c-c-a2-identity-v2`. V2 adds the missing secondary unit, financial currency and experiment delivery fields while retaining V1 IDs and verification behavior. The historical audit finding describes the C-A audit state; migration and compatibility details are in [phase2c_c_a2_identity_v2.md](phase2c_c_a2_identity_v2.md). Approval attestations remain outside that change.
