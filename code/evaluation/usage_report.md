# Token usage and cost

This covers the full run that produced the submitted `output.csv` (SHA-256 `e4972ff469f9c9fcc89e2e39587239b8a7c169eb57524a7ca26cc447663e9132`) and the model judge that graded it.

## By model

| Provider and model | Calls | Input tokens | Output tokens | Thinking tokens | Cost at list price |
| --- | --- | --- | --- | --- | --- |
| Google gemini-3-flash-preview | 11 | 26,409 | 844 | 0 | $0.0157 |
| Google gemini-3.1-flash-lite | 238 | 1,278,159 | 102,519 | 184,041 | $0.7494 |
| Google gemini-3.5-flash-lite | 253 | 883,528 | 186,542 | 31,781 | $0.8109 |
| Google gemini-3.6-flash | 7 | 18,138 | 2,496 | 237 | $0.0239 |
| Google gemini-3.8-flash | 11 | 75,272 | 7,193 | 0 | $0.0834 |
| **Total** | 520 | 2,281,506 | 299,594 | 216,059 | $1.6833 |

## By stage

| Stage | Calls | Input tokens | Output tokens | Thinking tokens | Cost at list price |
| --- | --- | --- | --- | --- | --- |
| Interpret the request | 87 | 276,068 | 78,844 | 21,357 | $0.2746 |
| View the creative | 153 | 303,899 | 19,373 | 7,585 | $0.1441 |
| Write the creative ideas | 129 | 428,010 | 43,082 | 41,385 | $0.2990 |
| Second opinion on the plan | 50 | 250,379 | 101,268 | 9,893 | $0.3530 |
| Choose explanation sentences | 26 | 174,980 | 15,915 | 0 | $0.1351 |
| Grade the explanations (evaluator) | 75 | 848,170 | 41,112 | 135,839 | $0.4775 |

## Totals

| | Agent | Agent and judge |
| --- | --- | --- |
| Requests | 500 | 500 |
| Model calls | 445 | 520 |
| Total tokens | 1,772,038 | 2,797,159 |
| Average tokens per request | 3,544 | 5,594 |
| Estimated total cost | $1.2058 | $1.6833 |
| Estimated cost per request | $0.002412 | $0.003367 |

Local data lookups: 6,596 (13.2 per request).

The run used Google's free tier, which does not charge. The cost column shows what the same tokens would cost at the paid price on 2026-12-13, with thinking tokens charged as output.

Token counts are the ones the Gemini API returned, including second tries. Timed-out or refused requests return no count and are not included. `agent/library/model_calls.json` lists every call. A rerun reads the saved replies and makes no new calls, so this report keeps the counts from the run that created them.

## What kept tokens low

- Requests are grouped: 12 per call to interpret, 10 per call for a second opinion, 20 per call to choose sentences.
- A creative is viewed once per served clip, and the verdict is reused for every case with the same requirement.
- Metrics, caps and allocations are computed in code. The second opinion gets finished metrics, not raw records.

## Development use is separate

A coding agent, Claude Code with `claude-opus-5-5`, wrote the code and the creative facts in `agent/library/creative_facts.json`. Gemini was also called on the sample requests, in prompt trials and in the attack test. None of that is counted above. The calls that were logged are in `model_calls.json` under other run names.
