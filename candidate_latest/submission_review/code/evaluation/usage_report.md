# Final scoring run

Provider and model — Google / gemini-3.8-flash
Requests — 500
Successful model responses — 14
Local response cache hits — 6
Errors including retries — 12. HTTP 429 responses — 11.
Responses missing usage metadata — 0

| Token category | Run | Per request |
|---|---:|---:|
| Input | 82952 | 165.904 |
| Reported completion | 2342 | 4.684 |
| Other tokens included in provider total | 19210 | 38.42 |
| Total | 104504 | 209.008 |

Estimated total cost — USD 0.143034. Per request — USD 0.000286.

[Google standard pricing](https://ai.google.dev/gemini-api/docs/pricing) through 31 December 2026 is USD 0.75 per million input and USD 3.75 per million output tokens including thinking. The estimate prices the residual at the output rate. Its exact composition is unknown. Local hits incur no new API request. Failed calls without usage metadata and any discounts or free tier are outside this estimate. This is not an invoice.

## Separate development pilot

Five placement requests, 5 successful responses, 2 transient HTTP 503 responses and 0 HTTP 429 responses. Input 25352, visible output 978. The pilot did not retain provider totals. Its input and visible completion subtotal is USD 0.022682. Actual all-token pilot cost unknown. These calls populated the cache before scoring.

## Quota retry

After the main run a slower retry served 20 requests locally, received 1 more HTTP 429 response(s), and obtained 0 new results. The provider indicated a daily or account limit. No tokens were reported for this failure. The main acquisition had one HTTP 503 and eleven HTTP 429 responses. The pilot had two HTTP 503 responses. No charges for failed requests can be verified.

## Verification replay

The final generation used the above evidence acquisition followed by a local replay with 20 hits and 0 new successful remote calls. Only the acquisition costs are counted above.

Local FFmpeg frame extraction, Tesseract OCR and 88 TF-IDF copy rankings use no hosted tokens. Development chats are excluded.
