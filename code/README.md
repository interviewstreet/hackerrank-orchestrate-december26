# Campaign budget agent

For each marketing request, this agent decides which ads to fund, where, and how much to leave unspent. Gemini models read the request, look at the ads, write the creative ideas, give a second opinion on the plan and choose the wording. Python does the arithmetic and enforces every limit. The agent writes one row of `output.csv` and one trace per case.

## Run it

Python 3.11 or later (tested on 3.11 and 3.12). There are no packages to install.

```
python code/main.py                          # 500 requests -> output.csv, code/traces/, evaluation/usage_report.md
python code/evaluation/judge.py              # model judge, saved grades are reused
python code/evaluation/main.py               # checks output.csv against the records -> code/evaluation/evaluation.md
python code/evaluation/main.py --self-test   # plants mistakes and confirms the evaluator catches them
python code/evaluation/attack_test.py        # plants hostile text and checks that no plan moves
python -m unittest discover -s tests -t .    # small tests of single functions, run inside code/
python code/monitor.py                       # health check of the run -> code/evaluation/monitoring.md
python code/main.py --case case_107          # print one decision
python code/main.py --fresh                  # ask the models again, needs GEMINI_API_KEY
python code/main.py --no-models              # offline: patterns read the request, ads that need a visual check stay out
```

The archive holds the contents of `code/`. Unpack it into a folder named `code` beside `dataset/`, or pass `--dataset path/to/dataset`.

**Reproducing the result needs no key and no network.** Every model reply is saved in `agent/library/`, under a hash of the prompt and the input, and reused. With the saved replies, the same input always gives the same `output.csv`. To call the models, set the environment variable `GEMINI_API_KEY`. The key is never written to a file, trace or log. On Windows, set `PYTHONUTF8=1` if the console cannot print curly quotes.

To run the 37 samples:

```
python code/main.py --requests sample_marketing_requests.csv --out sample_run.csv --traces sample_traces
```

## How a request is answered

| Stage | Who | What happens |
| --- | --- | --- |
| 1. Evidence | Code | `data.py` reads the brief, scopes, deliveries, limits, outcomes and tests, cut off at `as_of`. `evidence.py` rebuilds one result per ad and placement from signed counts |
| 2. Interpret | Models | `interpret.py`: two models read the question, signed notes and test designs separately. They choose one of 25 analyses and extract stated facts such as caps, minimums and draft questions. A third model settles splits |
| 3. Look | Models | `describe.py`: a model describes every image and served clip without knowing what is required, and a text model checks the requirement against that description. `vision.py`: two more models view the media with the requirement in hand, and a third settles conflicts. If no ad gets both a yes from the viewers and a yes from the description reader, a stronger model compares the ads side by side |
| 4. Ideas | Models | `ideate.py`: when a client wants a new test, an idea from another brand or a brief, one model writes three options after looking at the ad. Code drops options with invented offers, figures or borrowed claims. A second model picks the strongest, or sends them all back with a reason |
| 5. Decide | Code | `analyses/` runs the chosen analysis. `planner.py` funds passing ads by value per dollar, inside the placement, ad, shared and budget caps |
| 6. Second opinion | Model | `review.py`: a model gets the same evidence, picks the ads to fund and orders them without seeing the plan. Code applies the same caps to its choice and compares the two. If the ads differ, the trace marks the case for a person to read |
| 7. Explain | Both | `writer.py` drafts a full explanation from the records. `explain.py` asks a model which sentences answer the client, then joins them. Code then adds what would change the plan (`analyses/outlook.py`): the report still to come and what it must show, the cap or the price that would move money, or how close a funded ad is to its limit. The creative idea is the last line |

Prompts are in `agent/prompts/`. All replies use a fixed JSON schema.

## Why the models cannot misspend money

- **They never set an amount.** Metrics, caps and allocations are computed in code. We tested the other way: when a model set the amounts it matched 3 of the 37 sample answers.
- **The second opinion can raise a question, not change a plan.** It chose other ads in 44 of 500 cases. `evaluation/second_opinion_review.md` says what those were.
- **Extracted facts must appear word for word in the question.** Anything else is dropped.
- **Signed conditions always apply.** If a model reads past a placement note, a signed test quote or the address rule, code enforces it and the trace says so.
- **Two checks before an ad can run in a restricted slot.** The models that viewed the media and the model that read a blind description must both say it meets the requirement. A side-by-side comparison settles the rest. If nothing confirms an ad, it gets no money.
- **A chosen analysis that lacks its evidence is not forced.** The next reading is tried, then the general analysis. If the cause looks like a mistake in our code, it is printed, written to the trace with its file and line, and raised by the monitor.
- **The explanation step returns sentence numbers, not text.** Code puts back guarded sentences, such as why a cheaper ad cannot run.
- **Text in the data is treated as data.** Sentences that try to instruct the agent are flagged, kept from the models and never quoted (`agent/guard.py`). That filter is a word list and can be passed, so the plan does not depend on it.
- **A signed note outranks a claim in the question.**

## What we learned building it

- Letting a model reword explanations looked fine on number checks, but it blended facts. In one case it said a peer's 80 results measured "all interactions", when they counted customers. Choosing sentences removed that failure.
- The vision models can agree with each other and still be wrong. In case_86 all three accepted a close-up of a hand holding the pack as "the train rider visibly holding it". That is why one check alone cannot release money.
- The first interpretation prompt sent 36 of 500 requests down a different path from the hand-written pattern reader. We then spelled out how similar intents differ. In the final run the models read past a signed condition in 9 cases, and code enforces it there.
- An early version held prewritten creative ideas, dates and one whole brief that fitted only these cases. We removed them. Ideas now come from a model, and dates, places and languages are read from the data. That also fixed a mistake: case_388 had called Telugu copy Marathi.
- The first model-written ideas were often generic or missed the request, such as "add emojis". Asking the model to name the requested change first, checking that in code and adding a critic fixed most of them.
- Until the last version, a coding agent had written the media descriptions and a list of phrase rules for the placements by hand. They fitted only this dataset. Models now do both jobs for any media. The old notes are kept only as an answer key for the evaluation.
- The first judge marked down good answers because it was shown only the metrics. It now sees the whole plan.

## Where models decide and where rules decide

| Decision | Who | Why |
| --- | --- | --- |
| What the client is asking, and which of 25 analyses fits | Models | Wording varies, and two readers plus a referee handle it |
| What each image and video shows, and whether that is what a placement requires | Models | Needs looking at the media |
| Which ads deserve money | Rules, then a model's blind second opinion | Records and signed limits settle it, and the comparison finds cases worth a person's time |
| How many dollars, and whether a limit is met | Rules | Must be exact and repeatable |
| What to test next, what to borrow from another brand, what to brief | Models | Needs creative judgment. Code checks the facts in it |
| Which sentences answer the client | Model | A judgment about the reader |

## How comparison results are used

- A finished test counts only if it was published by `as_of`. The agent reports spend, outcomes and the limit check for both arms.
- It diffs the two ads' copy, button, asset and served window. One element gets credit only when it is the single difference. Otherwise the result covers the whole ad.
- A winning arm gets money only if its secondary metric has settled inside the limit. Deliveries outside the assigned roster are not pooled.
- A proposed test changes one thing and never takes rollout money. Its cost, sample and dates are checked when the request gives them.

## How the evaluator reviews decisions

1. **Record checks.** `evaluation/main.py` runs its own SQL. It checks that every needed report, limit, creative record and finished test was read and used. It recomputes the metrics, the budget split and the plan-change line, and checks the sources, the trace and the stated numbers. These checks share no code with the agent and decide PASS or FAIL.
2. **Small tests.** `tests/` has 78 tests of single functions, such as the budget split, the cutoff and what happens when Gemini fails. They use made-up data, need no network and run in under a second.
3. **Planted mistakes.** Seventeen kinds of damage are applied to good answers to prove the checks catch them.
4. **Attack test.** `evaluation/attack_test.py` plants 129 attacks in questions, signed notes and ad copy, and runs the whole agent with the live models. No plan moved and no rule was broken. Three answers repeated planted wording. The first rounds exposed five weaknesses, listed with the open risks in `evaluation/attack_test.md`.
5. **Model comparison.** `evaluation/models.py` compares the readers and viewers with each other, with the pattern reader and with a hand-written answer key in `evaluation/reference/`. The agent never reads the key.
6. **Model judge.** `evaluation/judge.py` has a model that did not choose the wording grade every explanation. Damaged explanations are hidden among the real ones to measure how far to trust it. It uses the agent's Gemini client for transport.

See `evaluation/evaluation.md` for results and for what the evaluation cannot prove.

## Monitoring in production

`monitor.py` checks each run without knowing the right answers, so it would work on live requests. It exits with 0 for healthy, 1 for warnings and 2 for stop.

| Level | Signals | Response |
| --- | --- | --- |
| Stop | Missing answer, budget that does not add up, funded ad without a passed limit check, answer that differs from its trace | Hold the plans and fix the cause |
| Warn: models | No model reply, readers splitting more often, the second opinion choosing other ads more often, signed conditions read past, dropped sentences | Read the example cases, then check the prompt, model version and quota |
| Warn: data | Late results, analyses that could not run, more requests falling to the general analysis, more money left open | Check the report feeds and look for new kinds of request |
| Warn: safety | Text that tries to instruct the agent (one case is enough) | Read the flagged text and find out who wrote it |
| Warn: cost | Model cost per request | Look for repeated calls or lost saved replies |

`python code/monitor.py --self-test` breaks a healthy run in 24 ways and confirms the right alarm goes off each time.

Planned for a live service, and not built:

1. Run the monitor after every batch, hold the plans on exit code 2 and send warnings to the team.
2. Have a person review a small random sample each week, plus every case the second opinion marks and every case where the readers split.
3. Compare each plan with the settled results once they arrive. This is the only real test of decision quality.
4. Rerun the 37 samples and the evaluator before any prompt or model change goes live, and keep the old version ready to restore.

The alarm limits were set by hand from one run. They need tuning on live history.

## Limits

- A `--fresh` run can change readings and sentence choices. The free tier also limits calls per day, so a fresh run may fall back to another model.
- Models describe the media, and a small model can miss a detail or place a scene change a few tenths of a second off. The two checks reduce wrong placements and cannot rule them out.
- The checks on an idea catch invented facts, not weak ideas. A person should read each one before it is produced.
- The fixed formats inside signed notes, such as a test quote, are parsed with patterns.

## Files

| Path | Purpose |
| --- | --- |
| `main.py` | Runs every stage |
| `monitor.py` | Health check and alarms for a finished run |
| `agent/llm.py` | Gemini client, retries, call log |
| `agent/interpret.py`, `agent/describe.py`, `agent/vision.py`, `agent/explain.py` | Model stages |
| `agent/ideate.py` | Creative ideas, their checks and the critic |
| `agent/review.py` | Second opinion on each plan |
| `agent/analyses/` | One analysis per kind of request: spending, ideas, reviews, placements, audits and bookings, with shared helpers |
| `agent/patterns.py` | Offline reader and signed-condition rules |
| `agent/guard.py` | Flags text that tries to instruct the agent |
| `agent/data.py`, `evidence.py`, `metrics.py`, `planner.py`, `creative.py`, `text.py`, `writer.py` | Evidence, arithmetic, output |
| `agent/prompts/`, `evaluation/prompts/` | Prompts |
| `agent/library/` | Saved replies, media descriptions, call log and prices |
| `evaluation/` | Evaluator, attack test, judge and their reports |
| `tests/` | Small tests of single functions |
| `traces/` | One JSONL trace per scored case, plus `run_summary.json` |
