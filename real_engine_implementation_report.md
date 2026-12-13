# Real Marketing Decision Engine

## Implemented functionality

The production `RecommendationEngine` now has a real default executable-candidate builder. It consumes screened `Candidate` records, approved/calculable metric results, secondary results, source evidence references, scope caps, ad caps, and explicitly documented USD capacity before handing candidates to the existing deterministic allocator. Candidate `primary_settled` state is propagated from the metric executor's verified settlement gate; the builder never infers settlement from reported rows. Secondary calculators must return a source-backed `SecondaryCalculation` with explicit settlement, definition, reporting, and attribution completion gates. Blocked metrics continue to fail closed.

The SQLite integration test now uses the normal engine defaults. Its isolated fixture derives delivery spend, unique-person primary cost, secondary rate, scope cap, ad cap, and remaining USD capacity from SQLite records. It does not inject a precomputed candidate or prepared secondary result.

## Real-data result

The registry contains 30 primary specifications: 25 require contract approval, 3 require source linkage, and 2 are blocked. No primary calculator is approved for production execution. The real source data also has no authoritative Postman identity/event path and no documented real `remaining_capacity` unit. Therefore no real campaign can pass the metric, evidence, secondary, and capacity gates without inventing approval or source semantics.

The production path still runs for every request and returns explicit blocked reasons. No real allocation was created.

## Validation

- Full suite: **159 passed, 1 skipped, 1 xfailed**.
- Sample run: **37/37 successful**, 0 failures.
- Scored run: **500/500 successful**, 0 failures.
- Real allocations: **0**.
- Metrics calculated on real data: **0**.
- Future evidence used: **false**.
- Budget overspend and negative allocation checks remain enforced by the existing output validator and allocator.

Generated real-engine outputs are under `outputs/real_engine/`:

- `sample_output.csv`
- `output.csv`

## Remaining blockers

The missing work is source/approval work, not an allocator bypass: approved metric contracts and calculators, authoritative person/event-level attribution where required, finalized measurement definitions, resolved snapshot policies, executable secondary contracts, and documented USD capacity units. No unsupported metric was marked confirmed and no synthetic result was mixed into real outputs.
