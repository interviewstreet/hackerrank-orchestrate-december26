# Phase 3D — First Executable Campaign

## Decision

No real campaign can be allocated safely from the supplied records. The investigation priority for the next human review is **Postman (`campaign_05`)**. This is a review priority based on source-contract specificity, not a claim about campaign performance. Its source brief gives a cost per unique confirmed download, requires spend and downloads from the same cohort, and defines a click-to-intended-guide condition within 48 hours with one count per person. The source-to-report identity and unique-person evidence needed to execute that definition are absent.

The Phase 3D output explicitly records no real allocation. It does not promote a registry metric or use a synthetic result as real campaign evidence.

## Method

The audit reads the scored and sample requests, campaign catalog, metric registry and all eight SQLite databases in read-only mode. For each request it applies that request's `as_of`, then follows eligible scope → historical delivery → campaign-owned ad → exact requested event. It records report availability, settlement, measurement definitions, repeated delivery/event groups, secondary reports, experiment rows and applicable ad-limit rows. Rows published after `as_of` remain visible in the selected lineage audit with `available_by_as_of=false`; they do not contribute to readiness counts.

`investigation_rank` orders the three source-explicit review candidates first, then the remaining campaigns by stable identifier. It is not a ranking of outcomes or expected performance. The strongest complete pathway is absent, so the selected campaign is a human-review starting point only.

## Findings

- All **30 campaigns** were included in `campaign_readiness_matrix.csv`.
- **0** have a complete approved metric contract and registered calculator; **0** pass every metric, evidence, secondary, comparability and capacity gate.
- Settlement is now reported in two separate states. A report is **settled by cutoff** only when its non-NULL authoritative `settles_on` is on or before that request's `as_of`. **Usable settled outcome evidence** additionally requires a non-NULL outcome, an accepted finalized measurement definition, valid source linkage, reporting and attribution/window completion, and no unresolved snapshot replacement/additivity ambiguity. A NULL count is never treated as zero, and a definition saying qualification review is still open is never finalized.
- Across all 30 campaigns there are **30 settled report rows**, spanning **30 campaigns**, but **0 usable settled outcome rows** across **0 campaigns**. Postman has **47** exact-event linked reports available by cutoff, **1** settled by cutoff, **0 usable settled outcomes**, **5** distinct report measurement definitions and **6** repeated delivery/event groups. Settlement publication alone does not establish its 48-hour attribution window or unique-person population.
- Postman's requested secondary reports include **41** rows available by cutoff; **0** are settled by cutoff. A non-null numerator and denominator appears on 39 rows, which does not establish denominator completeness, deduplication, or the request-defined population.
- The relevant capacity audit contains **792** ad-limit rows. Source schema has no `remaining_capacity_unit`; it reports 774 NULL capacities, 17 zeros and one positive value of 12. The positive value cannot be treated as USD. No campaign has verifiable remaining USD capacity.
- Ad/test records provide some multi-arm comparison rows, but outcome comparability across the metric population, cohorts, event definitions and settlement cutoffs remains unapproved.
- Future evidence used: **false**. Real allocation count: **0**.

## Remaining source and approval requirements

For Postman, a reviewer needs to approve a source-to-report mapping and accepted event definition; provide a unique-person key or authoritative unique-download count; establish reporting cohort bounds and evidence that each 48-hour window completed; define how repeated snapshots replace or add; settle eligible reports by each request's `as_of`; resolve required secondary constraints; and document `remaining_capacity` in USD with its effective-date and supersession rule. No approval reference or source field was invented to close these gaps.

## Implementation and verification

The production candidate screen now requires an explicit `remaining_capacity_unit=USD` before a positive value can become a candidate. The recommendation engine accepts optional metric registry, calculator and executable-candidate factory dependencies; the real production defaults remain the repository registry, no calculators and no factory. This permits an isolated fixture to run the ordinary parser, SQLite repository, evidence engine, metric gate, candidate screen, allocator and output writer without making fixture approval available to real data.

The synthetic test builds its own temporary request and SQLite records, calculates cost per outcome from fixture spend and outcome rows, allocates within scope/ad/request caps, and validates the emitted challenge CSV schema. Its test-only approval is not loaded from the real registry.

Validation run:

```text
python -m pytest -p no:cacheprovider -q code/tests
156 passed, 1 skipped, 1 xfailed
```

The machine-readable outputs are under `outputs/phase3d/`. Source data and Phase 2B/2C contracts were not changed; Phase 3C outputs were left intact.
