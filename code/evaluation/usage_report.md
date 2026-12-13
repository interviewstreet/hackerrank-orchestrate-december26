# Token usage and cost

Run `run-20261213-045419-172` produced the submitted `output.csv` with 500 requests.

- **Provider:** Anthropic (Claude API)
- **Models that answered:** `claude-opus-5-5`
- **Effort:** medium

## All model work behind the submitted plans

| Step | Calls | Input tokens | of which cached reads | Output tokens | Total tokens | Cost |
|---|---|---|---|---|---|---|
| Describe the creatives (once per file) | 71 | 458,563 | 158,690 | 95,021 | 553,584 | $3.13 |
| Read the request | 503 | 2,038,406 | 1,778,535 | 172,945 | 2,211,351 | $4.88 |
| Judge a finished test | 96 | 161,258 | 98,982 | 4,491 | 165,749 | $0.36 |
| Check a creative against placement rules | 233 | 927,671 | 406,524 | 99,535 | 1,027,206 | $4.17 |
| Write the plan text | 515 | 2,801,606 | 1,610,232 | 439,023 | 3,240,629 | $13.89 |
| **Total** | 1,418 | 6,387,504 | 4,052,963 | 811,015 | 7,198,519 | $26.44 |

| Average per request | |
|---|---|
| Model calls | 2.84 |
| Input tokens | 12,775 |
| Output tokens | 1,622 |
| Total tokens | 14,397 |
| Cost | $0.0529 |

## New and reused answers

The agent saves every answer. If the question is exactly the same, a later run reuses the saved answer. The final run followed corrections of the code, so it asked only the questions that had changed. The table above counts the original tokens and cost of every answer, new or reused.

| Calls of the agent in the final run | Calls | Input tokens | of which cached reads | Output tokens | Total tokens | Cost |
|---|---|---|---|---|---|---|
| New, paid in this run | 45 | 354,850 | 120,688 | 75,484 | 430,334 | $2.49 |
| Reused, paid in an earlier run | 1,302 | 5,574,091 | 3,773,585 | 640,510 | 6,214,601 | $20.81 |

## Per model

| Model (plans) | Calls | Input tokens | of which cached reads | Output tokens | Total tokens | Cost |
|---|---|---|---|---|---|---|
| `claude-opus-5-5` | 1,418 | 6,387,504 | 4,052,963 | 811,015 | 7,198,519 | $26.44 |

## Evaluator

The evaluator is not part of producing `output.csv`, so it is listed separately.

| Step | Calls | Input tokens | of which cached reads | Output tokens | Total tokens | Cost |
|---|---|---|---|---|---|---|
| Evaluator: review a plan | 500 | 2,841,514 | 898,128 | 239,505 | 3,081,019 | $12.77 |
| Evaluator: second look at a problem | 15 | 94,990 | 0 | 7,053 | 102,043 | $0.52 |
| **Total** | 515 | 2,936,504 | 898,128 | 246,558 | 3,183,062 | $13.29 |

The evaluator cost $0.0266 per request.

## How the numbers are calculated

- Tokens come from the `usage` field of each API response. Input tokens include cached tokens. Output tokens include the model's thinking.
- Costs use Anthropic's published prices for `claude-opus-5-5` per million tokens: $4.00 input, $5.00 cache write, $0.20 cache read, $20.00 output. The invoice can differ slightly.
- A saved answer that two requests share is counted for each of them.
- Development trials and earlier versions of the plans are not included.
- Speech in videos was transcribed on the local computer with whisper.cpp, without API cost.
