# Phase 2C-C-A Completion Report

Status: C-A implementation complete; ready for review. Work stops here. C-B and all calculator/recommendation milestones remain deferred.

## Branch and baseline

- Branch: `feat/phase-2c-c-metric-registry`
- Base commit: `726a08bfc381f643d810e06cea36bfd52aa45aa1` (`phase2c-b-contract-v1.0.0`)
- Annotated release tag: `phase2c-c-a-metric-registry-v1.0.0`

## Changes

Created the typed, immutable Pydantic model package, structured SHA-256 identity generation, source-reference validation, deterministic registry JSON loading/serialization, released-version protection, a seven-spec fixture, a 22-test registry suite, and the implementation design document.

The fixture examples cover:

1. Source-explicit primary outcome, blocked on linkage and temporal evidence.
2. Source-explicit request-level secondary constraint, blocked on source/window/settlement linkage.
3. Derived-under-contract candidate, with unresolved formula provenance and no auto-promotion.
4. Unresolved net-contribution metric, blocked.
5. Diagnostic-only video segment measure, blocked and caveated.
6. Request-scoped financial budget, represented as a parameter rather than a metric result.
7. A/B experiment endpoint referencing a primary metric definition and original comparison/arm/delivery identifiers.

All seven fixture specifications are non-approved. Fixture citations were checked against brief sections, exact request spans, CSV fields, SQLite rows and declared table schemas. The two temporal examples retain missing or unknown settlement and unresolved measurement windows.

## Validation rules

- Strict frozen models reject unknown fields; registry JSON uses a discriminated union of five role-specific variants.
- Metric identity uses canonical structured fields and SHA-256, including role, metric type, role-specific identity and specification version. It avoids lossy concatenation and distinguishes request-scoped from campaign-scoped financial terms.
- Formula provenance, population classification and execution readiness are independent. Unresolved formulas cannot carry a formula expression/reference; derivation candidates cannot be promoted without a versioned approved rule; source-explicit formulas remain blocked until their other gates pass.
- Approved metric results need formula/approval references, complete family fields, eligible table/field selectors and resolved windows. Approved primary outcomes additionally require measurement-definition, attribution and settlement requirements; approved secondary constraints require settlement requirements.
- Registry validation checks unique IDs, matching registry versions, role-specific fields and experiment endpoint references. Serialization is stable across specification and reference ordering. Released registry versions cannot be replaced with different content.
- Source checks validate path containment, exact brief sections/quotes, request text spans, unique CSV rows/values, unique SQLite keys, and read-only table/field selectors.

## Test results

Command: `python -m pytest -q code/tests`

- Exit code: `0`
- Passed: `35`
- Failed: `0`
- Skipped: `0`
- The 35 tests comprise 22 new metric-registry tests and 13 existing Phase 2B tests.
- The registry tests include read-only database hash checks and verify that loader use does not create a root `output.csv`.
- No type checker or linter is configured in the repository, so neither was run.

## Boundaries and remaining limits

- No metric calculator, outcome aggregation/report selection, natural-language extraction, budget allocation, recommendation, prediction, or scored output was implemented.
- The full 30-campaign/33-scored-secondary inventory was not converted into registry records; that work belongs to C-B.
- No Phase 2B implementation source, challenge data, or SQLite database was changed. Database hashes were unchanged across source-validation tests. The root `output.csv` was not created; the existing dataset input `dataset/output.csv` remains untouched.
- The source validator confirms citations and schema fields exist, but it does not approve join semantics, campaign eligibility, formula meaning or evidence sufficiency. Those remain review/contract decisions.
- Only registry schema `1.0.0` is supported. A released semantic change requires a new registry version; a spec semantic change must also bump its specification version.

## Review and publication

The implementation is published on branch `feat/phase-2c-c-metric-registry` with annotated tag `phase2c-c-a-metric-registry-v1.0.0`. No pull request was requested for this milestone. Work stops after C-A pending review; C-B has not started.

## Independent implementation audit

The post-release adversarial review is recorded in [phase2c_c_a_implementation_audit.md](phase2c_c_a_implementation_audit.md). It is based on the published commit above and is developed on `audit/phase2c-c-a-implementation`; the original release commit and tag remain unchanged. The audit tightened role/readiness validation, source parsing, experiment source linkage and released-version writer serialization. It also records versioned identity omissions and the lack of verifiable approval attestations as limitations. The audit report contains the exact regression-test results and final verdict.

The three V1 identity omissions were addressed as a separate compatibility change on `feat/phase2c-c-a2-identity-v2`. See [phase2c_c_a2_identity_v2.md](phase2c_c_a2_identity_v2.md) for the V1/V2 identity and migration policy. V1 IDs remain interpretable; the approval-attestation limitation remains open.
