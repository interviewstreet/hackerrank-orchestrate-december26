# Token and cost report

Provider: Google Gemini API. Costs are computed from the token counts each response reports, at the paid-tier list price read on 2026-12-12. They are list-price estimates, not a bill: calls made on the free tier are not charged.

## Final run (produced the submitted output.csv)

The model calls whose replies the submitted rows rest on, as recorded in the 500 case traces. The last rebuild replayed them from the local cache and made no new calls. Decision 1 and Deep Agents are off in the default path; Decision 1 calls in this run: 0.

- Cases: 500 (359 rest on at least one model call)
- Unique model calls: 394
- Input tokens: 785,491; output tokens (incl. thinking): 66,804; total: 852,295
- Estimated cost: $0.5590
- Per request: 1,705 tokens, $0.001118

| model | calls | input tokens | output tokens | list-price cost USD |
| --- | --- | --- | --- | --- |
| gemini-3.1-flash-lite | 1 | 306 | 158 | 0.0003 |
| gemini-3.5-flash-lite | 344 | 643,144 | 37,637 | 0.2870 |
| gemini-3.6-flash | 17 | 51,269 | 8,503 | 0.0703 |
| gemini-3.8-flash | 24 | 64,384 | 10,772 | 0.0887 |
| gemini-4-hydrogen | 8 | 26,388 | 9,734 | 0.1126 |
| **total** | 394 | 785,491 | 66,804 | 0.5590 |

## Repeat executions of final-run requests (not counted in the final run)

Ledger entries for a request the final run also uses, executed more than once during development. The final run counts each such request once; the other executions are listed here so their spend is not lost.

| model | calls | input tokens | output tokens | list-price cost USD |
| --- | --- | --- | --- | --- |
| gemini-3.5-flash-lite | 12 | 25,796 | 2,165 | 0.0132 |
| **total** | 12 | 25,796 | 2,165 | 0.0132 |

## Development and experiments (other requests, not part of the final run)

Superseded runs, evaluator model reviews and the Decision 1 and Deep Agents experiments.

| model | calls | input tokens | output tokens | list-price cost USD |
| --- | --- | --- | --- | --- |
| gemini-3.1-flash-lite | 327 | 1,101,575 | 41,659 | 0.3379 |
| gemini-3.5-flash-lite | 993 | 1,352,146 | 101,649 | 0.6598 |
| gemini-3.6-flash | 29 | 57,380 | 17,805 | 0.1098 |
| gemini-3.8-flash | 18 | 46,859 | 9,397 | 0.0704 |
| gemini-4-hydrogen | 36 | 84,336 | 54,123 | 0.5324 |
| gemini-decision-1 | 512 | 384,775 | 0 | 0.0385 |
| **total** | 1,915 | 3,027,071 | 224,633 | 1.7487 |

## Cumulative: every recorded call

Final run + repeat executions + development and experiments. Costs are rounded separately, so the rounded parts can differ from the rounded total by $0.0001.

| model | calls | input tokens | output tokens | list-price cost USD |
| --- | --- | --- | --- | --- |
| gemini-3.1-flash-lite | 328 | 1,101,881 | 41,817 | 0.3382 |
| gemini-3.5-flash-lite | 1,349 | 2,021,086 | 141,451 | 0.9600 |
| gemini-3.6-flash | 46 | 108,649 | 26,308 | 0.1801 |
| gemini-3.8-flash | 42 | 111,243 | 20,169 | 0.1591 |
| gemini-4-hydrogen | 44 | 110,724 | 63,857 | 0.6450 |
| gemini-decision-1 | 512 | 384,775 | 0 | 0.0385 |
| **total** | 2,321 | 3,838,358 | 293,602 | 2.3208 |
