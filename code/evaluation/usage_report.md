# Token Usage and Cost Analysis

- **Requests in run**: 500
- **Traced cases loaded**: 500

| Provider | Model | Model Calls | Input Tokens | Output Tokens | Reasoning Tokens | Cache Read Tokens | Total Tokens | Avg Tokens / Request | Estimated Cost (USD) | Avg Cost / Request (USD) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| openai | gpt-6-astra | 72 | 1350628 | 21135 | 0 | 1089536 | 1371763 | 2743.53 | Not reported | Not reported |
| **Total** | **All Models** | **72** | **1350628** | **21135** | **0** | **1089536** | **1371763** | **2743.53** | **Not reported** | **Not reported** |

### Run Notes

- Cached response references: **569**. Token receipts from a cached inference are counted once per cache key; repeated references add no extra tokens.
- Calls with no cost receipt: **72**. The Codex CLI does not report per-call USD cost; no zero-cost claim is made.
- Provider free-usage-limit rejections: **0** media calls. The provider returned no token or cost receipt for these attempts; they are excluded from token totals.
- Ads without a local media path: **18**.
