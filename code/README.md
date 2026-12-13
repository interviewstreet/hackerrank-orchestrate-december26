# Campaign allocation agent

## Key findings

Full report with methods and figures: [evaluation/consolidated_report.md](evaluation/consolidated_report.md).

| component | result | decision |
| --- | --- | --- |
| Decision certificates | 500 checked, 0 problems | accepted |
| Sensitivity | 577 thresholds re-derived, 0 disagreements | accepted |
| Uncertainty | 1,087 secondary intervals, 0 failures; 357 of 582 funded placements straddle the client's limit | accepted as a caveat |
| Metamorphic tests | 12 of 12 pass (80 tests in all) | accepted |
| Gemini Decision 1 | 30 of 37 labelled intents (parser 36); sent 24 of 25 to the agent | rejected |
| LangChain Deep Agents | 6 of 25 factual and useful after media review (V1: 21 of 25) | rejected, off by default |

Cited times in cases 170, 300 and 456 were off by up to 1.3 s and are now narrowed to frame-verified intervals
(`agent/timing.py`, checked by `evaluation/timestamps.py`). Other cited times are not all verified this way.

## Post-competition version (branch `dev/post-competition`)

**Not the submitted system, and not recommended as a replacement for it.** On unfamiliar wording it still lets money
move past some requirements and stops many acceptable requests. Full results, failed experiments and future directions:
[evaluation/post_competition_report.md](evaluation/post_competition_report.md).

The sections after this one describe the submitted system. This version adds:

- `agent/compiler.py` turns each clause into a typed requirement (type, value, operator, scope, timing, enforcement).
  `agent/integrity.py` keeps them in a per-request ledger in the trace and stops the case (no allocation, manual review)
  when one is unsupported, unclear or conflicting.
- `agent/records.py` writes placement decision records and used or excluded evidence into each trace.
- `agent/quality.py` rejects vague, repeated or contradicting creative edits.
- `evaluation/independent.py` verifies an output from raw files without importing the agent;
  `evaluation/audit_traces.py` checks each trace; `evaluation/mutation_test.py` and `tamper_test.py` inject faults.
- `evaluation/heldout/` holds the wording benchmarks, the labelling rubric, `measure_typed.py` and two blind review
  sheets that still need a human labeller.

Run it (no model call):

    python code/main.py --no-llm --force --candidate    # writes code/runs/candidate/, not output.csv
    python -m unittest discover -s code/tests

Plain `python code/main.py` on this branch is not the submitted replay: the agent code has changed, so it recomputes.

| Setting | Default | Meaning |
| --- | --- | --- |
| `SEMANTIC_RECOVERY` | `0` | `1` lets Gemini Decision 1 read clauses the compiler cannot type |
| `SEMANTIC_ESCALATE` | `0` | `1` also re-reads context clauses; rejected in testing |
| `MAX_COST_USD` | `2.50` | cumulative list-price ceiling; recorded spend is $2.466 |

## Unpack

`code.zip` holds the solution files at its top level. The commands here expect them in a folder named `code/` next to
the supplied `dataset/` folder.

    # Windows PowerShell, from an empty working folder
    Expand-Archive code.zip -DestinationPath code

    # macOS and Linux
    unzip code.zip -d code

Then copy the supplied `dataset/` folder, unchanged, beside it:

    <working folder>/
    ├── dataset/              supplied inputs (not in code.zip)
    ├── .env                  your API key; only needed to call the model
    ├── output.csv            written by the run
    └── code/                 contents of code.zip
        ├── main.py           entry point
        ├── agent/            the agent
        ├── evaluation/       evaluator, both reports, analysis, figures, results
        ├── tests/
        ├── traces/           one trace per scored request
        ├── requirements.txt
        └── .env.example

Run every command from the working folder.

## Setup

- Python 3.11 or newer. The default run needs the standard library only.
- `ffmpeg` and `ffprobe` on `PATH` to call the model on video or to check cited times.
- `pip install -r code/requirements.txt` only for the optional `AGENTIC=1` path; `matplotlib` only for the figures.
- `DATASET_DIR` can point to the inputs if they are elsewhere.

## Reproduce `output.csv`

    python code/main.py

**This replays the shipped traces.** Each case whose trace matches the agent code and the request's `as_of` is taken
from `code/traces/` without recomputation, so the command rebuilds the submitted `output.csv` byte for byte, with no
API key and no model call. It shows that the file follows from the traces, not that a new run would give the same
answers.

## Run from scratch

    python code/main.py --candidate    # ignores the shipped traces; writes into code/runs/candidate/

This needs a Google Gemini API key in `LLM_API_KEY`, set in the environment or in `.env` in the working folder (see
`code/.env.example`), and `ffmpeg`. The model cache is not shipped, so the submitted run's 394 calls (about $0.56 at
list price, see `code/evaluation/usage_report.md`) are made again. Replies can differ, so rows with model-judged or
model-drafted content can differ. Free-tier daily limits (20 requests per strong model per project, as observed) can
stop a run; rerun the same command later and it continues. A case still missing an answer is incomplete, and the run
exits with status 2 without writing the final CSV. Without a key 161 cases are incomplete.

Other commands:

    python code/evaluation/main.py --report-dir code/runs/check   # evaluate ./output.csv; --judge 40 adds model review
    python code/main.py --sample                              # worked samples
    python code/evaluation/compare_samples.py code/runs/sample/output.csv
    python code/evaluation/analysis.py                        # certificates, sensitivity, uncertainty
    python code/evaluation/verify_analysis.py                 # independent check of the three
    python code/evaluation/timestamps.py                      # cited times against the videos (ffmpeg)
    python code/evaluation/consolidated.py                    # report, figures, results (see note)
    python -m unittest discover -s code/tests                 # unit, regression and metamorphic tests

Without the local model cache (not shipped), `evaluation/main.py` writes an empty usage report and
`consolidated.py` cannot score intents, so both would replace shipped figures. Keep the shipped reports as the record
of the submitted run.

## Design

1. **Retrieval** (`agent/data.py`): read-only SQLite, filtered to the request's `as_of`.
2. **Rule readers** (`agent/textrules.py`): deterministic parsing of requests, account notes and test audits.
3. **Creative gate** (`agent/creative.py`): the model judges delivered media only where a signed condition applies.
   Videos are trimmed to the portion that played. An unverified condition is never treated as met.
4. **Allocation** (`agent/solvers.py`): greedy, one-block, full-budget net and fixed-bundle allocators.
5. **Comparisons** (`agent/comparisons.py`): completed A/B readouts and proposed test cost, sample and timing.
6. **Output** (`agent/compose.py`): metrics, evidence and templated rationales from retrieved values.

### Creative candidates

Every candidate passes one screen (`agent/screen.py`): figures, offers and clock times found in the sources and inside
the served footage, cuts of at least 3 s, no competitor wording or names, no echo of the request, locked captions,
tested opening lines and signed cues respected, and what the request asked for present.

1. A cached first draft (`agent/creative.py`) is used if it passes the screen.
2. If the ad carries an opening line that won a comparison and no new change is asked for, keep that line. No model.
3. Otherwise `agent/advisor.py` drafts from the served footage. Claims cite supplied source IDs; a second pass confirms
   what the draft says is visible or audible, and a third rejects changes that assume something absent or stack a new
   headline on an existing one. Up to three repairs. An accurate but trivial draft (emoji only) is used only if no
   repair does better.
4. If nothing passes, the response says to keep the creative and the case is incomplete.

`agent/guard.py` holds the rejection rules. Claim sources are recorded in each trace's `provenance` step.

### Decision 1 and Deep Agent path (off by default)

`agent/agentic.py`, enabled by `AGENTIC=1`: Decision 1 reads the request, the advisor drafts, and a LangChain Deep
Agent (planning, record search, media inspection, up to two delegations, three submissions, hard call and cost limits)
tries again only where the advisor's draft is missing or trivial. Both were run on all 25 model-drafted cases and
rejected: the agent's drafts passed the automated gates far more often than they were true.

Two placement rules need care:

- A signed clearance that requires the caption unchanged blocks caption edits. A signed render cleared "with the
  supplied caption" applies to either ad when the request treats either supplied caption as fundable. This is an
  interpretation; the other reading would clear only the original caption.
- A funded still image that prints an address outside the placement's region is flagged. The amount does not change.

Signed "keep this" cues come from the clearance check and do not pass through the creative screen. No rule depends on a
case ID.

## How comparison results are used

A completed comparison is reported when it involves the request's deliveries and was published by the cutoff.
Assignment problems (broken randomisation, unresolved overlap) stop the difference being credited to the edit.
If more than one element differed, the ads are compared as shipped and no single element gets credit.
Proposed tests never move money in the current allocation.

## Evaluator and analysis

`evaluation/checks.py` imports nothing from the agent. It re-derives eligibility, ceilings, secondary gates, metrics and
evidence dates from the raw files and tests optimality by exchange. `evaluation/requirements_check.py` checks that the
question was answered. `evaluation/verify_discrete.py` re-verifies allocations: 460 match a linear-programme optimum,
22 bookings and bundles match exhaustive enumeration, and 18 follow the request's confirmed-outcome priority (a
conformance check, not an optimality proof). `--judge N` adds a model review; its verdicts are not stable and some have
been wrong. The rule checks share an author with the rules, so a pass is not proof of answer quality.

`evaluation/analysis.py` writes `certificates.jsonl` (objective, binding constraints, unfunded alternatives, evidence,
sensitivity, 95% intervals) and `analysis.md`. Most funded placements have a secondary-rate interval that straddles the
limit: they pass on the observed rate, not reliably.

`python -m unittest discover -s code/tests` needs only this package and the dataset (no model calls).
`tests/test_metamorphic.py` checks twelve relations, including caps, order and ineligible-ad invariance, post-cutoff
leakage, budget and limit monotonicity and offline reproducibility.

## Cost, quota and nondeterminism

Three different things:

- **Actual billing:** the solution uses only the two keys whose quota errors named free-tier quotas. The billing
  console was not inspected, so zero charge is expected, not confirmed.
- **List-price estimate:** `usage_report.md` prices every call at paid rates. `MAX_COST_USD` caps that estimate,
  including calls still in flight. It is our own limit, not a competition rule. On this branch the default is the
  approved ceiling, $2.50, and recorded spend is $2.466.
- **Provider quota:** strong models allowed 20 requests per day per model per project (observed 2026-12-12 and 13).
  `agent/quota.py` moves to the second project only for a model the first has used up, and remembers it until reset.

Cases run `WORKERS` at a time (default 4); output order and checkpoints do not depend on it. Network errors, rate
limits and invalid replies are retried, then the next model or project is tried; a case that still lacks an answer is
left incomplete. Allocations and metrics are deterministic. Model replies can differ between runs; cached replies make
a rerun on the same machine identical.

## Measured choices

- **Clearance gate.** On 26 hand-labelled verdicts from one annotator, `gemini-3.5-flash-lite` scored 25/26 with
  nothing wrongly cleared.
- **Agent path.** See Key findings; per-case verdicts are in `evaluation/results/review.json`, one reviewer, one run.

## Implementation gaps

- The screen checks that quoted text and figures exist, not that a stated time or peer is right. Times are enforced
  only for elements recorded in `agent/observations.json`.
- Claim provenance locates figures and record IDs. Many factual sentences have neither and are `unattributed`
  (counts in `evaluation/analysis.md`), and a located figure does not prove the wording.
- The call limit and cost ceiling apply to one process.
- Media observations are confirmed for model drafts only. The visibility check missed at least one false premise that
  a manual frame check caught.
- One answer (case_160) is an emoji-only caption test: grounded, but weak.
