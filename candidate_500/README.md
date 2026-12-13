# Campaign allocation agent

This is the offline candidate for Are the Campaigns Working? Extract the contents of code.zip directly under code/ in a fresh copy of the December starter checkout. Keep the original dataset/ beside code/. The archive has no credentials or media files.

## Reproduce the scored plan

Use Python 3.12, FFmpeg and ffprobe on PATH. Use the pinned Python requirements below and point TESSDATA_PREFIX at a directory containing eng.traineddata. Windows validation used Python 3.12.16 and tesserocr with English data. With no TESSDATA_PREFIX the agent can use the standalone tesseract executable. OCR text can differ with another build, font engine or language file. Run from the checkout root.

    python -m pip install -r code/requirements.txt
    python -B code/main.py
    python -B code/evaluation/main.py

The agent calls agent.run.plan_case for each request in input order. The writer replaces output.csv, code/traces.jsonl and code/usage.json. The evaluator reads these files, rebuilds checks from the original tables and writes both required evaluation reports. It exits nonzero for a failure. The worked answers are opened only by the separate development run and sample scorer.

    python -B code/main.py --sample
    python -B code/evaluation/score.py
    python -B code/evaluation/test_safety.py
    python -B code/evaluation/test_evidence.py
    python -B code/evaluation/test_buttons.py
    python -B code/evaluation/probes.py
    python -B code/evaluation/stress.py
    python -B code/evaluation/mutations.py
    python -B code/evaluation/swaps.py

The safety tests simulate failed API requests locally. For a 12-dimension assessment, generate another offline run from a separate clean checkout and supply its root as the last argument.

    python -B code/evaluation/assessment.py ../second_run

## Planning

The retrieval layer joins campaigns, eligible scopes, ads, deliveries, versioned limits and matching reports visible by as_of. A reported result may still be unsettled. Missing measurements do not qualify as zero. A signed fixed cohort can support a worst-case authorization even if the comparison still needs review.

For divisible inventory, ranking uses expected qualifying outcomes or net contribution per dollar. The planner enumerates small priority orders, applies capacity and shared limits and separately handles fixed options. These are historical linear projections. Stronger response at a new spend level is unproven. No single-factor causal effect follows from a package-level comparison. Mixed or contaminated batches remain separate. An experiment is a proposal only. Obtain an approved budget, disjoint roster and mature readout before launch.

## Media

FFmpeg extracts frames within served segments when supplied. The media bytes and millisecond offset identify development-time observations in agent/observations.json. agent/scenes.json records supplementary visual inspection of signed windows, sampled offsets, scene summaries and supporting OCR from additional frames. Observations were reviewed with Codex GPT-6 during development. The scorer uses these source annotations offline. A missing required cue in the documented samples can justify withholding authorization. It cannot establish that a cue is absent from every frame. Scene gaps never authorize spending. Some placement checks still use product-specific phrases and script tests.

The approval evaluator does not call the planner's clearance function. It checks signed terms, media hashes, frame provenance, body and button consistency, gallery order, selected visual details and the recommendation. It uses the same underlying media annotations and some common retrieval functions. This is not independent human verification of every description. A substantive button change on an unconstrained booking requests refreshed evidence. Locked substitutions or instruction text fail. OCR alone cannot authorize spending.

## Validation and limits

The local evaluator recorded 483 PASS, 17 NEEDS_REVIEW and zero FAIL. The 17 include 12 incomplete measurements, four roster issues and one ambiguous visual alternative. Six full holds passed. All verdicts apply to the checks implemented. The independent optimization audit uses SciPy HiGHS for 471 divisible decisions, checks 21 reservation choices, two fixed package decisions and six empty feasible sets. It assumes the eligibility screen and historical response model are appropriate. It does not establish future lift.

The previous evaluator retained one disagreement on gift-oriented copy. The recipient question, campaign audience, matching package title and late-delivery evidence support the candidate. That judgment is interpretive. The prior evaluator required its own clearance helper to produce exactly the same decision.

Offline scoring uses zero provider calls. No hosted pilot ran in this validation environment. Do not supply --live for reproduction. Optional live mode transmits selected campaign materials and may incur cost. Model settings must remain private. Development chat tokens are outside the scoring report.
