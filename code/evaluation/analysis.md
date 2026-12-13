# Decision analysis

500 cases; per-case certificates are in `certificates.jsonl`.
Re-solved allocations that differ from the output: 0 []

## Sensitivity

| budget | cases funding the same placements |
| --- | --- |
| 0.75x | 479 of 500 |
| 0.9x | 484 of 500 |
| 1.1x | 473 of 500 |
| 1.25x | 473 of 500 |

Funded placements: 579. A fall of at most 10% in the outcome count changes the choice for 9; no fall up to 90% changes it for 261.

## Uncertainty

95% intervals: Wilson for the secondary rate, Poisson (exact below 5 outcomes, Byar above) for cost per outcome. The data are observational, so the intervals cover sampling noise only, not differences between audiences or periods.

Funded placements with a secondary interval: 582. Straddling the limit: 357; wholly passing: 225.

## Claim provenance

Sentences in rationales, recommendations and findings, by whether their figures or record IDs resolve to records. This locates support; it does not prove the wording.

| kind | traced | partly | untraced | unattributed |
| --- | --- | --- | --- | --- |
| creative | 696 | 2 | 4 | 0 |
| factual | 190 | 0 | 0 | 521 |
| numerical | 869 | 94 | 20 | 0 |
| statistical | 390 | 96 | 0 | 116 |
