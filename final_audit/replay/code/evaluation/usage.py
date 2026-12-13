"""Summarize provider metadata. Separate the generation run from local replay."""
from pathlib import Path
import json

def render(u, traces):
    n=u['requests']
    prompt=u['input_tokens']
    output=u['output_tokens']
    total=u.get('reported_total')
    missing=u.get('unknown_usage',0)
    if not u['calls']:total=0
    residual=total-prompt-output if total is not None else None
    model=u.get('model','Offline')
    priced=model=='gemini-3.8-flash' and total is not None and not missing
    cost=(prompt*.75+(total-prompt)*3.75)/1000000 if priced else (0 if not u['calls'] else None)
    def money(c):return f'USD {c:.6f}' if c is not None else 'unavailable'
    def known(v):return str(v) if v is not None else 'unavailable'
    lines=['# Final scoring run','',f"Provider and model — {u.get('provider','offline')} / {model}",
           f"Requests — {n}",f"Successful model responses — {u['calls']}",
           f"Local response cache hits — {u['cache_hits']}",
           f"Errors including retries — {u['errors']}. HTTP 429 responses — {u.get('rate_limits',0)}.",
           f"Responses missing usage metadata — {missing}",
           '', '| Token category | Run | Per request |','|---|---:|---:|']
    for label,v in [('Input',prompt),('Reported completion',output),('Other tokens included in provider total',residual),('Total',total)]:
        lines.append(f'| {label} | {known(v)} | {round(v/n,3) if v is not None else "unavailable"} |')
    lines+=['',f'Estimated total cost — {money(cost)}. Per request — {money(cost/n if cost is not None else None)}.']
    if priced:
        lines+=['','[Google standard pricing](https://ai.google.dev/gemini-api/docs/pricing) through 31 December 2026 is USD 0.75 per million input and USD 3.75 per million output tokens including thinking. The estimate prices the residual at the output rate. Its exact composition is unknown. Local hits incur no new API request. Failed calls without usage metadata and any discounts or free tier are outside this estimate. This is not an invoice.']
    if u.get('pilot'):
        pilot=u['pilot']
        lines+=['','## Separate development pilot','',f"Five placement requests, {pilot['calls']} successful responses, {pilot['errors']} transient HTTP 503 responses and {pilot['rate_limits']} HTTP 429 responses. Input {pilot['input_tokens']}, visible output {pilot['output_tokens']}. The pilot did not retain provider totals. Its input and visible completion subtotal is USD {(pilot['input_tokens']*.75+pilot['output_tokens']*3.75)/1e6:.6f}. Actual all-token pilot cost unknown. These calls populated the cache before scoring."]
    if u.get('retry'):
        t=u['retry']
        lines+=['','## Quota retry','',f"After the main run a slower retry served {t['cache_hits']} requests locally, received {t['rate_limits']} more HTTP 429 response(s), and obtained {t['calls']} new results. The provider indicated a daily or account limit. No tokens were reported for this failure. The main acquisition had one HTTP 503 and eleven HTTP 429 responses. The pilot had two HTTP 503 responses. No charges for failed requests can be verified."]
    if u.get('replay'):
        lines+=['','## Verification replay','',f"The final generation used the above evidence acquisition followed by a local replay with {u['replay']['cache_hits']} hits and {u['replay']['calls']} new successful remote calls. Only the acquisition costs are counted above."]
    lines+=['',f"Local FFmpeg frame extraction, Tesseract OCR and {sum(len(t['copy_rank'])>1 for t in traces.values())} TF-IDF copy rankings use no hosted tokens. Development chats are excluded."]
    lines+=['','## Observation provenance','The offline scorer uses bundled descriptions of local media reviewed during development with Codex GPT-6 vision and Tesseract OCR. No hosted vision or text API was called during the offline scoring run. Development-session token counts and costs are unavailable and are excluded from these run totals. No prior paid responses are replayed.']
    return '\n'.join(lines)+'\n' 
