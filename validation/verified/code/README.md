# Campaign allocation agent

Use the December starter repository at 44cc3a7d4938176de59dc28420d9ce95839f380a. Extract code.zip under code/ alongside the original dataset/ directory. Use Python 3.12, FFmpeg with ffprobe and Tesseract with English data on PATH. In Windows environments without the Tesseract executable, install tesserocr 2.13.0 and Pillow 13.0.0 and set TESSDATA_PREFIX to the directory containing eng.traineddata. Run from the checkout root. Generated outputs replace previous run files, so use a clean extraction.

    python -m pip install -r code/requirements.txt
    python -B code/main.py

The second command reproduces output.csv, code/traces.jsonl and code/usage.json offline. Run these checks separately.

    python -B code/evaluation/main.py
    python -B code/main.py --sample
    python -B code/evaluation/score.py
    python -B code/evaluation/test_safety.py
    python -B code/evaluation/test_evidence.py

The evaluator rewrites the two evaluation reports. To check the archived predictions first, put the submitted output.csv in the starter root and run the evaluator before generating fresh predictions.

## Interpretation

agent.run.plan_case is the per-request API. Retrieval limits dated reports, effective ad limits and comparisons to as_of. Late settlement prevents funding unless a signed bounded cohort permits a worst-case check. The planner enumerates priority orders for small sets of divisible placements under nested budget caps, compares whole reservations, and separately enumerates signed packages. The priority search assumes linear returns and at most four eligible pairs in this release. It does not generalize to an arbitrary integer program. Rollout reserves exclude test costs.

The comparison audit uses individual delivery records and conservative compatibility checks. Unverified assignment and mixed or unsettled cohorts stay separate. Secondary Fisher calculations are conditional sensitivity checks for binary counts under independent sampling. Assignment-level denominators and cost variance are insufficient for primary significance testing. No statistical winner is selected. A separate proposal gives a decision rule. The review date in the question may follow the deadline for today's booking. The schedule reports both.

## Media and reproducibility

agent/observations.json contains development-time visual descriptions from Codex GPT-6 review of local images and FFmpeg frames. Keys are SHA-256 of original media bytes followed by the decimal millisecond offset or None for a still. They contain no case decisions. The scorer resolves the applicable playback window, computes OCR locally and joins descriptions to the actual assets. It compares them with the supplied caption, button and placement conditions. Sparse sampling can miss transitions, audio and small print. Unresolved approvals stay unfunded. The visual checks verify provenance and consistency and cannot certify the semantic accuracy of every annotation. FFmpeg, OCR and numerical library versions may affect local observations.

The submitted run uses no hosted inference. Optional --live uses LLM_BASE_URL, LLM_MODEL and LLM_API_KEY from private settings. It can transmit campaign materials and incur charges. Its output and usage differ from the submitted run. Live prompts and schemas are in agent/vision.py, context.py and llm.py. No credentials or private model response caches are included.

## Evaluation limits

evaluation/main.py, audit.py and verify.py compare the traces, CSV and dated evidence. They check citations, spend, metrics, arm membership, reported rates, creative provenance, selected claims and schedule arithmetic. Some retrieval and visual matching code is shared. A PASS is scoped to these checks. It cannot establish that a natural-language interpretation is correct or that the plan is objectively optimal. NEEDS_REVIEW preserves unresolved evidence and transfer concerns.

## December 13 validation

The frozen offline run produced 500 predictions, 465 local passes, 35 reviews and no local failures. Seven plans hold all spending. The sample was used during development. All 37 allocations matched, as did 9 of 9 comparison IDs and statuses and 7 of 7 creative variant and element pairs. Evidence ID precision was 741/949 and recall was 741/752. No measured objective improved over greedy across the 500 recorded searches. These checks do not estimate the hidden score.

The cached offline run took 66 seconds and evaluation took 15 seconds on the validation machine. A clean extraction with fresh OCR reproduced the CSV and both reports exactly. OCR text differed in 288 traces. Other trace fields matched. All 14 unit tests passed. False performance claims preserved 500 allocation arrays and future evidence preserved 500 plans.

The evaluator flagged all injected causal claims, zeroed budgets, missing citation sets, forged batch counts and incorrect batch denominators. It rejected all 65 swapped assets, false descriptions and invalid approval timestamps. Missing files raised exceptions in 61 of 65 mutations. Of 65 CTA substitutions containing adversarial text, 34 passed, 17 received review and 14 failed. Some placements do not constrain the CTA. No live prompt-injection resistance is established. The evaluator shares placement rules with the planner. Campaign-specific phrase matching remains in clearance.py. Manual review is appropriate before relying on these approvals.

The queue contains 19 unresolved visual approvals on unfunded variants, 12 incomplete measurements and four roster concerns. A missing cue in a sparse frame sample cannot establish absence throughout a video. No hosted pilot was possible with the available configuration.
