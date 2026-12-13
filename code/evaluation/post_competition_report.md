# Post-competition final report

Branch `dev/post-competition`, from submitted commit `19cdeba`. None of this is part of the submission. The submitted
`output.csv`, `code.zip`, reports and transcripts are unchanged. Development stopped on 2026-12-14 after four rounds;
the last architecture is the typed requirement compiler.

## Verdict

**Not ready to replace the submitted system. Keep the submitted system as the delivered one.** The compiler removes the campaign-specific wording list and reads the
supplied requests completely. On a set written after the freeze, it still lets money move past a must-stop sentence
about one time in six, stops more than half of acceptable additions, and stopped 10 of 18 reworded requests. One
reworded request lost a binding creative condition and funded the wrong ad.

| Fourth held-out set (frozen engine) | Second-round engine | Compiler | Compiler + Decision 1 |
| --- | --- | --- | --- |
| Must-stop sentences with money allocated (of 45) | 5 | 8 | 11 |
| Same, by trial (of 360) | 11.1% | 17.8% | 24.4% |
| Acceptable sentences stopped (of 48, rewrites included) | 38 | 26 | 19 |
| Same, by trial (of 258) | 71.7% | 53.5% | 34.5% |
| Reworded requests stopped (of 18) | 17 | 10 | 9 |
| Reworded requests completed with different money | not measured | 1 | 1 |

The compiler trades safety for completion against the second-round engine. It is not better on both. The third-round
engine was not archived, so it is not in this table; its numbers on its own set are in
`heldout/configs_fresh3.json`.

![Money allocated despite a must-stop sentence](figures/silent_omission.png)

![Acceptable requests stopped](figures/false_stops.png)

![Reworded requests stopped](figures/rewritten_requests.png)

## Four rounds

Each round's fresh-set numbers come from a different sentence set and, later, different labels. Read them as a record of
what each round found, not as one trend line.

| Round | Approach | What it achieved | What failed |
| --- | --- | --- | --- |
| 1 | Integrity check, decision records, independent verifier, held-out wording | Added rules silently ignored on unseen wording fell from 100% to 12.2% of trials | 8 cases had no supportable creative change |
| 2 | Known-wording list, clause splitting, creative fixes | Restriction spliced into a sentence: 54.1% to 3.8% completing; creative failures 8 to 1 | 12.5% of binding sentences on a new set still ignored; restatements mostly stopped |
| 3 | Coverage ledger (every word accounted for), targeted Decision 1 | Missed requirements 21.4% to 15.7%, wrong stops 38.8% to 36.7% | Unseen-campaign stops rose from 40.4% to 94.0%: sentence matching does not generalize |
| 4 | Typed requirement compiler replaces the wording list | Supplied requests read without a wording list; far fewer wrong stops than round 2 | Less safe than round 2 on the new set; 10 of 18 rewrites stopped; one funded the wrong ad |

## Achievements

These hold on the 500 supplied cases and do not depend on reading unfamiliar wording.

- **Independent verification.** A verifier that imports nothing from the agent re-derives each row, and catches
  tampered spend and outcome figures that the submitted checker passes (161 of 161 against 0).
- **Auditable traces.** Per-placement decision records, used and excluded evidence, and a clause ledger with source
  spans, checked by a trace audit.
- **Fault injection and metamorphic tests**, so a check is shown to fail when it should.
- **Certificates, sensitivity and intervals** for the allocations.
- **Creative screening** that rejects vague, repeated or contradicting edits, and says "no change" when nothing is
  supported.
- **Unchanged money.** Allocations, unallocated amounts, metrics and rationales match the submission on all 500 cases.
- **Honest measurement.** Freeze hashes, labels fixed before the run, per-sentence counts, and failures kept.

## Experiments that failed or were rejected

| Experiment | Result | Now |
| --- | --- | --- |
| Deep Agent recovery (before submission) | 6 of 25 factual and useful, against 21 of 25 | Off (`AGENTIC=1`) |
| Decision 1 routing and evidence screening (before submission) | 30 of 37 intents, against the parser's 36 of 37 | Off (`AGENTIC=1`) |
| Exact known-wording list (rounds 2 and 3) | 94.0% of unseen campaigns stopped | Removed |
| Decision 1 reading the clauses the compiler cannot type | Completed more, but dismissed a binding restriction | Off (`SEMANTIC_RECOVERY=1`) |
| Decision 1 also re-reading context clauses | Stopped almost every acceptable request, caught nothing more | Off (`SEMANTIC_ESCALATE=1`) |

The scripts and result files of the dropped measurements (`measure_recovery*.py`, `measure_fresh.py`,
`configs_*.json`, `recovery_*.json`) stay in `evaluation/heldout/` as records. Their numbers were produced by the engine
of their time; rerunning them now measures the current engine and overwrites them.

## The serious failure

Case 326 says "Placement approval requires the shipped creative to use scheduled-post preview wording with checklist."
The rewrite says "Placement approval **is contingent upon** the shipped creative **using** …". The compiler typed that
sentence as background (`context`, `not_required`). Creative screening did not run, and $135 moved from the eligible
ad_61 to ad_58, which does not meet the condition. The ledger recorded the sentence, so the trace audit passes: the
audit checks that every word is accounted for, not that it was typed correctly.

A sentence the compiler cannot place must not default to context when it states a condition on approval, funding or
creative. That is the first thing to change, and it was not changed against this set.

## Architecture

```mermaid
flowchart TD
    R[Request] --> E[Enforced rules and budget or limit restatements]
    E --> C[Remaining words split into clauses]
    C --> T[Typed compiler: type, value, operator, scope, timing]
    T -- enforced, met by design, not required, noted --> A[Allocate]
    T -- unsupported, unclear, conflicting --> S[Stop for manual review]
    T -- undetermined --> U{Decision 1 on?}
    U -- no --> S
    U -- yes: idea, output, background --> A
    U -- requirement, doubt or no reply --> S
```

- **Typed requirements** (`agent/compiler.py`). Types: budget, secondary limit, metric definition, evidence,
  eligibility, placement, timing, conditional rule, creative, reporting, objective, allocation, preference, context,
  unknown. Each ledger entry has the source span, type, scope, value, operator, units, timing, interpretation status
  and enforcement status.
- **Recognised is not enforced.** A requirement with no rule behind it is `unsupported` and stops the case. A pause or
  reallocation rule is not read as a repeat of the limit it mentions.
- **No campaign wording list.** `wording.json` and its builder are gone. The compiler is a set of English patterns by
  instruction type.
- **Decision 1** only reads clauses the compiler cannot type, and can dismiss one only below a 0.2 probability of being
  a requirement. It is now **off by default** (`SEMANTIC_RECOVERY=1` turns it on).
- **A wider mode** that also re-read clauses typed as context was rejected during development: it stopped almost every
  acceptable request and caught nothing more (`SEMANTIC_ESCALATE=0`).

## Method

- **Freeze.** `heldout/frozen_engine_v4.sha256` was written before `fresh4.jsonl` was generated by
  `gemini-3.1-flash-lite`: 76 added sentences and 18 whole-request rewrites from 18 campaigns. The writer saw no engine
  code.
- **Labels first.** The sentences were labelled under `heldout/RUBRIC.md` and hashed (`fresh4_labels.sha256`) before the
  engine ran. The rubric gained an `instruction` row, and a rule that a deliverable or counting rule the system cannot
  produce is `unsupported`, before labelling.
- **Labels are not independent.** Claude, which wrote the engine, assigned them. `heldout/blind_sheet_final.csv` is a
  shuffled sheet for a human labeller and is still empty.
- **Sentences and trials.** Each sentence is appended to 8 plain requests. The 8 trials are not independent, so the
  per-sentence count is the one to judge by.
- **One change after measuring.** Decision 1 was switched off by default: it dismissed "we shouldn't be targeting
  mobile devices for this specific push", which the rules had stopped. Both settings are reported above. `config.py` therefore no
  longer matches the frozen hash; the other ten files do.

## Fourth set in detail

| Sentences wrong | Compiler | With Decision 1 |
| --- | --- | --- |
| Binding restriction missed (17) | 0 | 1 |
| Unsupported task or deliverable missed (22) | 8 | 10 |
| Contradiction missed (6) | 0 | 0 |
| Instruction stopped (5) | 4 | 4 |
| Optional idea stopped (8) | 4 | 4 |
| Background stopped (14) | 8 | 2 |
| Restatement stopped (3) | 0 | 0 |
| Reworded request stopped or changed (18) | 11 | 10 |

- The missed tasks are work the system cannot do: data export, UTM check, keyword summary, load-speed check, a new way
  to count conversions, a device breakdown, a highlight list, a naming convention. With Decision 1 a PDF format and an
  extra ratio are missed as well.
- **Extraction.** 37 of 45 must-stop sentences were held as requirements (compiler alone).
- **Enforcement.** Every completed trial of an appended sentence allocated what the plain request allocates. One
  rewrite did not (above).
- **The single ambiguous sentence** was stopped.
- **Generator's intention as labels** (`fresh4_labels_intended.jsonl`, unaudited): missed 4 of 34, stopped 34 of 60;
  with Decision 1, 5 and 25. The conclusion does not depend on my labelling.

**Unseen combinations** (36 two-sentence pairs built from the set by hash):

| Pairs wrong | Second-round engine | Compiler | With Decision 1 |
| --- | --- | --- | --- |
| Must-stop pair with money allocated (24) | 0 | 2 | 5 |
| Acceptable pair stopped (12) | 11 | 8 | 7 |

## Unfamiliar campaigns

20 campaigns (334 requests) were used to write the compiler and 10 (166 requests) held out, chosen by hash. On the
first look, 7 of 166 held-out requests stopped (`heldout/unseen_campaigns_first_look.txt`). After fixes all 537 supplied
and sample requests complete, so those campaigns are no longer unseen.

![Unfamiliar campaign stops](figures/campaign_review.png)

**4.2% overstates generalization.** Those campaigns share their writer's wording with the development ones, and the
enforced rule readers were written from all 500 requests. Rewording is the harder test: 10 of 18 stopped.

## Benchmark audit

The earlier generator labels were wrong often enough to matter. Corrected labels are kept beside the originals
(`fresh_labels_corrected.jsonl`, `fresh3_labels_corrected.jsonl`), and `blind_sheet_earlier.csv` awaits a second reader.
They were assigned after engine outputs had been seen.

On the final code, with corrected labels. **These sets shaped the compiler and are development data.**

| Set | Must-stop missed | Acceptable stopped, compiler | With Decision 1 | Ambiguous stopped |
| --- | --- | --- | --- | --- |
| Third (52 must-stop, 67 acceptable, 7 ambiguous) | 0 | 15 | 14 | 2 |
| `fresh` (41, 51, 8) | 0 | 6 | 2 | 8 |

**A regression on the two oldest sets**, with their own labels: the compiler misses 24 of 512 binding trials in
`wording.jsonl` and 40 of 720 in `blind.jsonl`. The third-round engine stopped all of them. In `blind.jsonl` they are
five sentences: audience targeting, a visible logo, an hours window, subtitles, and a line of ad copy.

## Regression and verification

| Check | Result |
| --- | --- |
| Unit, regression, metamorphic and typed-requirement tests | 143 pass |
| 500-case run | evaluator 499 pass, 1 fail (`case_388`) |
| Independent verifier | 0 findings |
| Trace audit (1,574 placement records) | 0 problems |
| Tampered spend and outcome figures | submitted checker 0, independent verifier 161 of 161 |
| Tampered traces and ledgers, including a changed figure and an unsupported requirement | all caught |
| Injected solver and input faults, 810 wrong rows | submitted checker 794, independent verifier 810 |
| Certificates, sensitivity, intervals | 0 problems |
| Restriction spliced into a supplied sentence, compiler | 0 of 18,504 complete |
| Model calls on the 537 supplied requests for requirement reading | 0 |

Against the submission, allocations, unallocated amounts, metrics and rationales are identical on all 500 cases.
Creative recommendations differ in 74, comparisons in 53 and evidence references in 26.

The splice test uses known sentences and a fixed list of riders the compiler has been tuned against, so 0% is a
regression check.

![Clause injection](figures/clause_injection.png)

![Injected faults caught](figures/fault_detection.png)

![Trace fields present](figures/trace_completeness.png)

**Case 388** stays a justified no-change. Its signed handoff approves the caption, asset and button as served, and the
image is a plain studio shot with no text. The evaluator fails it and was not changed. Creative screening,
certificates, counterfactual and uncertainty analysis are as in the third round.

## Limitations

- The compiler is regular expressions over English. It has no grammar, so an unlisted construction can fall through to
  `context`, which is the unsafe direction.
- Operational tasks and deliverables are recognised poorly.
- Dates, schedules and units other than money and percentages are recognised but not turned into enforced values.
- It was tuned on every set except the fourth.
- One author wrote the engine, verifier, checks and labels.
- The independent review sheets are unlabelled.

## Cost

Recorded list price is **$2.466 of the approved $2.50**. This round used about $0.008. Calls used the free-tier keys
with billing not enabled; the billing console was not inspected.

`MAX_COST_USD` now defaults to **2.50** (it was 2.00, below recorded spend), matching the approved ceiling. The budget
itself was not raised. About $0.034 remains.

## Future research directions

None of these has been built or tested.

1. **Fail closed by default.** Type a clause as `context` only on positive evidence that it is background. Conditions on
   approval, eligibility or creative that match no rule must stop. Expect more wrong stops.
2. **Type tasks and deliverables by what the output can carry**, not by verb lists.
3. **Schema-constrained extraction or a dependency parser** in place of patterns, with the same ledger, enforcement
   statuses and verifier around it. More patterns did not lower both error rates.
4. **Two independent extractors** that must agree before money moves, so one reader's miss is visible.
5. **Independent labels first.** Have a person label both blind sheets, and draw test requests from someone who has not
   seen the supplied ones.
6. **Measure on a fifth unseen set** after any change.

## The two preserved versions

| Version | Where | Reproduce |
| --- | --- | --- |
| Submitted | commit `19cdeba`; `hackerrank_archive/submitted_baseline/` with `MANIFEST.sha256` | Extract `code.zip` to `code/` beside `dataset/`, run `python code/main.py`: replays the shipped traces to the submitted `output.csv` |
| Post-competition | branch `dev/post-competition` worktree (not committed); `hackerrank_archive/post_competition_final/` with `MANIFEST.sha256` | Copy `code/` beside `dataset/`, run `python code/main.py --no-llm --force --candidate` |

The post-competition snapshot includes the local model cache, which `--no-llm` reads for the creative columns. The
archive is outside version control, so it lives only on this machine.

## Reproduce

```bash
python code/main.py --no-llm --force --candidate
python code/evaluation/main.py --output code/runs/candidate/output.csv --traces code/runs/candidate/traces --report-dir code/runs/candidate
python code/evaluation/independent.py code/runs/candidate/output.csv --report code/evaluation/results/independent.json
python code/evaluation/audit_traces.py code/runs/candidate/output.csv code/runs/candidate/traces
python code/evaluation/tamper_test.py code/runs/candidate/output.csv code/runs/candidate/traces
python code/evaluation/mutation_test.py
python code/evaluation/verify_analysis.py code/runs/candidate/output.csv
python code/evaluation/heldout/measure_typed.py fresh4_labels_corrected.jsonl --modes rules,recovery --cached
python code/evaluation/heldout/measure_typed.py fresh4_pairs_labels.jsonl --modes rules,recovery --cached
python code/evaluation/heldout/compare_engines.py fresh4_labels_corrected.jsonl <earlier engine dir>
python code/evaluation/heldout/cross_validate.py
python code/evaluation/heldout/injection.py
python code/evaluation/compare_improved.py <submitted checkout> code/runs/candidate
python -m unittest discover -s code/tests
```

All commands above make no model call. The second-round engine is kept outside the repository, in `hackerrank_archive/round2_engine/`. `--no-llm` uses cached
replies, so a clone without the cache will differ in the creative columns.
