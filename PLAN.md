# Plan: campaign agent for HackerRank Orchestrate, December 2026

This plan covers building the agent, its evaluator, and the three submission files. We work through it one step at a time.

**How to read a step**

- **Do** is the action, **Result** is what exists afterwards, and **Check** is how we know it worked.
- `[PAID]` means the step calls the Claude API and costs money. I ask before each one.
- `[ASK]` means the step needs a decision or approval from you.
- `[YOU]` means only you can do it.
- A step is ticked only after its check passes. If a check fails, we fix the cause before moving on.

**How the agent handles one request**

```text
request
  -> 1. code fetches the brief and all usable records      (get_brief, get_performance)
  -> 2. Claude reads the request and lists its rules       (each with an exact quote)
  -> 3. code checks the quotes
  -> 4. Claude checks creative conditions, if there are any (inspect_creative)
  -> 5. code removes failing ads and splits the budget
  -> 6. Claude explains comparisons and creative ideas
  -> 7. code checks the whole plan and writes the trace and the CSV row
```

---

## Rules we follow throughout

1. Facts come from the data. Nothing is invented or guessed. If the sources do not settle something, we stop and ask.
2. Claude never does the arithmetic and never sees records published after `as_of`.
3. The code contains no answers for specific case IDs. Every rule must work for any case.
4. The 37 worked plans are used to test the agent. They are never shown to the agent during the scored run.
5. `output.csv` is never edited by hand. If a row is wrong, we fix the code and rerun.
6. Files in `dataset/` are never changed.
7. The API key never appears in code, logs, traces or reports.
8. `log.txt` gets one entry for every user turn.
9. Commits and pushes happen only when you ask.

## Decisions already made

| Topic | Decision |
|---|---|
| Blank spending cap | No placement limit. The budget and any ad-level cap still apply |
| Brief | Code always fetches it using `campaign_id` |
| Performance | Code finds the records, hides future ones and calculates everything |
| Model | `claude-opus-5-5` |
| Creative checks | Describe each media file once, then check each case's conditions against the actual images |
| Unclear creative condition | The ad stays unfunded after a second look |
| Audio | Transcribe the 28 videos once with a tool that runs locally |
| Special rules | Claude extracts them with an exact quote. Code verifies and applies them. Anything that does not fit is flagged |
| Evaluator | Code checks plus a Claude review of all 500 cases. Its costs are reported separately |
| Creative edits | Only when the request asks and specific evidence supports it |
| Edit that was already tested | Add a "keep" entry only if the test was fair, isolated one change and met the secondary limit |
| API budget | Pause at $90 in total (raised from $5 to $15 to $30 to $90). Going higher needs approval in advance, with an estimate |
| Declined requests | Another Claude model may answer. The usage report then shows each model separately |
| Request and brief disagree | The request wins. The brief fills in anything the request does not say |
| Exact cost tie | The placement's creative rule decides. If a tie remains, choose the ad further inside the secondary limit and flag the case. This fallback is our judgement |
| Transcription | `whisper.cpp` with the `large-v3-turbo` model, installed at step 7.10 |

---

## Phase 1. Set up the project

- [x] **1.1 Create a virtual environment.** [ASK]
  Do: create `.venv` in the project root with the installed Python 3.15.
  Result: an isolated place for packages.
  Check: `.venv/bin/python --version` prints the version, and git does not list `.venv`.
- [x] **1.2 Install the Claude SDK.** [ASK]
  Do: install the `anthropic` package in `.venv`.
  Result: the package is available.
  Check: importing it prints a version. If it does not support Python 3.15, we choose another Python version together.
- [x] **1.3 Record dependencies.**
  Do: create `code/requirements.txt` with exact versions.
  Result: anyone can install the same packages.
  Check: installing from this file into a second, empty environment works.
- [x] **1.4 Create the folder structure.**
  Do: create `code/agent/` for the agent, `code/prompts/` for prompts and `code/tests/` for tests.
  Result: each part has a clear place.
  Check: `python3 code/main.py --help` runs.
- [x] **1.5 Create one settings file.**
  Do: put paths, model name, prices and limits in `code/agent/config.py`.
  Result: no repeated values across the code.
  Check: the dataset path can be changed with `--dataset`.
- [x] **1.6 Load the API key safely.**
  Do: read `ANTHROPIC_API_KEY` from the environment or `.env`.
  Result: the code can use the key without printing it.
  Check: the program says only "key found" or "key missing".
- [x] **1.7 Add a template for settings.**
  Do: create `code/.env.example` with an empty `ANTHROPIC_API_KEY=` line.
  Result: reviewers know which setting they need.
  Check: the file contains no real key.
- [x] **1.8 Set the spending limit.**
  Do: store the agreed limit in the settings, and count all recorded spending against it.
  Result: the code stops before going over it. A higher limit needs your approval first.
  Check: a test with a tiny limit and no real API call stops as expected.
- [x] **1.9 Record dataset fingerprints.**
  Do: save a checksum of every file in `dataset/`.
  Result: we can prove the inputs did not change.
  Check: a second run gives identical checksums.

## Phase 2. Read the data

- [x] **2.1 Load the requests.**
  Do: read both request CSV files.
  Result: 500 scored and 37 sample requests.
  Check: the counts match and every `case_id` is unique.
- [x] **2.2 Open the databases as read-only.**
  Do: write one function that opens each SQLite file in read-only mode.
  Result: safe access to all eight databases.
  Check: an attempted write fails.
- [x] **2.3 Build the lookups.**
  Do: link request to scopes, scopes to deliveries, and deliveries to their reports.
  Result: fast access to one case's records.
  Check: every scored request has at least one scope.
- [x] **2.4 Read media paths correctly.**
  Do: split carousel paths on new lines and keep the card order.
  Result: a list of files for each ad.
  Check: all 88 files exist, and 8 ads have no media.
- [x] **2.5 Write the cutoff filter.**
  Do: hide records with `reported_on` after `as_of`. For caps, also require `effective_on` on or before `as_of`.
  Result: one filter used everywhere.
  Check: a test finds no future record in any of the 537 cases.
- [x] **2.6 Keep a list of hidden records.**
  Do: save each hidden record's ID and the reason in the trace only.
  Result: the evaluator can see what was left out.
  Check: these records never appear in text sent to Claude.

## Phase 3. Tool: get the brief

- [x] **3.1 Index the briefs.**
  Do: read the campaign ID from each file in `campaign_briefs/`.
  Result: a lookup from `campaign_id` to brief.
  Check: 30 briefs are found, each with a different ID.
- [x] **3.2 Write `get_brief`.**
  Do: return the brief text and file name for a campaign.
  Result: the first agent tool.
  Check: it works for all 537 requests.
- [x] **3.3 Handle a missing brief.**
  Do: return a clear error for an unknown campaign.
  Result: no silent failure.
  Check: a test with a fake ID gives the error.
- [x] **3.4 Handle conflicts between requests and briefs.**
  Do: use the request's version, and record each conflict in the trace. Compare the outcome definitions and dates too.
  Result: one clear rule for conflicts.
  Check: the 24 known goal conflicts use the request's goal, for example case_54 and case_59.

## Phase 4. Tool: get performance

- [x] **4.1 List the deliveries for a case.**
  Do: return one row per delivery with its ad, scope, eligibility and spend.
  Result: the base table for a decision.
  Check: case_49 shows four rows, two of them not eligible.
- [x] **4.2 Choose the right outcome report.**
  Do: pick the latest valid report by the cutoff. Ignore operational dashboard exports and planning decks when a signed report exists.
  Result: one trusted count per delivery.
  Check: case_323 uses the signed revised count of 13 for `ad_01`, not the dashboard's 27.
- [x] **4.3 Review how report types are recognised.**
  Do: list every different `measurement_definition` wording and how the code classifies it.
  Result: a reviewed table with no unclassified wording.
  Found: step reports also contain planning-deck credits, dashboard placeholders and incomplete days. These are labelled, so they are never used as trusted numbers.
  Check: the count of "unknown" wordings is zero, or each is discussed.
- [x] **4.4 Choose the right secondary report.**
  Do: pick the latest valid report for the client's secondary metric.
  Result: a numerator and a denominator per delivery.
  Check: case_189 shows `ad_140` as pending, not its older number.
- [x] **4.5 Keep zero, pending and missing apart.**
  Do: give each value a status: `confirmed`, `pending`, `unavailable` or `partial_window`.
  Result: a blank is never treated as zero.
  Check: of the 20 "whether to revise" cases, 10 show a settled zero and 10 show pending.
- [x] **4.6 Calculate the primary metric.**
  Do: calculate cost per outcome, net value or confirmed outcomes, depending on the objective.
  Result: the number used for ranking.
  Check: values match the worked plans.
- [x] **4.7 Calculate the secondary metric.**
  Do: divide the counts and compare with the limit using unrounded numbers. A result exactly at the limit passes.
  Result: pass, fail or unknown for each delivery.
  Check: tests cover below, exactly at and above the limit, for both `<=` and `>=`.
- [x] **4.8 Add the full path to the result.**
  Do: include impressions, clicks, the middle step and the final outcome.
  Result: the agent can explain why a clicked ad may lose.
  Check: case_49 matches the numbers we reviewed together.
- [x] **4.9 Attach the caps.**
  Do: add the scope cap and the ad cap in force at the cutoff.
  Result: the room available for each ad.
  Check: a cap that starts after the cutoff is not used.
- [x] **4.10 Mark peer ads.**
  Do: label ads from other companies and make them impossible to fund.
  Result: peer ads are used for ideas only.
  Check: no peer ad can reach the allocation step.
- [x] **4.11 Include extra safety metrics.**
  Do: return other secondary metrics that the request mentions.
  Result: requests with two checks are handled.
  Check: case_429 and case_382 return both checks.
- [x] **4.12 Attach record IDs.**
  Do: store the source record ID next to every number.
  Result: every number can be cited.
  Check: no number in the output lacks an ID.
- [x] **4.13 Compare with the worked plans.**
  Do: compare our metrics with `decision_metrics_json` for the 37 samples.
  Result: a list of differences.
  Check: the list is empty, or every difference is explained.

## Phase 5. Split the budget

- [x] **5.1 Write the standard method.**
  Do: keep eligible ads that pass, rank them by the objective and fund them in order up to each cap.
  Result: a working allocator.
  Check: 37 of 37 sample allocations match.
- [x] **5.2 Define the rule form.**
  Do: create a fixed format for special rules: type, ads, amounts, dates, source and exact quote.
  Result: Claude and the code share one language.
  Check: an invalid rule is rejected.
- [x] **5.3 Add the minimum-outcomes rule.**
  Do: require the stated number of confirmed outcomes before funding.
  Result: unproven ads stay out.
  Check: tests cover one below, exactly at and one above the minimum.
- [x] **5.4 Add the shared-cap rule.**
  Do: limit the combined spend of the named ads, using the version in force.
  Result: two ads can share one cap.
  Check: case_82 gives $72, $38 and $15 unallocated.
- [x] **5.5 Add the whole-block rule.**
  Do: buy a full block or nothing, and estimate whole outcomes by rounding down.
  Result: no partial blocks.
  Check: case_63 funds `ad_28` with $131 and leaves $14.
- [x] **5.6 Add the full-budget reservation rule.**
  Do: choose the option with the highest profit after incentives, or none if no option is profitable.
  Result: at most one reservation.
  Check: a test covers a profitable and an unprofitable example.
- [x] **5.7 Add the signed-value rule.**
  Do: use each product's own signed value per unit.
  Result: products with different values are compared fairly.
  Check: case_59 funds `ad_101`, with $46.65 net profit.
- [x] **5.8 Add the fixed-options rule.**
  Do: compare the stated packages, including valid combinations.
  Result: booking packages are handled.
  Check: case_293 and case_442 match our hand calculation.
- [x] **5.9 Add creative pass or fail as an input.**
  Do: remove ads that failed, or stayed unclear in, a creative check before ranking.
  Result: creative rules can change the allocation.
  Check: a test shows the cheaper ad losing when it fails.
- [x] **5.10 Allow an empty plan.**
  Do: return no allocation when nothing qualifies.
  Result: the money stays unallocated.
  Check: an example with no passing ad leaves the full budget.
- [x] **5.11 Handle exact ties.**
  Do: apply the approved tie rule to any tie left after the creative checks.
  Result: a written tie rule.
  Check: the same input always gives the same output, and every use of the fallback is flagged.
- [x] **5.12 Add final safety checks.**
  Do: verify that amounts add up to the budget, stay within all caps and use eligible ads only.
  Result: an impossible plan cannot be written.
  Check: tests with broken plans are rejected.

## Phase 6. Connect to Claude and record everything

- [x] **6.1 Write one function for all Claude calls.**
  Do: send every request through it, using the official SDK and the approved model.
  Result: one place for settings, errors and logging.
  Check: no other file calls the API directly.
- [x] **6.2 Record token usage.**
  Do: save input, output, cache-write and cache-read tokens from each response.
  Result: exact usage for the cost report.
  Check: a test with a fake response adds up correctly.
- [x] **6.3 Calculate cost.**
  Do: multiply tokens by the published prices, with cached tokens priced separately.
  Result: the cost of each call, case and run.
  Check: one example matches a hand calculation.
- [x] **6.4 Write the trace file.**
  Do: save `traces/<case_id>.json` while the case runs: evidence, rules, checks, calculations, model calls and final plan.
  Result: a complete record for the evaluator.
  Check: the final plan in the trace equals the CSV row.
  Status: the trace file is built and keeps the row it is given unchanged. A test compares the trace with the CSV row: they are equal.
- [x] **6.5 Keep images out of the trace.**
  Do: save the file path, timestamp and checksum instead of the image data.
  Result: small, readable traces.
  Check: each recorded image can be found or extracted again.
- [x] **6.6 Handle failed and declined calls.**
  Do: retry temporary errors, mark the case as failed if they continue, and let another Claude model answer a declined request.
  Result: no silent gaps.
  Check: tests with fake errors give a clear status, and the trace names the model that answered.
- [x] **6.7 Make a first real call.** [PAID] [ASK]
  Do: send one very short message.
  Result: proof that the key, model and usage recording work.
  Check: tokens and cost are saved, and the key appears in no file.
  Found: the call used 221 input and 9 output tokens and cost $0.0011. The key is only in `.env`.

## Phase 7. Prepare the creatives

- [x] **7.1 Extract video frames.**
  Do: use ffmpeg to take about two frames per second and store each timestamp.
  Result: still images for the 28 videos.
  Check: the timestamps match the Starbucks video we reviewed.
- [x] **7.2 Select only what viewers saw.**
  Do: use the playback window recorded for that delivery.
  Result: frames from the served part only.
  Check: `ad_192` gives 0 to 3.9 seconds, and `ad_193` gives 0 to 10.005 seconds.
  Found: some segments cover only the first seconds of a full video. They count as the played part only if the test record says so, or if they cover the whole file.
- [x] **7.3 Apply image crops.**
  Do: create the cropped image when a signed note requires one.
  Result: the agent sees the approved version.
  Check: the "top 76%" crop has the correct height.
- [x] **7.4 Write the creative-check prompt.**
  Do: ask for `met`, `not met` or `unclear` per condition, with a timestamp, image detail or exact line of copy. Leave out costs and results.
  Result: a prompt and a fixed answer format.
  Check: an answer without a cited detail is rejected.
- [x] **7.5 Run the small trial.** [PAID] [ASK]
  Do: send the case_588 (Nike image) and case_249 (Starbucks video) creatives to Claude.
  Result: real answers and a real cost.
  Check: case_588 selects `ad_218`, and case_249 selects `ad_192`.
- [x] **7.6 Repeat the trial.** [PAID] [ASK]
  Do: run the same two cases again.
  Result: evidence on whether the answers are stable.
  Check: both runs agree, or we improve the prompt.
  Found: all 8 answers were correct and both runs agreed. The 8 calls cost $0.14.
- [x] **7.7 Write the description prompt.**
  Do: ask for people, objects, background, opening scene, on-screen text, headline, offer and call to action.
  Result: a fixed format for creative tags.
  Check: every tag has a place for its evidence.
- [x] **7.8 Describe three files.** [PAID] [ASK]
  Do: try one image, one carousel and one video.
  Result: sample descriptions and a cost estimate for all files.
  Check: we compare each description with the real file.
  Found: all three descriptions match the files, with two small guesses that the improved prompt now forbids. The 3 calls cost $0.13.
- [x] **7.9 Describe all files.** [PAID] [ASK]
  Do: describe every file that the ads use, once, and skip byte-identical copies.
  Result: a reusable library of creative descriptions.
  Check: every file has a description, and we review ten by eye.
  Found: 75 descriptions cost $3.53 with normal calls. Ten were compared with the real files, and all matched. They are saved in `.work/descriptions`. Decide in the packaging phase whether to include them in `code.zip`, so that others do not have to pay for them again.
- [x] **7.10 Install the transcription tool.** [ASK]
  Do: install `whisper.cpp` and download its model (about 1.6 GB).
  Result: a working local tool.
  Check: it installs and runs on this computer.
- [x] **7.11 Transcribe three videos.**
  Do: run the tool on three videos, including one with clear speech if there is one.
  Result: sample transcripts with timestamps.
  Check: you listen to them and confirm the words.
  Found: the user listened to three videos and confirmed the words, including one real Hershey's line that the strict filter had dropped.
- [x] **7.12 Transcribe all 28 videos.**
  Do: save the words and timestamps, or "no speech found".
  Result: audio added to the creative tags.
  Check: 28 results exist. Uncertain words are marked and never quoted as fact.
  Found: 17 videos have speech, 11 have none that passed the checks. The tool invents sentences when it hears only music, so each video is transcribed twice and checked.

## Phase 8. Read the request

- [x] **8.1 Write the request-reading prompt.**
  Do: ask Claude for the rules, creative conditions, comparison needs and creative ideas requested, each with an exact quote.
  Result: a prompt and a fixed answer format.
  Check: the format covers all six special rules.
- [x] **8.2 Include the signed notes.**
  Do: add the notes in force from `ad_limits.reason` to the input, with their record IDs.
  Result: Claude sees every rule that applies.
  Check: notes that are not yet in force are left out.
- [x] **8.3 Protect against instructions inside the data.**
  Do: label notes, ad copy and image text as data, not instructions.
  Result: text in an ad cannot change how the agent behaves.
  Check: a test ad containing a fake instruction is ignored.
  Found: in the paid trial, Claude ignored a fake instruction twice and reported it.
- [x] **8.4 Verify every quote.**
  Do: check in code that each quote appears word for word in its source.
  Result: invented rules are rejected.
  Check: a test with a false quote fails.
- [x] **8.5 Verify the numbers and dates.**
  Do: check that the rule's amounts, ad IDs and dates appear in the quoted source.
  Result: misread values are caught.
  Check: a test with a changed amount fails.
- [x] **8.6 Retry once, then flag.**
  Do: send the error back to Claude once. If it fails again, flag the case.
  Result: no guessed rules.
  Check: flagged cases appear in a list.
- [x] **8.7 Try it on ten requests.** [PAID] [ASK]
  Do: use one request from each main type.
  Result: extracted rules and an average cost.
  Check: we compare each result with the request text.
  Found: all rules in 15 requests were read correctly. 22 readings cost $0.33, or about 1.5 cents each. The answer format had to be simplified, because the API refuses large forms.
- [x] **8.8 Review rules that do not fit.**
  Do: list requests with a rule outside the six types.
  Result: a decision to extend the form or handle them another way.
  Check: no known rule type is left without handling.
  Status: two requests (case_642 and case_643) ask for the worst case of an unfinished audit. The form now covers this. A rule that fits nowhere is listed as unhandled, and its case is flagged.

## Phase 9. Check creatives for each case

- [x] **9.1 Write `inspect_creative`.**
  Do: gather the served images, caption, button and conditions, then call the prompt from 7.4.
  Result: the third agent tool.
  Check: it handles an image, a carousel, a video and a text-only ad.
- [x] **9.2 Look twice when money depends on it.**
  Do: run the check a second time if it decides which ad is funded.
  Result: two independent answers.
  Check: a disagreement or `unclear` leaves the ad unfunded and is recorded.
  Found: code decides this exactly. It looks again only if the opposite answer would change the budget.
- [x] **9.3 Reuse identical checks.**
  Do: reuse a result when the ad, served window and conditions are all the same.
  Result: lower cost.
  Check: a different window always triggers a new check.
- [x] **9.4 Test cases we have already studied.** [PAID] [ASK]
  Do: run case_75, case_78, case_103, case_216, case_394 and case_588.
  Result: creative decisions with cited details.
  Check: case_75 selects `ad_54`, case_78 `ad_219`, case_103 `ad_55`, case_394 `ad_193` and case_588 `ad_218`. We review case_216 by eye.
  Found: all five expected ads are selected. case_216 selects `ad_195`, which the video confirms. Decided by the user: words in the artwork are enough when a condition asks for information, but not when it asks for a visible object or a working screen.

## Phase 10. Comparisons and tests

- [x] **10.1 Write `get_comparison`.**
  Do: return the arms, deliveries, counts and design notes of a finished test.
  Result: the fourth agent tool.
  Check: it finds a test in 96 scored cases.
- [x] **10.2 Find what really changed.**
  Do: compare caption, button, media and playback window between the arms in code.
  Result: a factual list of differences.
  Check: the counts match our earlier review of the two-arm tests.
- [x] **10.3 Write the fairness prompt.**
  Do: ask whether the results are final, assignment was clean and batches can be combined, with quotes from the notes.
  Result: a fairness judgement with evidence.
  Check: it invents no sample-size threshold.
  Found: Claude does not see the results, and it never mentioned sample size in the trial.
- [x] **10.4 Combine batches in code.**
  Do: add raw counts first, then divide. Combine only when the test is judged fair.
  Result: correct combined results.
  Check: case_412 gives $4.58, and case_161 gives a 10.46% return rate.
  Found: in the four unfair tests, the last batch is recorded in a separate placement that is not approved. Code never adds it, whatever Claude answers.
- [x] **10.5 Test fairness on the 14 split tests.** [PAID] [ASK]
  Do: run the fairness check on all 14.
  Result: a decision for each.
  Check: 9 can be combined, 4 cannot and 1 is pending.
  Found: all 14 are correct, and so are four simple tests. One judgement costs less than 1 cent.
- [x] **10.6 Write delivery breakdowns.**
  Do: compare the same ad across places, devices and operating systems.
  Result: evidence on where to invest.
  Check: when several things differ, the text names the whole combination.
- [x] **10.7 Write the test-cost calculator.**
  Do: calculate both arms plus fees, and compare with the money left after the rollout.
  Result: cost, money available and whether it fits.
  Check: case_50 fits with $1 to spare, and case_88 is $33 short.
- [x] **10.8 Write the test-date calculator.**
  Do: add delivery days and review days, with the start date as day zero.
  Result: the date when results are ready.
  Check: case_50 gives January 31.
- [x] **10.9 Decide when to propose a test.**
  Do: propose one only if the request calls for it and its condition is met.
  Result: no padding.
  Check: the 10 settled-zero cases get a proposal, and the 10 pending ones do not.
- [x] **10.10 Check peer benchmarks.**
  Do: compare goal, audience, measured action and measurement window before using a peer's numbers. First check that the delivery named in the request really belongs to the peer.
  Result: unfair benchmarks are rejected with a reason. Peer ads are never funded.
  Check: of the 19 peer requests, 9 match the client's measured action and window, 8 do not, and 2 (case_190 and case_193) name one of the client's own deliveries.
  Found: 38 more requests ask about an older report of the client. All 38 cover an earlier period, so none can be used.

## Phase 11. Write the explanation

- [x] **11.1 Write the plan-writing prompt.**
  Do: give Claude the final numbers, allocation and checks, and ask for comparisons, creative recommendations, evidence notes and the rationale.
  Result: one prompt for the text parts.
  Check: the prompt says that numbers cannot be changed.
- [x] **11.2 Apply the creative-edit rule.**
  Do: allow "keep", "edit" or "make" only when the request asks and a specific detail supports it.
  Result: an empty list in all other cases.
  Check: the same 7 of 37 samples receive a recommendation.
  Status: the rule is in the code and tested. Finish this step when the samples have been run (13.3).
- [x] **11.3 Apply the already-tested rule.**
  Do: add "keep" only if the test was fair, isolated one change and met the limit.
  Result: the agreed rule is in the code.
  Check: tests cover a passing, an unfair and a pending example.
- [x] **11.4 Build the evidence list in code.**
  Do: cite the case, scopes, outcome reports and secondary reports used, plus limits, tests and video segments when they matter.
  Result: complete citations.
  Check: every cited ID exists, belongs to the case and was available by the cutoff.
- [x] **11.5 Check numbers in the text.**
  Do: compare every number in the text with the calculated values.
  Result: no invented figures.
  Check: a test with a wrong number is rejected.
  Found: the 37 official rationales pass this check. Eight of them contain a small sum, so Claude may give a formula, and code repeats it.
- [x] **11.6 Keep the rationale short.**
  Do: cover the goal, budget, secondary limit and what would change the plan.
  Result: a brief text similar in length to the samples.
  Check: we review ten examples.
  Status: code refuses texts of more than 75 words. Ten examples were written on 2026-12-13, and five of them again after the prompt was improved. Measured: about 8 cents per case for the whole chain. The user approved the style on 2026-12-13. The last two prompt changes (one test at most, calculations) have not been run yet.

## Phase 12. Put the agent together

- [x] **12.1 Connect all steps for one case.**
  Do: run the seven steps shown at the top of this plan.
  Result: `python3 code/main.py --case case_01` works.
  Check: it produces a plan and a trace.
- [x] **12.2 Write the CSV writer.**
  Do: write the 8 columns in order, with UTF-8, LF line endings and compact JSON.
  Result: a valid file.
  Check: the file can be read back with no changes.
- [x] **12.3 Write the format checker.**
  Do: check the header, row count, case IDs, JSON and required fields.
  Result: errors are found before submission.
  Check: it accepts `sample_output.csv` and rejects broken copies.
- [x] **12.4 Run several cases at once.**
  Do: process cases in parallel within the API rate limits.
  Result: a shorter run.
  Check: the results keep the order of the request file.
- [x] **12.5 Continue after an interruption.**
  Do: resume unfinished cases under the same run ID and keep all recorded usage.
  Result: a crash does not lose work or hide cost.
  Check: stop a test run and resume it.
- [x] **12.6 Make one command do everything.**
  Do: `python3 code/main.py` prepares missing creative descriptions, runs all cases and writes `output.csv`.
  Result: the command the README promises.
  Check: it works from a clean copy of the project.
  Status: checked with a stand-in for Claude, without cost: 500 scored and 37 sample requests, a real Ctrl-C with resume, and a clean copy. The first full run with Claude is 13.1.
  Note: if a request cannot be read reliably, nothing is funded and the case is listed for review.

## Phase 13. Test on the 37 samples

- [x] **13.1 Run the samples.** [PAID] [ASK]
  Do: run the full agent on all 37.
  Result: 37 plans, traces and a cost per case.
  Check: no case fails.
  Result on 2026-12-13: 37 of 37 finished, $2.81, about 7.6 cents per case.
- [x] **13.2 Compare the allocations.**
  Do: compare with the worked plans.
  Result: a match count.
  Check: the target is 37 of 37.
  First run: 36 of 37. In case_04 a question about costs was read as a rule about the creative. The prompt is corrected; the rerun is 13.5.
- [x] **13.3 Compare metrics, tests and recommendations.**
  Do: compare values, and check which plans contain a comparison or a recommendation.
  Result: a list of differences.
  Check: each difference is fixed or explained.
  First run: metrics 37 of 37, tests 37 of 37, ideas 35 of 37. case_10 and case_17 received an idea that nobody asked for. The prompt is corrected; the rerun is 13.5.
  Also found: three images had no description, which would have affected 30 scored cases. The library now describes them.
- [x] **13.4 Compare the text by eye.**
  Do: read ten plans next to the worked plans.
  Result: notes on style and missing points.
  Check: you are happy with the quality.
- [x] **13.5 Fix the causes and rerun.** [PAID] [ASK]
  Do: change general rules or prompts, never single cases.
  Result: an improved agent.
  Check: no earlier match is lost.
  Result on 2026-12-13: 37 of 37 for budgets, metrics, kinds of tests and ideas. Cost $2.12, about 5.5 cents per case.

- [x] **13.6 Choose how to lower the cost.** [ASK]
  Do: use the measured cost per case to compare prompt caching, the half-price Batch API and lower effort settings.
  Result: a cost estimate for each option.
  Check: the chosen option gives the same decisions on the samples.
  Decision on 2026-12-13: keep the current settings. Caching is already on and saved about 28% in the second sample run.

## Phase 14. Build the evaluator

- [x] **14.1 Write independent calculations.**
  Do: recalculate metrics and limits without importing the agent's calculation code.
  Result: a true second opinion.
  Check: a search shows no import from the agent's calculation files.
  Result: the recalculated metrics agree with the 37 official plans and with the agent's numbers for all 500 scored cases.
- [x] **14.2 Add evidence checks.**
  Do: check that the right brief and scopes were used, and that each record was available by the cutoff.
  Result: the first part of each verdict.
  Check: a plan citing a future record fails.
- [x] **14.3 Add reasoning checks in code.**
  Do: check metrics, combined batches, test cost and test dates.
  Result: the second part of each verdict.
  Check: a plan with a wrong metric fails.
- [x] **14.4 Add decision checks.**
  Do: check the objective, eligibility, budget, caps and secondary limit.
  Result: the third part of each verdict.
  Check: plans that break each rule fail.
- [x] **14.5 Write the reviewer prompt.**
  Do: ask Claude, in a fresh conversation, whether claims match the images, tests, request and numbers. Each problem needs a quote.
  Result: a review of what code cannot judge.
  Check: the prompt does not tell Claude that the plan is correct.
- [x] **14.6 Define the verdict.**
  Do: give `PASS` or `FAIL`, with the reason and the step concerned.
  Result: one clear verdict per case.
  Check: any failed code check always gives `FAIL`.
- [x] **14.7 Test it on the worked plans.** [PAID] [ASK]
  Do: run it on the 37 official plans.
  Result: 37 verdicts.
  Check: they pass. If one fails, we examine our check first.
  First run on 2026-12-13: 32 of 37. Two complaints misread the plan, and three were about details that the official texts leave out. Second run after the correction: 35 of 37. case_06 leaves out the comparison that the request asks for. In case_33 the reviewer reads one unclear sentence strictly. We keep these rules, because weaker ones could miss real errors.
- [x] **14.8 Test it on broken plans.** [PAID] [ASK]
  Do: break good plans on purpose: over the cap, future record, wrong metric, unfair test credited, false image claim.
  Result: a catch rate for each kind of error.
  Check: every code-checkable error is caught, and missed meaning errors lead to prompt changes.
  First run on 2026-12-13: 10 of 10 errors of meaning caught by Claude. The unit tests cover the errors that code can see. Second run: again 10 of 10.
- [x] **14.9 Estimate the price for 500 cases.**
  Do: use the measured cost per case.
  Result: a cost estimate for the full review.
  Measured: 3.8 cents per review and 2.8 cents per second look, so about $21 for 500 cases. The limit must be raised for it.
  Check: it fits the limit set in 1.8.

## Phase 15. Trial on scored requests

- [x] **15.1 Choose about 30 varied cases.**
  Do: take cases from every request type, plus unusual ones.
  Result: a saved list.
  Check: all 14 repeated request types are included.
  Status: two separate sets of 30 in `.work/trials.json`, chosen from cases we have not looked at. They cover every repeated opening or wording that at least 10 requests share.
- [x] **15.2 Run the agent and evaluator on them.** [PAID] [ASK]
  Do: run both programs.
  Result: plans, traces, verdicts and cost.
  Check: there are no crashes or format errors.
  Result on 2026-12-13: 30 plans, no crashes or format errors, 28 PASS and 2 FAIL, $2.50. case_236 and case_388 held money because the creative check asked the ad to prove an approval. The instruction is corrected. Rerun of the six trial cases with creative conditions: 6 PASS, so all 30 pass now. The user agreed with ten hard decisions.
- [x] **15.3 Review the hard cases together.** [ASK]
  Do: read the request, evidence and plan for at least ten cases.
  Result: a list of problems.
  Check: you agree with the decisions.
- [x] **15.4 Fix the causes.**
  Do: improve rules, prompts or code in a general way.
  Result: a better agent.
  Check: all earlier tests still pass.
- [x] **15.5 Repeat on 30 new cases.** [PAID] [ASK]
  Do: use cases we have not looked at yet.
  Result: an honest measure of quality.
  Check: there are no new kinds of error. If there are, go back to 15.4.
  Result on 2026-12-13: all 30 budgets right, 27 PASS and 3 FAIL, $3.23. New kinds of error in the text: a skipped review time (case_426), a gap between sample frames taken for a real gap (case_536), and an invented difference between two pictures (case_454). All three are corrected. Recheck of 14 cases: all budgets right and the three errors gone, but case_454 had the placeholder "x" as its test finding, and three plans left out fits_deadline. Code now refuses both; after a rerun of these four, all 14 pass with the same budgets. A last check was added: a test that the client asks about must be listed, also if it is too late (case_426).
  Last run of the 37 samples with the final instructions: budgets, metrics, comparisons and ideas agree with the official plans in 37 of 37, $1.79.

## Phase 16. Final scored run

- [x] **16.1 Freeze the solution.**
  Do: stop changing code and prompts, and record their checksums.
  Result: a fixed version.
  Check: all tests pass.
- [x] **16.2 Confirm the cost and time.** [ASK]
  Do: estimate both from the trials.
  Result: your approval for the full run.
  Check: the estimate is below the limit.
- [x] **16.3 Run all 500 requests.** [PAID] [ASK]
  Do: start from an empty cache, so that the creative descriptions are part of the recorded cost.
  Result: `output.csv`, 500 traces and usage data.
  Check: every case is complete.
- [x] **16.4 Check the output file.**
  Do: run the format checker.
  Result: a report with no errors.
  Check: 500 rows match the 500 request IDs.
- [x] **16.5 Confirm the inputs did not change.**
  Do: compare the `dataset/` checksums with step 1.9.
  Result: proof that the inputs are intact.
  Check: all checksums match.
  Result of the first full run on 2026-12-13 (run-20261213-040504-142): 500 plans in 20 minutes, $26.64, correct format, inputs and frozen files unchanged, no error found by the code checks.

## Phase 17. Evaluate and report

- [x] **17.1 Evaluate all 500 cases.** [PAID] [ASK]
  Do: run the evaluator on the final traces.
  Result: 500 verdicts.
  Check: every case has exactly one.
- [x] **17.2 Study the failures.**
  Do: group them by cause.
  Result: a decision to fix the agent or accept a known limitation.
  Check: nothing is fixed by editing `output.csv`.
  Found before the review: 7 of 20 requests with a "placement review" hold all money, because the creative check took the short name of an ad for a strict visual rule. Also case_435: two looks disagreed. Both causes are corrected in the code; a corrected run needs approval.
  Corrected run on 2026-12-13 (run-20261213-042840-795): stopped at the approved $8 with 495 of 500 plans, $7.55. 7 of the 8 held plans now fund the matching ad. Still wrong: case_595 (ads in two regions were not compared) and case_71 (identical captions made the check looser). Both are corrected in `agent/inspection.py`; 41 cases need new calls, about $5.50. `output.csv` is still from the first run.
  Final corrected run (run-20261213-044029-319) on 2026-12-13: 500 of 500, $4.71 plus $0.56 for the test of three cases. Budgets differ from the first run in 8 cases, all expected. Four plans still hold all money (429, 470, 513, 639), each for a reason stated in the request. Phase 16 checks repeated: format, dataset and code checksums (`.work/frozen3.sha256`) correct. Next: 17.1 on this run.
  Review of this run on 2026-12-13 (17.1): 488 pass, 12 fail, $13.49. Findings of 17.2, checked against the records:
  - False alarms: case_323 (the count 13 was signed on 2026-01-28, after the 23 of 2026-01-26) and case_578 (the spoken line exists, confirmed by a second transcription).
  - Judgement about the rule wording: case_171 and case_581. The short name in the rule matches the caption of one of the two ads. The reviewer reads it as a rule about the video. We keep our reading.
  - Text errors caused by our code: case_58 (pending batches called not addable), case_86 (credit for one detail of a changed video), case_131 (brand of the peer ad not given to Claude). Corrected in `agent/findings.py`; 39 plans need new texts.
  - Text weaknesses of single plans, known limitations: case_109, case_200, case_264, case_383, case_552.
  Submitted run on 2026-12-13 (run-20261213-045419-172): 39 texts rewritten for $2.49, no budget or metric changed. Review: 490 pass, 10 fail, $1.81. Cases 58, 86 and 131 pass now. New fail case_176 is a false alarm: the quoted line is spoken at 13.5 s, and the reviewer sees only pictures.
- [x] **17.3 Rerun if needed.** [PAID] [ASK]
  Do: if the agent changes, repeat Phase 16 and step 17.1 in full.
  Result: the CSV, traces and reports all come from the same run.
  Check: the run ID is the same in all of them.
- [x] **17.4 Write `evaluation/evaluation.md`.**
  Do: generate it from the verdicts, including real failures.
  Result: one verdict per case with its reason.
  Check: it lists 500 cases.
- [x] **17.5 Write `evaluation/usage_report.md`.**
  Do: generate provider, models, calls, tokens, averages and costs from recorded usage.
  Result: the required report, with separate lines for creative descriptions and the evaluator.
  Check: the totals equal the sum of the recorded calls.

## Phase 18. Prepare the submission files

- [x] **18.1 Write `code/README.md`.**
  Do: explain setup (including ffmpeg), the one run command, how comparisons are used, how the evaluator works, the costs, and why results can vary between runs.
  Result: a guide for reviewers.
  Check: it covers every item that SUBMISSION.md asks for.
- [x] **18.2 Copy the solution to a clean folder.**
  Do: put the contents of `code/` and the scored traces in `submission-stage/`. Leave out the dataset, `.venv`, caches, `output.csv` and `.env`.
  Result: only the needed files.
  Check: we review the file list.
- [x] **18.3 Scan for secrets and personal data.**
  Do: search every staged file for the API key, email addresses and personal folder paths.
  Result: a clean folder.
  Check: the scan finds nothing.
- [x] **18.4 Create `code.zip`.**
  Do: use the command in SUBMISSION.md.
  Result: the first upload file.
  Check: `evaluation/evaluation.md` and `evaluation/usage_report.md` are at the right paths.
  Result on 2026-12-13: 666 files, 6.2 MB, no key or personal data found. The ZIP also holds the 28 video transcripts and 71 creative descriptions, because the tests and cheap single runs need them. All 223 tests pass from the ZIP in an empty folder.
- [x] **18.5 Test the ZIP in an empty folder.** [PAID] [ASK]
  Do: extract it, install the dependencies, add the dataset and run two cases.
  Result: proof that others can run it.
  Check: both cases finish.
  Result on 2026-12-13: case_36 and case_71 finished from the ZIP with the same budgets and metrics as `output.csv`, $0.32.
- [x] **18.6 Complete `log.txt`.**
  Do: check that every turn is logged, and note any gaps.
  Result: a complete development log.
  Check: every entry has the four required sections and no placeholders.
  Result on 2026-12-13: 71 entries, all complete. The packaging session must add its own entries before step 18.12.
- [x] **18.7 Save a readable copy of the session.** [YOU] (optional)
  Do: run `/export` in this session.
  Result: a readable transcript.
  Check: the file opens.
- [x] **18.8 Close this session.** [YOU]
  Do: exit, then open a new Claude Code session for the packaging.
  Result: the complete session file is written to disk.
  Check: the file's modified time stops changing.
- [x] **18.9 Copy the session files.**
  Do: copy every session used for this project, with its associated files, to `agent-trace/claude-code/`.
  Result: staged copies. The originals stay untouched.
  Check: all sessions are included.
  Result on 2026-12-13: one closed session (303d83aa), its 13 associated files and the readable export. The copies are identical to the originals. The packaging session is not included, because it cannot export itself completely.
- [x] **18.10 Review and redact the copies.** [ASK]
  Do: search for keys, email addresses and other personal data, and redact them in the copies only.
  Result: safe files.
  Check: a second scan is clean, and the redactions are recorded in `log.txt`.
- [x] **18.11 Create `agent-trace.zip`.**
  Do: use the commands in agent_trace_instructions.md.
  Result: the inner archive.
  Check: its contents are listed and the integrity test passes.
- [x] **18.12 Create `chat_transcript.zip`.**
  Do: add `log.txt` and `agent-trace.zip` at the top level.
  Result: the third upload file.
  Check: it contains exactly those two entries.

## Phase 19. Submit

- [ ] **19.1 Check the live requirements.** [YOU]
  Do: open the challenge page and check the upload slots, file formats and deadline.
  Result: confirmed requirements.
  Check: our three files match them.
- [x] **19.2 Choose how to upload.** [ASK]
  Do: choose between uploading in the browser and using the HackerRank MCP connection.
  Result: a chosen method.
  Check: you confirm it.
- [x] **19.3 Upload the three files.** [YOU]
  Do: upload `code.zip`, `output.csv` and `chat_transcript.zip`.
  Result: a submission.
  Check: the page shows the right file in each slot.
- [ ] **19.4 Prepare for the AI interview.**
  Do: practise explaining the design, two difficult cases, the evaluator and the known limitations.
  Result: you can explain every part in your own words.
  Check: a practice round of questions.

---

## About the expected results in this plan

- The **37 worked plans** are the only official answers we have.
- Expected results for scored cases, such as case_82 or case_588, come from **our own analysis** of the data. If the agent disagrees with one, we check both sides.
- A `PASS` from our evaluator means the plan survived our checks. It does not guarantee HackerRank's score.
