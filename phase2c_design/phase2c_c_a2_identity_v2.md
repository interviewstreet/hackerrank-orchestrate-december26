# Phase 2C-C-A2 — Metric Registry Identity Format V2

## Problem and audit findings

The Phase 2C-C-A independent audit found that identity format V1 omitted three fields that distinguish metric specifications:

- secondary metric `unit`;
- financial parameter `currency`;
- experiment endpoint `delivery_id`.

The audit reproduced same-ID collisions when only one of those fields changed. The original findings and their historical severity are in [phase2c_c_a_implementation_audit.md](phase2c_c_a_implementation_audit.md). This change resolves those three collisions while preserving the original V1 identity rules.

## Identity format definitions

Both formats hash canonical UTF-8 JSON containing `identity_format_version`, a role-specific identity document, `metric_role`, and `specification_version`. JSON keys are sorted before hashing. Registry version, formula text, source references, aggregation choices and other nonidentity fields remain outside the identity document.

| Role | V1 role fields | V2 additions |
|---|---|---|
| Primary | `metric_type`, `campaign_id`, `objective`, `success_event`, `metric_definition_key` | None |
| Secondary constraint | `metric_type`, `campaign_id`, `secondary_metric`, `metric_definition_key` | `unit` |
| Diagnostic | `metric_type`, `campaign_id`, `diagnostic_source`, `metric_definition_key` | None |
| Financial parameter | `metric_type`, `campaign_id`, `parameter_scope`, `case_id`, `parameter_id`, `parameter_kind`, `target`, `unit_basis`, `effective_from`, `effective_to` | `currency` |
| Experiment endpoint | `metric_type`, `campaign_id`, `endpoint_metric_spec_id`, `comparison_id`, `arm_id`, `metric_definition_key` | `delivery_id` |

The identity format is visible in each ID namespace:

- V1: `ms-{metric_role}-{sha256}`
- V2: `ms-v2-{metric_role}-{sha256}`

New calls to `generate_metric_spec_id(payload)` use V2. Callers can reproduce V1 with `generate_metric_spec_id(payload, identity_format_version=1)`. The model validator reads the namespace and validates with that format's role field map. V2 changes the namespace and hash version for every role, including roles whose field list did not change. Unicode is retained during UTF-8 canonicalization, and equivalent mappings produce the same ID regardless of input dictionary order.

The registry JSON schema remains `1.0.0`; no metric fields or output schema were added. The ID namespace makes identity format explicit without changing the registry document shape.

## Compatibility and migration

The existing `code/metric_registry/fixtures/registry-v1.0.0.json` contains V1 IDs and has `released: false`. It was left unchanged. The published C-A code tag and the audit commit remain untouched. This repository contains no separate released V1 registry JSON artifact; the existing fixture and its source control history are the legacy V1 examples.

V1 and V2 identities coexist in schema `1.0.0`. Loading and serializing a V1 registry preserves its IDs; it does not regenerate IDs using the current default. V1 behavior remains callable explicitly. A consumer does not need to migrate a V1 registry just to read or retain it.

When a consumer chooses to migrate a registry, perform it as a new immutable registry release. The implementation does not automatically migrate records. A full migration should:

1. Load and retain the original V1 release unchanged.
2. Choose a new `registry_version` and save to its separate versioned path, for example `registry-v2.0.0.json` for a full V2 identity release. The registry version is independent of the identity namespace; the example is a migration convention, not an enforced rule.
3. Generate V2 IDs for non-experiment specs, build an old-ID to new-ID map, update `endpoint_metric_spec_id` references, then regenerate experiment endpoint IDs using the updated endpoint IDs.
4. Validate the migrated registry and save it under the new registry version. Keep `specification_version` unchanged if metric meaning is unchanged; bump it when the metric definition itself changes.

`save_registry` refuses different content at an existing released version. Regression tests demonstrate that a V1 release remains intact while a separate V2 release is stored. No released fixture or tag was rewritten in this task.

## Tests and results

The tests cover all three corrected identity distinctions, repeatable V2 generation, Unicode and input-key order, nonidentity-field stability, exact reproduction of existing V1 fixture IDs, V1 omission behavior, fixture loading, deterministic serialization, separate V1/V2 release paths and refusal to overwrite changed V1 release content.

Full project command: `python -m pytest -q code/tests`

- Exit code: `0`
- Passed: `72`
- Failed: `0`
- Skipped: `1` (symlink-escape test could not create a link on this Windows runtime: `WinError 1314`)
- Xfailed: `1` (approval attestation is a separate governance limitation)

Focused identity/audit command: `python -m pytest -q code/tests/test_metric_registry_identity_v2.py code/tests/test_metric_registry_audit.py -rsx`

- Exit code: `0`
- Passed: `37`
- Failed: `0`
- Skipped: `1` (same Windows symlink permission limitation)
- Xfailed: `1` (`test_source_explicit_approval_requires_an_attestation_not_any_contract_citation`)

## Remaining limitations and boundaries

The registry's approval references are assertions; they do not provide a verifiable signer, approval authority or digital attestation. This task preserves that model and does not promote any specification to `approved_for_calculation`.

V1 intentionally retains its historical field omissions for reproducibility. New IDs default to V2, but migration is an explicit registry-release operation. The V2 identity namespace does not prove metric semantics, source joins or business validity.

No calculator, campaign metric inventory, metric result, prediction, recommendation, budget allocation, or root `output.csv` was created. No Phase 2B code, challenge dataset, source CSV, SQLite database, or published output schema was modified.
