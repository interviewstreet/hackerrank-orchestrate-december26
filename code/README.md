# Campaign budget agent

This agent reads a client's request, checks the evidence that was available on the decision date, and writes one budget plan per request. Code does all facts and arithmetic. Claude reads the rules in the request, looks at the creatives, and writes the explanation. Code then checks what Claude returned.

## Run it

You need Python 3.15, `ffmpeg` (with `ffprobe`) and an Anthropic API key. Tested on macOS with ffmpeg 9.1.

Extract these files into a folder named `code/`, next to the supplied `dataset/` folder:

```text
project/
├── .env        your key, copied from code/.env.example
├── code/       these files
└── dataset/    the supplied inputs
```

Set up once, from `project/`:

```bash
python3 -m venv .venv
.venv/bin/pip install -r code/requirements.txt
mkdir -p .work && cp -R code/transcripts code/descriptions .work/
cp code/.env.example .env        # then add your key
.venv/bin/python code/main.py --check-setup
```

**Reproduce `output.csv` with one command:**

```bash
.venv/bin/python code/main.py --fresh
```

It answers all 500 requests and writes `output.csv` next to `code/`. Our full fresh run took about 20 minutes and cost $26.64. If it stops, run the same command again to continue.

Useful options:

| Option | Effect |
|---|---|
| `--case case_71` | Runs one request and prints its plan. Repeatable. Does not write `output.csv`. |
| `--samples` | Runs the sample requests. |
| `--max-cost 5` | Stops before the run costs more than $5. |
| `--check-output output.csv` | Checks the format of a finished file. Free. |

Two folders hold prepared inputs that are made once per creative file:

- `descriptions/` says what each image or video shows, written by Claude. `--fresh` makes them again.
- `transcripts/` holds the speech of the videos, made on our computer with [whisper.cpp](https://github.com/ggml-org/whisper.cpp) 1.9.6. You need `whisper-cli` and the model `ggml-large-v3-turbo.bin` in `.work/models/` only to make transcripts for new videos.

The code has a total spending limit across runs, `SPEND_LIMIT_USD` in `agent/config.py`.

## How a plan is made

1. **Collect the evidence.** Code reads the request, the brief and the records of this case. Records published after `as_of` are hidden from every later step.
2. **Calculate.** Code recalculates the client's metric and the secondary rate from raw counts. Newer signed reports replace older ones. Dashboard exports and unsigned claims are never used as results.
3. **Read the rules.** Claude turns special rules in the request into a fixed form, such as a shared cap, a minimum count or a worst case. Each rule needs an exact quote, and code checks that the quote exists.
4. **Look at the creatives.** If an approval depends on the image or video, Claude judges the part that really played. If the answer could move money, it looks twice, and a third look decides a disagreement. If the result stays unclear, the ad gets no money.
5. **Allocate.** Code funds the best approved placement first, within all caps and the secondary limit. Money that no ad earns stays unspent.
6. **Explain.** Claude writes the text from a fact sheet. Code checks its references before the plan is saved.

Every step and every model call is saved in a trace. `traces/` holds the 500 traces behind the submitted `output.csv`.

## How comparisons are used

- Code compares both arms: caption, button, media, and the part of the video that played.
- Claude reads the design notes and says whether the test was fair. It does not see the results.
- A single element gets the credit only if the test was fair, has settled, and changed nothing else. If an image or video changed, the credit goes to it as a whole, not to one detail.
- Batches of one arm are added together only if the design allows it.
- The winning ad still needs an approved placement. A good test result does not replace a placement rule.
- If more evidence could change the decision, the agent proposes one future test with its arms, the one change, what stays fixed and a decision rule. If the request gives test costs, dates or sample sizes, code checks them.

## How the evaluator works

```bash
.venv/bin/python code/evaluation/main.py --plans output.csv --traces code/traces
```

The evaluator gives one verdict per request in `evaluation/evaluation.md`. This review costs about $13. Add `--code-only` for the free checks, and `--report other.md` to keep the supplied report.

1. **Code checks** share no calculation with the agent. They cover the evidence, the metrics, the test arms, the caps, the secondary limit and the budget.
2. **A fresh Claude review** then judges the meaning: the conditions, the comparisons, the creative claims and the text. It must quote what it criticises. A serious problem counts only if a second look confirms it.

We tested the evaluator on the 37 worked plans and on 10 plans that we broke on purpose. It passed 35 of the 37 and caught all 10.

## Result and known limitations

The submitted plans have **490 PASS and 10 FAIL**. We checked the ten failures by hand against the records and left the verdicts as the evaluator wrote them.

| Cases | What we found |
|---|---|
| 323 | The evaluator is wrong. It uses the count of 23, signed on January 26. A newer signed report from January 28 replaces it with 13. |
| 176, 578 | The evaluator is wrong. The quoted lines are spoken in the videos, but the evaluator sees only pictures. |
| 171, 581 | The placement rule has two readings. We read its short description as the name of one of the two ads. The evaluator applies it to the video alone. |
| 109 | The text calls one caption line the visible difference from the other ad, but a third line differs too. |
| 200 | One sentence reverses the condition for using the new caption. The recommendation in the same plan states it correctly. |
| 264, 383 | The proposed test only partly answers the client's question. |
| 552 | The explanation of a wrong number in the client's deck is doubtful. The budget does not depend on it. |

Other limits:

- The evaluator can also miss mistakes. We found and fixed one garbled sentence that it had passed.
- The agent and the evaluator use the same model, so they can share a blind spot. The code checks reduce this risk.
- Creative checks use sample frames, about two per second. Something visible for a shorter time can be missed.

## Cost and repeatability

`evaluation/usage_report.md` lists all model calls, tokens and costs. Producing the submitted plans took 1,418 calls and $26.44, about $0.05 per request. The evaluator cost $13.29.

- The agent uses `claude-opus-5-5` with medium effort. If that model declines a request, Anthropic's fallback model can answer. This did not happen in the submitted run.
- The calculations always give the same result. The model's answers can differ between runs, so texts will differ, and a close creative decision can move a budget.
- The submitted file comes from the last of several runs. After each correction of the code, only the changed questions were asked again. Identical questions reused their saved answers. `--fresh` asks everything again.

## Tests

```bash
cd code && ../.venv/bin/python -m unittest discover -s tests -t .
```

The tests need the dataset and the two prepared folders from the setup. They make no API calls.
