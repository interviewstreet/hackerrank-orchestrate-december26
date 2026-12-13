# Campaign budget agent

## Reproduce and inspect

Use the original December starter repository at 44cc3a7d4938176de59dc28420d9ce95839f380a. Extract the contents of code.zip under code/ in the starter root. The supplied inputs stay under dataset/. The tested environment uses Python 3.12, FFmpeg and Tesseract with English OCR. Run commands from the starter root.

    python -m pip install -r code/requirements.txt
    python -B code/main.py --sample
    python -B code/evaluation/score.py
    python -B code/evaluation/test_safety.py
    python -B code/evaluation/probes.py

To audit the delivered predictions directly, place the accompanying output.csv in the root and run the following before overwriting traces.

    python -B code/evaluation/main.py

To regenerate the offline baseline, run the next commands in a separate extraction. They replace the scored traces, output.csv and run reports.

    python -B code/main.py
    python -B code/evaluation/main.py

## Optional live run

The submitted CSV used hosted model evidence where available. For fresh inference, supply a private .env in the starter root containing LLM_API_KEY, LLM_BASE_URL and LLM_MODEL, one assignment per line. Existing environment values take precedence. The endpoint used was https://generativelanguage.googleapis.com/v1beta/openai/ with gemini-3.8-flash. Never commit this file. Requests send the applicable copy, conditions, images, sampled frames or assignment excerpts to the configured service. The following commands can incur charges.

    python -B code/evaluation/probes.py --pilot
    python -B code/main.py --live
    python -B code/evaluation/main.py

The pilot selects the first five media-gated requests in input order. A separate --compare flag on probes.py compares live and offline allocations over the full set. The optional --env argument to main.py and CAMPAIGN_ENV for probes.py can point to a private settings file outside the checkout. Rate-limit feedback led to serial requests with a default minimum start interval of 15 seconds, adjustable through CAMPAIGN_INTERVAL. The initial acquisition used five workers. HTTP 429 and transient service failures trigger bounded retries and a circuit breaker. A detected account quota stops further calls. If a response is missing, malformed or fails validation, the agent withholds any approval dependent on that response.

The local .model-cache directory stores validated responses keyed by model, endpoint, schema, context and image hashes. Individual approved or rejected frame descriptions are indexed by the original asset SHA-256 and observation hash. code/.cache holds OCR. Neither private cache ships in the code archive. --replay on main.py uses only previously cached responses with matching settings. probes.py --check-replay verifies a cached run against its CSV and runs both mutation checks without new API calls. Fresh inference can differ, even at temperature zero. The scoring traces retain the actual observations for auditing. There is no manually authored media dictionary.

## How a decision is made

1. agent/data.py retrieves the brief, scopes and historical evidence. A request's as_of date limits delivery, publication, settlement and effective dates. Missing data stays unresolved. A published peer extract is context only.
2. agent/vision.py reads actual images and samples within the delivered playback ranges when available. Tesseract OCR is supporting evidence. The model compares the condition to the visible cue, body and CTA. Every accepted verdict needs a valid frame label or a text-only source. The model cannot return spending fields. A shared clearance applies to every relevant variant.
3. agent/planner.py calculates qualifying yields, combined rates, net contribution and whole-outcome projections. It applies operator direction, minimum counts, caps, current capacity, fixed alternatives and supported shared-budget language. For a signed fixed audit it can bound unresolved outcomes. A proposed trial is priced separately from rollout.
4. The comparison tool audits assignments and settlement. It separates incompatible batches, withholds causal claims and proposes a one-variable randomized follow-up. For ambiguous assignment records the optional model can return an exact source excerpt. Code rejects invented quotes. An interpretation never overrides the underlying limits or authorizes pooling.
5. agent/context.py ranks relevant copy using TF-IDF and calculates test feasibility. agent/explain.py uses computed facts and bounded evidence text to answer in fewer than 70 words. Source IDs stay in evidence fields. The program never reads worked answers during scored planning.

## Evaluation and limitations

The final model-assisted allocation differs from the saved offline baseline on 16 of 500 cases. The 16 changes release USD 2,258 of synthetic client budgets. Of 66 originally withheld visual decisions, 18 had at least one validated model verdict, including one partial review. Two stayed withheld after review and 48 lacked live evidence. Two further requests held all spending for nonvisual reasons. The service reached quota. The model added two verified assignment excerpts. This measures evidence coverage, not hidden accuracy.

The evaluator returned 372 PASS, 128 NEEDS_REVIEW and zero FAIL. Each case has a reconstructed required reference count, trace checks and spend checks. The uncertainty queue retains model judgments and A/B interpretation for scrutiny. Automated checks share some retrieval code with the agent. They cannot certify global optimality, every natural-language condition or all visual claims. Sampled video can miss short events. Audio is not transcribed. The greedy allocation is not a general mixed-integer solver.

The 37 worked plans guided development. Exact allocations matched 37/37, comparison identifier precision and recall were 9/9, strict creative matches were 6/7 and evidence ID recall was 741/752. These are development indicators. See evaluation/regression.md, evaluation/evaluation.md, evaluation/usage_report.md and interview.md.

To regenerate the two comparison tables, pass a directory holding the prior code.zip and output.csv to python -B code/evaluation/compare.py. The tool uses only the earlier evaluation verdicts and the two outputs after generation. The previous predictions are not bundled or used as model input. The usage summary separates uncached scored calls, pilot use and retry/replay activity. A new invocation writes its own counters.
