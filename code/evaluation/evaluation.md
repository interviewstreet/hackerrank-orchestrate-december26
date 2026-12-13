# Evaluation

500 of 500 scored cases pass. None fail.

The evaluator reads the SQLite files with its own queries and does not import the agent. It recomputes every metric and the budget split, then compares them with `output.csv` and the case trace in `code/traces/`. These checks use no model. A model judge then grades the explanations.

| Dimension | Cases passing | What is checked |
| --- | --- | --- |
| Evidence | 500/500 | The brief was read. Every cited source exists, belongs to the case and was published by `as_of`. Funded results are cited. |
| Reasoning | 500/500 | Spend, outcomes, primary and secondary values match the records. Completed tests report the real differences. Proposed tests change one thing and have a decision rule. Test cost and dates add up. The explanation names each funded ad and amount, and its stated counts, costs and limit match the reports. |
| Decision | 500/500 | Only eligible client placements are funded, inside budget and every cap, with a settled pass on the secondary limit. The split matches an independent value ranking. |

Output contract: header, 500 unique case IDs and all JSON cells are valid.

## Do the checks catch mistakes?

Each row damages answers that pass and counts how many the evaluator then rejects.

| Planted mistake | Caught |
| --- | --- |
| allocation above budget | 40/40 |
| allocation to another case's scope | 40/40 |
| wrong secondary rate | 40/40 |
| inflated outcome count | 40/40 |
| evidence from after the cutoff | 40/40 |
| made-up source | 40/40 |
| funded limit check not cited | 40/40 |
| false button difference | 40/40 |
| wrong test affordability | 20/20 |
| explanation with a wrong outcome count | 40/40 |
| explanation with a wrong limit | 40/40 |
| explanation that names another ad | 40/40 |

## Model comparison

### Reading the request

Two models read every request on their own. A third reads the ones they split on. The last column compares each model with the pattern reader, which was written by hand from the request wording. It is a reference and not ground truth.

| Model | Requests read | Chose the intent that was used | Same as the pattern reader |
| --- | --- | --- | --- |
| gemini-3.5-flash-lite | 500 | 472/500 (94.4%) | 472/500 (94.4%) |
| gemini-3.1-flash-lite | 500 | 484/500 (96.8%) | 484/500 (96.8%) |
| gemini-3.6-flash (referee) | 33 | 29/33 (87.9%) | 29/33 (87.9%) |

The two readers split on 33 of 500 requests. The intent used differs from the pattern reader in 0.
In 9 cases the models read past a signed condition, and code enforced it: case_426 (priced_test), case_433 (priced_test), case_451 (placement_cue), case_452 (placement_cue), case_456 (placement_handoff), case_612 (placement_handoff), case_625 (placement_handoff), case_638 (address_check), case_639 (address_check).
A needed fact was missing from every reading and filled by pattern in 27 cases. The first choice could not run in 0.

### Viewing the creative

124 of 124 placement checks used models that viewed the served image or clip. An ad can get money only if the models and the creative facts written from frame-by-frame viewing in development agree. They agreed in 117/124 (94.4%). When the two agreed on no ad, the written facts decided.

| Model | Checks viewed | Matched the written facts |
| --- | --- | --- |
| gemini-3.5-flash-lite | 124 | 114/124 (91.9%) |
| gemini-3.1-flash-lite | 124 | 109/124 (87.9%) |
| gemini-3-flash-preview (referee) | 13 | 9/13 (69.2%) |
| gemini-3.6-flash (referee) | 4 | 1/4 (25.0%) |

### Writing the creative ideas

142 cases need a new idea. A model wrote 136/142 (95.8%). In the rest (case_72, case_233, case_331, case_494, case_599, case_601) no try passed every check, so a line already in the ad stands in.

Across every run, the code checks refused 60 ideas and a second model sent back 47. These checks catch invented offers and ideas that miss the request. They cannot tell whether an idea will work. Only the proposed test can.

## Second opinion

A model picks and orders the ads for every case without seeing the plan. Code applies the same caps to its choice. Agreement supports a plan and does not prove it.

| Result | Cases |
| --- | --- |
| same plan | 446/500 (89.2%) |
| same ads, other amounts | 10/500 (2.0%) |
| other ads | 44/500 (8.8%) |

Cases marked for a person: case_52, case_54, case_63, case_135, case_153, case_156, case_182, case_191, case_197, case_225, case_245, case_247, case_256, case_258, case_261, case_265, case_266, case_307, case_308, case_311, case_337, case_353, case_392, case_397, case_440, case_470, case_471, case_477, case_488, case_518, case_520, case_526, case_529, case_537, case_539, case_575, case_586, case_595, case_598, case_631, case_632, case_635, case_639, case_642.

**Why the AI does not have the last word.** We tried two versions on the 37 sample requests, where HackerRank's own budget split is known.

| Version | Same split as HackerRank |
| --- | --- |
| The AI picks the ads and sets the dollar amounts | 3 of 37 |
| The AI picks and orders the ads, code applies the caps (used) | 36 of 37 |
| The agent's own plan | 37 of 37 |

In the first version 20 of 37 plans also broke a cap or funded an ad past its limit. In the second, the one miss was a tie: the AI chose the same ads in another order. The second prompt was written after seeing the first one fail on these same samples, so 36 of 37 is likely a little flattering.

**The 44 cases where it chose other ads.** The coding agent that built this system read all 44 against the records during development. It found no case where the second plan was better. No independent person has reviewed them.

| What the AI did | Cases |
| --- | --- |
| Refused or skipped an eligible second market that has its own cap | 15 |
| Ranked complete bookings by cost per result, where the request asks for the larger whole-block projection or the higher net value | 13 |
| Misjudged a simple comparison, such as calling 7.26% above an 8% limit or 10 results below a minimum of 8 | 9 |
| Passed over a qualifying ad because another one was cheaper, with money still open | 2 |
| Missed a special rule: a mixed-up test group, an unreadable wrapper, an address conflict (2), a worst-case rate | 5 |

**What it is good for.** It narrows 500 plans to 44 for a person to read. It would also show a fault in our rules that the evaluator shares, because it does not use them. It uses the same rebuilt metrics as the agent, so it cannot notice a wrong count. The attack test does not cover this step. A planted instruction could sway the opinion, but not the plan.

## Model judge

`judge.py` asks a model to grade each explanation from 0 to 2 against the client's question and a fact sheet built from the plan columns. Graded by gemini-3.1-flash-lite, which did not choose the wording.

| Measure | Average | Full marks | Zero |
| --- | --- | --- | --- |
| Answers the question | 1.97 of 2 | 490/500 (98.0%) | 4 |
| Supported by the facts | 1.97 of 2 | 489/500 (97.8%) | 6 |
| Clear to a client | 1.99 of 2 | 495/500 (99.0%) | 0 |

**Can the judge be trusted?** Damaged explanations were hidden among the real ones. The judge was not told.

| Planted damage | Marked down on answers or support |
| --- | --- |
| wrong ad | 15/17 |
| wrong case | 22/22 |
| wrong number | 9/11 |

17 real explanations lost a point on answers or support. The judge's grades are advice. They do not change the PASS or FAIL verdicts, which come from recomputed records. The lowest:

| Case | Answers | Supported | Judge's reason |
| --- | --- | --- | --- |
| case_490 | 0 | 0 | The explanation incorrectly allocates rollout funds, ignores specific spend caps, and fails to correctly calculate test costs. |
| case_544 | 0 | 0 | Incorrectly claims $150 is available before the cutoff, contradicting the provided facts. |
| case_116 | 1 | 1 | Fails to acknowledge that the budget is fully funded and no funds remain for further investment. |
| case_245 | 2 | 0 | Explanation cites figures ($10.50, $0.75) not supported by the facts and the provided math is incorrect. |
| case_352 | 1 | 1 | It fails to specify what would justify switching arms as requested. |
| case_372 | 2 | 0 | Incorrectly states 'only California desktop web is approved'; facts do not support this restriction. |
| case_389 | 0 | 2 | The explanation recommends ad_54 despite ad_55 having a lower cost per attended qualifying demo. |
| case_460 | 2 | 0 | Incorrectly attributed financial statistics from ad_123 to ad_124. |
| case_536 | 0 | 2 | It fails to separate the A/B result from the effect of the single element change. |
| case_570 | 2 | 0 | The explanation invents specific constraints regarding 'caption-only' and 'no attached image/video' not found in the facts. |
| case_171 | 1 | 2 | It fails to answer whether retailer availability should appear before the festive montage. |
| case_359 | 1 | 2 | The explanation failed to count the paid, fulfilled Soundgear Clips orders that customers kept through the return window. |
| case_377 | 2 | 1 | The explanation incorrectly claims Dunkin' has a 14-day duration, which is not stated in the provided facts. |
| case_415 | 2 | 1 | Comparison error: explanation claims ad_166 performed better than itself. |
| case_456 | 1 | 2 | Did not answer how much of the observed lift the team can use. |
| case_494 | 1 | 2 | It fails to answer which client spend makes sense for net fulfilled featured Apple units. |
| case_572 | 2 | 1 | The explanation references a 'high-level benefit' which is not defined or mentioned in the facts. |

**Follow-up on the marked-down cases.** The coding agent went through all 17 on 2026-12-13. No person has reviewed them.

- An earlier grading marked many explanations down because the creative idea was only in the plan columns. That was a fair point, so the idea is now the last line of the explanation.
- Most of the rest question a correct statement. In case_389 the cheaper ad misses the 75% floor. In case_490 the test costs 2 × $28 = $56 against $41 left. In case_570 the caption-only rule is in the signed note.
- Two points are partly fair and were left as they are. Case_352 gives the switching rule only in `comparisons_json`. Case_494 uses a line already in the ad, because no model idea passed the checks, so its link to the other brand is weak.

**Judging was tried more than once.** The first version, with `gemini-3-flash-preview`, gave full marks to 191 of 210. It saw only the metrics, so it marked down answers for ideas, tests and records it had not been shown. The fact sheet now holds the other columns of the row, and the prompt says so. A trial of `gemma-4-31b-it` on 20 cases agreed with the new setup but hit the free-tier limit. The table above is the final version on all 500. The judge is a small model, and the planted mistakes it missed show that a full mark is not proof.

## What this does not prove

- Vision models decide whether a creative meets a placement requirement. Timestamps and descriptions come from `agent/library/creative_facts.json`, written by the coding agent after viewing the media. No person has checked either.
- When an ad is skipped because it does not show what a placement requires, the evaluator accepts the traced creative check. Those cases name the skipped ad in the Decision column.
- Gemini chooses which sentences of the rules draft stay in the explanation. The record checks cover their facts. Whether a dropped sentence would have helped the client is left to the model judge.
- The usefulness of creative ideas is not scored here.

## Verdicts

| Case | Verdict | Request type | Evidence | Reasoning | Decision |
| --- | --- | --- | --- | --- | --- |
| case_36 | PASS | signed_unit_value | brief read, 7 sources cited, none after 2026-12-16 | 2 ad results recomputed | funded ad_09 $125, $0 open; ad_09 3.61% <= 6%; value order inside every cap reproduces the split |
| case_37 | PASS | planning_deck | brief read, 13 sources cited, none after 2026-10-15 | 3 ad results recomputed | funded ad_98 $65; ad_98 $35, $30 open; ad_98 7.91%, ad_98 6.25% <= 10%; value order inside every cap reproduces the split |
| case_38 | PASS | general | brief read, 9 sources cited, none after 2026-12-20 | 2 ad results recomputed | funded ad_67 $145, $0 open; ad_67 8% <= 8%; value order inside every cap reproduces the split |
| case_41 | PASS | single_edit_claim | brief read, 10 sources cited, none after 2026-12-12 | 2 ad results recomputed, 1 analyzed test checked | funded ad_147 $135, $0 open; ad_147 6.86% <= 8%; value order inside every cap reproduces the split |
| case_43 | PASS | minimum_outcomes | brief read, 7 sources cited, none after 2026-03-24 | 2 ad results recomputed | funded ad_41 $160, $0 open; ad_41 7.14% <= 10%; value order inside every cap reproduces the split |
| case_44 | PASS | signed_unit_value | brief read, 7 sources cited, none after 2026-12-16 | 2 ad results recomputed | funded ad_50 $125, $0 open; ad_50 4.29% <= 8%; value order inside every cap reproduces the split |
| case_46 | PASS | past_reference | brief read, 12 sources cited, none after 2026-04-11 | 2 ad results recomputed | funded ad_58 $135, $0 open; ad_58 10.42% <= 12%; value order inside every cap reproduces the split |
| case_47 | PASS | single_edit_claim | brief read, 10 sources cited, none after 2026-04-10 | 2 ad results recomputed, 1 analyzed test checked | funded ad_162 $135, $0 open; ad_162 10.75% <= 12%; value order inside every cap reproduces the split |
| case_48 | PASS | single_edit_claim | brief read, 10 sources cited, none after 2026-01-16 | 2 ad results recomputed, 1 analyzed test checked | funded ad_160 $130, $0 open; ad_160 19.2% <= 20%; value order inside every cap reproduces the split |
| case_49 | PASS | breakdown | brief read, 12 sources cited, none after 2026-05-22 | 2 ad results recomputed | funded ad_72 $150, $0 open; ad_72 7.59% <= 10%; value order inside every cap reproduces the split |
| case_50 | PASS | priced_test | brief read, 13 sources cited, none after 2026-01-27 | 3 ad results recomputed, 1 proposed test checked | funded ad_01 $47; ad_05 $68, $51 open; ad_01 8.33%, ad_05 8.89% <= 12%; value order inside every cap reproduces the split |
| case_52 | PASS | assignment_audit | brief read, 14 sources cited, none after 2026-05-22 | 2 ad results recomputed, 1 analyzed test checked, 1 proposed test checked | funded ad_71 $150, $0 open; ad_71 9.17% <= 10%; value order inside every cap reproduces the split |
| case_54 | PASS | fixed_block | brief read, 11 sources cited, none after 2026-03-26 | 2 ad results recomputed | funded ad_41 $150, $10 open; ad_41 7.63% <= 10%; recomputed the best complete booking |
| case_55 | PASS | launch_review | brief read, 12 sources cited, none after 2026-08-19 | 2 ad results recomputed, 1 proposed test checked | funded ad_47 $60, $60 open; ad_47 5.31% <= 8%; value order inside every cap reproduces the split |
| case_57 | PASS | past_reference | brief read, 12 sources cited, none after 2026-03-15 | 2 ad results recomputed | funded ad_28 $145, $0 open; ad_28 6.67% <= 10%; value order inside every cap reproduces the split |
| case_58 | PASS | assignment_audit | brief read, 13 sources cited, none after 2026-08-28 | 2 ad results recomputed, 1 analyzed test checked | funded ad_131 $120, $0 open; ad_131 8.89% <= 10%; value order inside every cap reproduces the split |
| case_59 | PASS | fixed_block | brief read, 11 sources cited, none after 2026-07-24 | 2 ad results recomputed | funded ad_101 $135, $0 open; ad_101 6.19% <= 8%; recomputed the best complete booking |
| case_60 | PASS | general | brief read, 10 sources cited, none after 2026-05-23 | 2 ad results recomputed | funded ad_71 $150, $0 open; ad_71 8% <= 10%; value order inside every cap reproduces the split |
| case_61 | PASS | placement_cue | brief read, 10 sources cited, none after 2026-09-17 | 2 ad results recomputed, 1 proposed test checked | funded ad_64 $140, $0 open; ad_64 2.27% <= 5%; ad_63 skipped, it does not show what the placement requires |
| case_62 | PASS | current_capacity | brief read, 11 sources cited, none after 2026-10-07 | 2 ad results recomputed | funded ad_136 $62, $63 open; ad_136 10.34% <= 12%; value order inside every cap reproduces the split |
| case_63 | PASS | fixed_block | brief read, 11 sources cited, none after 2026-03-13 | 2 ad results recomputed | funded ad_28 $131, $14 open; ad_28 7.69% <= 10%; recomputed the best complete booking |
| case_64 | PASS | placement_cue | brief read, 10 sources cited, none after 2026-08-27 | 2 ad results recomputed, 1 proposed test checked | funded ad_132 $120, $0 open; ad_132 6.35% <= 10%; ad_131 skipped, it does not show what the placement requires |
| case_65 | PASS | reported_discrepancy | brief read, 11 sources cited, none after 2026-04-09 | 2 ad results recomputed | funded ad_58 $135, $0 open; ad_58 9.38% <= 12%; value order inside every cap reproduces the split |
| case_67 | PASS | reported_discrepancy | brief read, 12 sources cited, none after 2026-06-19 | 2 ad results recomputed | funded ad_124 $155, $0 open; ad_124 6.32% <= 8%; value order inside every cap reproduces the split |
| case_68 | PASS | peer_reference | brief read, 14 sources cited, none after 2026-09-27 | 2 ad results recomputed, 1 proposed test checked | funded ad_92 $125, $0 open; ad_92 6.25% <= 10%; value order inside every cap reproduces the split |
| case_70 | PASS | minimum_outcomes | brief read, 7 sources cited, none after 2026-09-23 | 2 ad results recomputed | funded ad_92 $125, $0 open; ad_92 7.89% <= 10%; value order inside every cap reproduces the split |
| case_71 | PASS | placement_handoff | brief read, 20 sources cited, none after 2026-07-16 | 2 ad results recomputed, 1 analyzed test checked, 1 proposed test checked | funded ad_200 $150, $0 open; ad_200 6.67% <= 10%; ad_201 skipped, it does not show what the placement requires |
| case_72 | PASS | peer_reference | brief read, 14 sources cited, none after 2026-11-21 | 2 ad results recomputed, 1 proposed test checked | funded ad_85 $120, $0 open; ad_85 6.25% <= 10%; value order inside every cap reproduces the split |
| case_73 | PASS | past_reference | brief read, 12 sources cited, none after 2026-10-10 | 2 ad results recomputed | funded ad_135 $125, $0 open; ad_135 10% <= 12%; value order inside every cap reproduces the split |
| case_74 | PASS | minimum_outcomes | brief read, 7 sources cited, none after 2026-05-05 | 2 ad results recomputed | funded ad_127 $160, $0 open; ad_127 7.27% <= 10%; value order inside every cap reproduces the split |
| case_75 | PASS | placement_handoff | brief read, 13 sources cited, none after 2026-01-15 | 2 ad results recomputed, 1 proposed test checked | funded ad_54 $130, $0 open; ad_54 17.74% <= 20%; ad_55 skipped, it does not show what the placement requires |
| case_76 | PASS | audited_share | brief read, 9 sources cited, none after 2026-12-11 | 2 ad results recomputed | funded ad_23 $135, $0 open; ad_23 88.18% >= 88%; value order inside every cap reproduces the split |
| case_77 | PASS | single_edit_claim | brief read, 11 sources cited, none after 2026-08-22 | 2 ad results recomputed, 1 analyzed test checked, 1 proposed test checked | funded ad_158 $120, $0 open; ad_158 7.14% <= 8%; value order inside every cap reproduces the split |
| case_78 | PASS | placement_handoff | brief read, 14 sources cited, none after 2026-09-25 | 2 ad results recomputed, 1 analyzed test checked, 1 proposed test checked | funded ad_219 $125, $0 open; ad_219 7.02% <= 10%; ad_218 skipped, it does not show what the placement requires |
| case_80 | PASS | single_edit_claim | brief read, 11 sources cited, none after 2026-10-24 | 2 ad results recomputed, 1 analyzed test checked, 1 proposed test checked | funded ad_178 $140, $0 open; ad_178 0.95% <= 2%; value order inside every cap reproduces the split |
| case_81 | PASS | minimum_outcomes | brief read, 7 sources cited, none after 2026-06-17 | 2 ad results recomputed | funded ad_123 $155, $0 open; ad_123 5.56% <= 8%; value order inside every cap reproduces the split |
| case_82 | PASS | shared_cap | brief read, 12 sources cited, none after 2026-10-06 | 2 ad results recomputed, 1 proposed test checked | funded ad_135 $72; ad_136 $38, $15 open; ad_135 9.09%, ad_136 10.47% <= 12%; value order inside every cap reproduces the split |
| case_83 | PASS | launch_review | brief read, 11 sources cited, none after 2026-04-22 | 2 ad results recomputed | funded ad_76 $77, $78 open; ad_76 15.93% <= 18%; value order inside every cap reproduces the split |
| case_85 | PASS | ab_review | brief read, 11 sources cited, none after 2026-10-17 | 2 ad results recomputed, 1 analyzed test checked | funded ad_97 $130, $0 open; ad_97 9.47% <= 10%; value order inside every cap reproduces the split |
| case_86 | PASS | placement_handoff | brief read, 20 sources cited, none after 2026-05-07 | 2 ad results recomputed, 1 analyzed test checked, 1 proposed test checked | funded ad_208 $160, $0 open; ad_208 6.52% <= 10%; ad_209 skipped, it does not show what the placement requires |
| case_87 | PASS | minimum_outcomes | brief read, 8 sources cited, none after 2026-06-02 | 2 ad results recomputed | funded ad_12 $65, $65 open; ad_12 7.84% <= 10%; value order inside every cap reproduces the split |
| case_88 | PASS | priced_test | brief read, 13 sources cited, none after 2026-01-27 | 3 ad results recomputed, 1 proposed test checked | funded ad_01 $81; ad_05 $68, $17 open; ad_01 8.33%, ad_05 8.89% <= 12%; value order inside every cap reproduces the split |
| case_89 | PASS | ab_review | brief read, 11 sources cited, none after 2026-05-16 | 2 ad results recomputed, 1 analyzed test checked | funded ad_33 $150, $0 open; ad_33 8.74% <= 10%; value order inside every cap reproduces the split |
| case_90 | PASS | breakdown | brief read, 13 sources cited, none after 2026-12-19 | 2 ad results recomputed | funded ad_09 $125, $0 open; ad_09 3.28% <= 6%; value order inside every cap reproduces the split |
| case_91 | PASS | priced_test | brief read, 13 sources cited, none after 2026-04-07 | 3 ad results recomputed, 1 proposed test checked | funded ad_58 $83; ad_61 $64, $27 open; ad_58 9.43%, ad_61 10% <= 12%; value order inside every cap reproduces the split |
| case_93 | PASS | placement_handoff | brief read, 14 sources cited, none after 2026-11-06 | 2 ad results recomputed, 1 analyzed test checked, 1 proposed test checked | funded ad_214 $155, $0 open; ad_214 4.76% <= 8%; ad_215 skipped, it does not show what the placement requires |
| case_94 | PASS | breakdown | brief read, 12 sources cited, none after 2026-05-22 | 2 ad results recomputed | funded ad_71 $150, $0 open; ad_71 7.84% <= 10%; value order inside every cap reproduces the split |
| case_99 | PASS | past_reference | brief read, 13 sources cited, none after 2026-12-20 | 2 ad results recomputed | funded ad_67 $145, $0 open; ad_67 4.44% <= 8%; value order inside every cap reproduces the split |
| case_100 | PASS | draft_question | brief read, 15 sources cited, none after 2026-05-05 | 3 ad results recomputed, 1 proposed test checked | funded ad_127 $95; ad_128 $65, $0 open; ad_127 7.98%, ad_128 7.62% <= 10%; value order inside every cap reproduces the split |
| case_101 | PASS | placement_handoff | brief read, 13 sources cited, none after 2026-07-24 | 2 ad results recomputed, 1 proposed test checked | funded ad_102 $135, $0 open; ad_102 5.88% <= 8%; ad_101 skipped, it does not show what the placement requires |
| case_102 | PASS | minimum_outcomes | brief read, 7 sources cited, none after 2026-06-02 | 2 ad results recomputed | funded ad_13 $130, $0 open; ad_13 7.38% <= 10%; value order inside every cap reproduces the split |
| case_103 | PASS | placement_handoff | brief read, 13 sources cited, none after 2026-01-15 | 2 ad results recomputed | funded ad_55 $108, $22 open; ad_55 16.98% <= 20%; ad_54 skipped, it does not show what the placement requires |
| case_106 | PASS | peer_reference | brief read, 14 sources cited, none after 2026-07-18 | 2 ad results recomputed, 1 proposed test checked | funded ad_117 $150, $0 open; ad_117 8.33% <= 10%; value order inside every cap reproduces the split |
| case_107 | PASS | assignment_audit | brief read, 14 sources cited, none after 2026-03-27 | 2 ad results recomputed, 1 analyzed test checked | funded ad_156 $160, $0 open; ad_156 8.55% <= 10%; value order inside every cap reproduces the split |
| case_109 | PASS | launch_review | brief read, 12 sources cited, none after 2026-04-07 | 2 ad results recomputed, 1 proposed test checked | funded ad_61 $67, $68 open; ad_61 10.11% <= 12%; value order inside every cap reproduces the split |
| case_111 | PASS | general | brief read, 9 sources cited, none after 2026-11-15 | 2 ad results recomputed | funded ad_140 $130, $0 open; ad_140 10% <= 12%; value order inside every cap reproduces the split |
| case_112 | PASS | single_edit_claim | brief read, 11 sources cited, none after 2026-11-20 | 2 ad results recomputed, 1 analyzed test checked, 1 proposed test checked | funded ad_172 $120, $0 open; ad_172 8.85% <= 10%; value order inside every cap reproduces the split |
| case_113 | PASS | priced_test | brief read, 13 sources cited, none after 2026-04-07 | 3 ad results recomputed, 1 proposed test checked | funded ad_58 $45; ad_61 $64, $65 open; ad_58 9.43%, ad_61 10% <= 12%; value order inside every cap reproduces the split |
| case_114 | PASS | minimum_outcomes | brief read, 7 sources cited, none after 2026-07-01 | 2 ad results recomputed | funded ad_81 $160, $0 open; ad_81 7.89% <= 10%; value order inside every cap reproduces the split |
| case_115 | PASS | current_capacity | brief read, 11 sources cited, none after 2026-12-17 | 2 ad results recomputed | funded ad_09 $125, $0 open; ad_09 1.96% <= 6%; value order inside every cap reproduces the split |
| case_116 | PASS | general | brief read, 10 sources cited, none after 2026-05-23 | 2 ad results recomputed | funded ad_72 $150, $0 open; ad_72 10% <= 10%; value order inside every cap reproduces the split |
| case_117 | PASS | breakdown | brief read, 15 sources cited, none after 2026-12-12 | 4 ad results recomputed | funded ad_21 $135, $0 open; ad_21 4.92% <= 8%; value order inside every cap reproduces the split |
| case_118 | PASS | minimum_outcomes | brief read, 8 sources cited, none after 2026-11-04 | 2 ad results recomputed | funded ad_38 $77, $78 open; ad_38 5.49% <= 8%; value order inside every cap reproduces the split |
| case_119 | PASS | launch_review | brief read, 12 sources cited, none after 2026-01-13 | 2 ad results recomputed, 1 proposed test checked | funded ad_55 $65, $65 open; ad_55 18.06% <= 20%; value order inside every cap reproduces the split |
| case_121 | PASS | priced_test | brief read, 13 sources cited, none after 2026-09-23 | 3 ad results recomputed, 1 proposed test checked | funded ad_92 $52; ad_93 $70, $62 open; ad_92 7.55%, ad_93 8.16% <= 10%; value order inside every cap reproduces the split |
| case_122 | PASS | priced_test | brief read, 13 sources cited, none after 2026-07-22 | 3 ad results recomputed, 1 proposed test checked | funded ad_102 $68; ad_101 $71, $37 open; ad_102 4.17%, ad_101 6.67% <= 8%; value order inside every cap reproduces the split |
| case_123 | PASS | single_edit_claim | brief read, 11 sources cited, none after 2026-07-25 | 2 ad results recomputed, 1 analyzed test checked, 1 proposed test checked | funded ad_176 $135, $0 open; ad_176 7.5% <= 8%; value order inside every cap reproduces the split |
| case_124 | PASS | launch_review | brief read, 12 sources cited, none after 2026-02-04 | 2 ad results recomputed, 1 proposed test checked | funded ad_114 $72, $73 open; ad_114 7.48% <= 10%; value order inside every cap reproduces the split |
| case_126 | PASS | placement_handoff | brief read, 20 sources cited, none after 2026-02-06 | 2 ad results recomputed, 1 analyzed test checked, 1 proposed test checked | funded ad_199 $145, $0 open; ad_199 6.45% <= 10%; ad_198 skipped, it does not show what the placement requires |
| case_127 | PASS | placement_handoff | brief read, 20 sources cited, none after 2026-03-13 | 2 ad results recomputed, 1 analyzed test checked, 1 proposed test checked | funded ad_196 $145, $0 open; ad_196 7.35% <= 10%; ad_197 skipped, it does not show what the placement requires |
| case_128 | PASS | ab_review | brief read, 11 sources cited, none after 2026-12-19 | 2 ad results recomputed, 1 analyzed test checked | funded ad_09 $125, $0 open; ad_09 5.49% <= 6%; value order inside every cap reproduces the split |
| case_129 | PASS | minimum_outcomes | brief read, 8 sources cited, none after 2026-02-18 | 2 ad results recomputed | funded ad_25 $70, $70 open; ad_25 5.83% <= 8%; value order inside every cap reproduces the split |
| case_131 | PASS | peer_reference | brief read, 14 sources cited, none after 2026-12-20 | 2 ad results recomputed, 1 proposed test checked | funded ad_09 $125, $0 open; ad_09 2.7% <= 6%; value order inside every cap reproduces the split |
| case_132 | PASS | placement_cue | brief read, 10 sources cited, none after 2026-12-18 | 2 ad results recomputed, 1 proposed test checked | funded ad_09 $125, $0 open; ad_09 4.17% <= 6%; ad_11 skipped, it does not show what the placement requires |
| case_133 | PASS | past_reference | brief read, 13 sources cited, none after 2026-01-17 | 2 ad results recomputed | funded ad_54 $130, $0 open; ad_54 18.42% <= 20%; value order inside every cap reproduces the split |
| case_134 | PASS | single_edit_claim | brief read, 11 sources cited, none after 2026-12-12 | 2 ad results recomputed, 1 analyzed test checked, 1 proposed test checked | funded ad_148 $135, $0 open; ad_148 6.54% <= 8%; value order inside every cap reproduces the split |
| case_135 | PASS | reported_discrepancy | brief read, 12 sources cited, none after 2026-04-09 | 2 ad results recomputed | funded ad_61 $135, $0 open; ad_61 9.3% <= 12%; value order inside every cap reproduces the split |
| case_138 | PASS | priced_test | brief read, 13 sources cited, none after 2026-12-09 | 3 ad results recomputed, 1 proposed test checked | funded ad_21 $58; ad_23 $77, $46 open; ad_21 5.88%, ad_23 6.25% <= 8%; value order inside every cap reproduces the split |
| case_139 | PASS | minimum_outcomes | brief read, 8 sources cited, none after 2026-03-24 | 2 ad results recomputed | funded ad_42 $80, $80 open; ad_42 7.41% <= 10%; value order inside every cap reproduces the split |
| case_140 | PASS | past_reference | brief read, 13 sources cited, none after 2026-02-08 | 2 ad results recomputed | funded ad_113 $145, $0 open; ad_113 7.32% <= 10%; value order inside every cap reproduces the split |
| case_141 | PASS | general | brief read, 9 sources cited, none after 2026-07-26 | 2 ad results recomputed | funded ad_101 $135, $0 open; ad_101 6% <= 8%; value order inside every cap reproduces the split |
| case_142 | PASS | past_reference | brief read, 12 sources cited, none after 2026-05-09 | 2 ad results recomputed | funded ad_127 $160, $0 open; ad_127 8.11% <= 10%; value order inside every cap reproduces the split |
| case_143 | PASS | shared_cap | brief read, 12 sources cited, none after 2026-02-04 | 2 ad results recomputed, 1 proposed test checked | funded ad_113 $82; ad_114 $63, $0 open; ad_113 7.69%, ad_114 7.45% <= 10%; value order inside every cap reproduces the split |
| case_145 | PASS | fixed_block | brief read, 11 sources cited, none after 2026-09-25 | 2 ad results recomputed | funded ad_92 $125, $0 open; ad_92 7.14% <= 10%; recomputed the best complete booking |
| case_147 | PASS | general | brief read, 9 sources cited, none after 2026-01-17 | 2 ad results recomputed | funded ad_55 $130, $0 open; ad_55 18% <= 20%; value order inside every cap reproduces the split |
| case_148 | PASS | current_capacity | brief read, 11 sources cited, none after 2026-08-20 | 2 ad results recomputed | funded ad_47 $60, $60 open; ad_47 5.73% <= 8%; value order inside every cap reproduces the split |
| case_149 | PASS | minimum_outcomes | brief read, 7 sources cited, none after 2026-08-25 | 2 ad results recomputed | funded ad_131 $120, $0 open; ad_131 7.28% <= 10%; value order inside every cap reproduces the split |
| case_150 | PASS | planning_deck | brief read, 13 sources cited, none after 2026-12-17 | 3 ad results recomputed | funded ad_50 $62; ad_51 $35, $28 open; ad_50 5.88%, ad_51 5.43% <= 8%; value order inside every cap reproduces the split |
| case_151 | PASS | general | brief read, 9 sources cited, none after 2026-06-21 | 2 ad results recomputed | funded ad_124 $155, $0 open; ad_124 6% <= 8%; value order inside every cap reproduces the split |
| case_152 | PASS | past_reference | brief read, 12 sources cited, none after 2026-05-17 | 2 ad results recomputed | funded ad_33 $150, $0 open; ad_33 6.06% <= 10%; value order inside every cap reproduces the split |
| case_153 | PASS | priced_test | brief read, 13 sources cited, none after 2026-01-13 | 3 ad results recomputed, 1 proposed test checked | funded ad_54 $80; ad_55 $73, $43 open; ad_54 17.31%, ad_55 18% <= 20%; value order inside every cap reproduces the split |
| case_155 | PASS | reported_discrepancy | brief read, 11 sources cited, none after 2026-06-19 | 2 ad results recomputed | funded ad_123 $155, $0 open; ad_123 5.74% <= 8%; value order inside every cap reproduces the split |
| case_156 | PASS | planning_deck | brief read, 13 sources cited, none after 2026-12-17 | 3 ad results recomputed | funded ad_09 $62; ad_11 $35, $28 open; ad_09 2.41%, ad_11 3.45% <= 6%; value order inside every cap reproduces the split |
| case_157 | PASS | placement_cue | brief read, 10 sources cited, none after 2026-10-16 | 2 ad results recomputed, 1 proposed test checked | funded ad_98 $130, $0 open; ad_98 7.02% <= 10%; ad_97 skipped, it does not show what the placement requires |
| case_158 | PASS | signed_unit_value | brief read, 7 sources cited, none after 2026-06-17 | 2 ad results recomputed | funded ad_123 $155, $0 open; ad_123 5.13% <= 8%; value order inside every cap reproduces the split |
| case_160 | PASS | peer_reference | brief read, 14 sources cited, none after 2026-12-13 | 2 ad results recomputed, 1 proposed test checked | funded ad_21 $135, $0 open; ad_21 4% <= 8%; value order inside every cap reproduces the split |
| case_161 | PASS | assignment_audit | brief read, 13 sources cited, none after 2026-09-26 | 2 ad results recomputed, 1 analyzed test checked, 1 proposed test checked | funded ad_92 $125, $0 open; ad_92 9.35% <= 10%; value order inside every cap reproduces the split |
| case_162 | PASS | placement_handoff | brief read, 13 sources cited, none after 2026-04-24 | 2 ad results recomputed | funded ad_75 $155, $0 open; ad_75 14% <= 18%; ad_76 skipped, it does not show what the placement requires |
| case_164 | PASS | signed_reconciliation | brief read, 10 sources cited, none after 2026-01-29 | 2 ad results recomputed | funded ad_01 $120, $0 open; ad_01 9.3% <= 12%; value order inside every cap reproduces the split |
| case_165 | PASS | shared_cap | brief read, 12 sources cited, none after 2026-10-06 | 2 ad results recomputed, 1 proposed test checked | funded ad_135 $72; ad_136 $53, $0 open; ad_135 9.09%, ad_136 10.47% <= 12%; value order inside every cap reproduces the split |
| case_166 | PASS | single_edit_claim | brief read, 10 sources cited, none after 2026-02-07 | 2 ad results recomputed, 1 analyzed test checked | funded ad_179 $145, $0 open; ad_179 8.54% <= 10%; value order inside every cap reproduces the split |
| case_168 | PASS | launch_review | brief read, 12 sources cited, none after 2026-03-11 | 2 ad results recomputed, 1 proposed test checked | funded ad_29 $72, $73 open; ad_29 7.55% <= 10%; value order inside every cap reproduces the split |
| case_169 | PASS | breakdown | brief read, 15 sources cited, none after 2026-08-22 | 4 ad results recomputed | funded ad_47 $120, $0 open; ad_47 6.29% <= 8%; value order inside every cap reproduces the split |
| case_170 | PASS | peer_reference | brief read, 14 sources cited, none after 2026-10-25 | 2 ad results recomputed, 1 proposed test checked | funded ad_107 $140, $0 open; ad_107 0% <= 2%; value order inside every cap reproduces the split |
| case_171 | PASS | placement_cue | brief read, 10 sources cited, none after 2026-12-18 | 2 ad results recomputed, 1 proposed test checked | funded ad_68 $145, $0 open; ad_68 6% <= 8%; ad_67 skipped, it does not show what the placement requires |
| case_172 | PASS | launch_review | brief read, 12 sources cited, none after 2026-04-22 | 2 ad results recomputed, 1 proposed test checked | funded ad_76 $77, $78 open; ad_76 15.93% <= 18%; value order inside every cap reproduces the split |
| case_173 | PASS | breakdown | brief read, 13 sources cited, none after 2026-12-19 | 2 ad results recomputed | funded ad_68 $145, $0 open; ad_68 5.38% <= 8%; value order inside every cap reproduces the split |
| case_175 | PASS | breakdown | brief read, 13 sources cited, none after 2026-11-14 | 2 ad results recomputed | funded ad_140 $130, $0 open; ad_140 10% <= 12%; value order inside every cap reproduces the split |
| case_176 | PASS | peer_reference | brief read, 14 sources cited, none after 2026-03-28 | 2 ad results recomputed, 1 proposed test checked | funded ad_41 $160, $0 open; ad_41 7.69% <= 10%; value order inside every cap reproduces the split |
| case_177 | PASS | minimum_outcomes | brief read, 7 sources cited, none after 2026-12-16 | 2 ad results recomputed | funded ad_50 $125, $0 open; ad_50 6.06% <= 8%; value order inside every cap reproduces the split |
| case_178 | PASS | breakdown | brief read, 15 sources cited, none after 2026-08-22 | 4 ad results recomputed | funded ad_46 $120, $0 open; ad_46 4.76% <= 8%; value order inside every cap reproduces the split |
| case_179 | PASS | general | brief read, 9 sources cited, none after 2026-12-20 | 2 ad results recomputed | funded ad_09 $125, $0 open; ad_09 6% <= 6%; value order inside every cap reproduces the split |
| case_180 | PASS | general | brief read, 9 sources cited, none after 2026-12-20 | 2 ad results recomputed | funded ad_50 $125, $0 open; ad_50 8% <= 8%; value order inside every cap reproduces the split |
| case_182 | PASS | priced_test | brief read, 13 sources cited, none after 2026-01-13 | 3 ad results recomputed, 1 proposed test checked | funded ad_54 $60; ad_55 $73, $63 open; ad_54 17.31%, ad_55 18% <= 20%; value order inside every cap reproduces the split |
| case_183 | PASS | breakdown | brief read, 15 sources cited, none after 2026-12-19 | 4 ad results recomputed | funded ad_50 $125, $0 open; ad_50 3.57% <= 8%; value order inside every cap reproduces the split |
| case_184 | PASS | single_edit_claim | brief read, 11 sources cited, none after 2026-04-25 | 2 ad results recomputed, 1 analyzed test checked, 1 proposed test checked | funded ad_169 $155, $0 open; ad_169 17.36% <= 18%; value order inside every cap reproduces the split |
| case_188 | PASS | placement_handoff | brief read, 13 sources cited, none after 2026-05-15 | 2 ad results recomputed | funded ad_34 $118, $32 open; ad_34 7.55% <= 10%; ad_33 skipped, it does not show what the placement requires |
| case_189 | PASS | audited_share | brief read, 9 sources cited, none after 2026-11-13 | 2 ad results recomputed | funded ad_139 $130, $0 open; ad_139 83.33% >= 82%; value order inside every cap reproduces the split |
| case_190 | PASS | peer_reference | brief read, 13 sources cited, none after 2026-07-26 | 2 ad results recomputed, 1 proposed test checked | funded ad_102 $135, $0 open; ad_102 4.35% <= 8%; value order inside every cap reproduces the split |
| case_191 | PASS | current_capacity | brief read, 11 sources cited, none after 2026-07-15 | 2 ad results recomputed | funded ad_118 $75, $75 open; ad_118 4.76% <= 10%; value order inside every cap reproduces the split |
| case_192 | PASS | placement_handoff | brief read, 20 sources cited, none after 2026-07-16 | 2 ad results recomputed, 1 analyzed test checked, 1 proposed test checked | funded ad_201 $150, $0 open; ad_201 6.35% <= 10%; ad_200 skipped, it does not show what the placement requires |
| case_193 | PASS | peer_reference | brief read, 13 sources cited, none after 2026-07-26 | 2 ad results recomputed, 1 proposed test checked | funded ad_102 $135, $0 open; ad_102 4.35% <= 8%; value order inside every cap reproduces the split |
| case_195 | PASS | draft_question | brief read, 14 sources cited, none after 2026-05-05 | 3 ad results recomputed, 1 proposed test checked | funded ad_127 $60; ad_128 $90, $10 open; ad_127 7.98%, ad_128 7.62% <= 10%; value order inside every cap reproduces the split |
| case_196 | PASS | ab_review | brief read, 11 sources cited, none after 2026-07-04 | 2 ad results recomputed, 1 analyzed test checked | funded ad_170 $160, $0 open; ad_170 9.09% <= 10%; value order inside every cap reproduces the split |
| case_197 | PASS | fixed_block | brief read, 11 sources cited, none after 2026-04-24 | 2 ad results recomputed | funded ad_76 $142, $13 open; ad_76 15.31% <= 18%; recomputed the best complete booking |
| case_198 | PASS | past_reference | brief read, 13 sources cited, none after 2026-07-05 | 2 ad results recomputed | funded ad_81 $160, $0 open; ad_81 6.25% <= 10%; value order inside every cap reproduces the split |
| case_199 | PASS | reported_discrepancy | brief read, 12 sources cited, none after 2026-12-18 | 2 ad results recomputed | funded ad_51 $125, $0 open; ad_51 5.33% <= 8%; value order inside every cap reproduces the split |
| case_200 | PASS | ab_review | brief read, 11 sources cited, none after 2026-07-04 | 2 ad results recomputed, 1 analyzed test checked | funded ad_81 $160, $0 open; ad_81 8.85% <= 10%; value order inside every cap reproduces the split |
| case_201 | PASS | planning_deck | brief read, 13 sources cited, none after 2026-03-25 | 3 ad results recomputed | funded ad_41 $80; ad_42 $35, $45 open; ad_41 7.06%, ad_42 7.25% <= 10%; value order inside every cap reproduces the split |
| case_202 | PASS | reported_discrepancy | brief read, 11 sources cited, none after 2026-12-18 | 2 ad results recomputed | funded ad_09 $125, $0 open; ad_09 3.85% <= 6%; value order inside every cap reproduces the split |
| case_205 | PASS | draft_question | brief read, 14 sources cited, none after 2026-09-15 | 3 ad results recomputed, 1 proposed test checked | funded ad_63 $85; ad_64 $55, $0 open; ad_63 2.8%, ad_64 2.65% <= 5%; value order inside every cap reproduces the split |
| case_207 | PASS | shared_cap | brief read, 12 sources cited, none after 2026-08-25 | 2 ad results recomputed, 1 proposed test checked | funded ad_131 $70; ad_132 $35, $15 open; ad_131 8.33%, ad_132 6.94% <= 10%; value order inside every cap reproduces the split |
| case_208 | PASS | breakdown | brief read, 15 sources cited, none after 2026-03-14 | 4 ad results recomputed | funded ad_28 $145, $0 open; ad_28 5.71% <= 10%; value order inside every cap reproduces the split |
| case_209 | PASS | audited_share | brief read, 9 sources cited, none after 2026-01-15 | 2 ad results recomputed | funded ad_55 $130, $0 open; ad_55 82.5% >= 80%; value order inside every cap reproduces the split |
| case_210 | PASS | launch_review | brief read, 11 sources cited, none after 2026-10-06 | 2 ad results recomputed | funded ad_136 $62, $63 open; ad_136 10.47% <= 12%; value order inside every cap reproduces the split |
| case_211 | PASS | breakdown | brief read, 15 sources cited, none after 2026-12-19 | 4 ad results recomputed | funded ad_51 $125, $0 open; ad_51 4.55% <= 8%; value order inside every cap reproduces the split |
| case_212 | PASS | planning_deck | brief read, 13 sources cited, none after 2026-06-18 | 3 ad results recomputed | funded ad_123 $77; ad_124 $35, $43 open; ad_123 6.25%, ad_124 4.55% <= 8%; value order inside every cap reproduces the split |
| case_213 | PASS | breakdown | brief read, 13 sources cited, none after 2026-04-10 | 2 ad results recomputed | funded ad_58 $135, $0 open; ad_58 9.71% <= 12%; value order inside every cap reproduces the split |
| case_214 | PASS | breakdown | brief read, 13 sources cited, none after 2026-11-20 | 2 ad results recomputed | funded ad_86 $120, $0 open; ad_86 7.73% <= 10%; value order inside every cap reproduces the split |
| case_215 | PASS | breakdown | brief read, 13 sources cited, none after 2026-07-04 | 2 ad results recomputed | funded ad_82 $160, $0 open; ad_82 7.55% <= 10%; value order inside every cap reproduces the split |
| case_216 | PASS | placement_handoff | brief read, 20 sources cited, none after 2026-03-26 | 2 ad results recomputed, 1 analyzed test checked, 1 proposed test checked | funded ad_195 $160, $0 open; ad_195 6.56% <= 10%; ad_194 skipped, it does not show what the placement requires |
| case_217 | PASS | past_reference | brief read, 12 sources cited, none after 2026-08-29 | 2 ad results recomputed | funded ad_131 $120, $0 open; ad_131 8.33% <= 10%; value order inside every cap reproduces the split |
| case_218 | PASS | general | brief read, 9 sources cited, none after 2026-07-05 | 2 ad results recomputed | funded ad_81 $160, $0 open; ad_81 10% <= 10%; value order inside every cap reproduces the split |
| case_219 | PASS | assignment_audit | brief read, 13 sources cited, none after 2026-06-05 | 2 ad results recomputed, 1 analyzed test checked, 1 proposed test checked | funded ad_13 $130, $0 open; ad_13 8.73% <= 10%; value order inside every cap reproduces the split |
| case_221 | PASS | shared_cap | brief read, 12 sources cited, none after 2026-11-11 | 2 ad results recomputed, 1 proposed test checked | funded ad_139 $75; ad_140 $40, $15 open; ad_139 9.15%, ad_140 8.93% <= 12%; value order inside every cap reproduces the split |
| case_222 | PASS | ab_review | brief read, 11 sources cited, none after 2026-12-19 | 2 ad results recomputed, 1 analyzed test checked | funded ad_50 $125, $0 open; ad_50 7.14% <= 8%; value order inside every cap reproduces the split |
| case_224 | PASS | draft_question | brief read, 14 sources cited, none after 2026-10-14 | 3 ad results recomputed, 1 proposed test checked | funded ad_97 $45; ad_98 $75, $10 open; ad_97 7.69%, ad_98 6.76% <= 10%; value order inside every cap reproduces the split |
| case_225 | PASS | minimum_outcomes | brief read, 9 sources cited, none after 2026-05-19 | 2 ad results recomputed | funded ad_71 $75, $75 open; ad_71 7.96% <= 10%; value order inside every cap reproduces the split |
| case_226 | PASS | general | brief read, 9 sources cited, none after 2026-04-26 | 2 ad results recomputed | funded ad_76 $155, $0 open; ad_76 16% <= 18%; value order inside every cap reproduces the split |
| case_227 | PASS | minimum_outcomes | brief read, 8 sources cited, none after 2026-06-17 | 2 ad results recomputed | funded ad_124 $77, $78 open; ad_124 5.83% <= 8%; value order inside every cap reproduces the split |
| case_228 | PASS | placement_handoff | brief read, 20 sources cited, none after 2026-02-06 | 2 ad results recomputed, 1 analyzed test checked, 1 proposed test checked | funded ad_198 $145, $0 open; ad_198 7.35% <= 10%; ad_199 skipped, it does not show what the placement requires |
| case_229 | PASS | peer_reference | brief read, 14 sources cited, none after 2026-12-13 | 2 ad results recomputed, 1 proposed test checked | funded ad_21 $135, $0 open; ad_21 4% <= 8%; value order inside every cap reproduces the split |
| case_231 | PASS | general | brief read, 9 sources cited, none after 2026-02-22 | 2 ad results recomputed | funded ad_25 $140, $0 open; ad_25 6% <= 8%; value order inside every cap reproduces the split |
| case_232 | PASS | launch_review | brief read, 11 sources cited, none after 2026-07-22 | 2 ad results recomputed | funded ad_101 $67, $68 open; ad_101 5.94% <= 8%; value order inside every cap reproduces the split |
| case_233 | PASS | priced_test | brief read, 13 sources cited, none after 2026-03-11 | 3 ad results recomputed, 1 proposed test checked | funded ad_28 $96; ad_29 $75, $44 open; ad_28 7.55%, ad_29 7.84% <= 10%; value order inside every cap reproduces the split |
| case_234 | PASS | breakdown | brief read, 15 sources cited, none after 2026-02-07 | 4 ad results recomputed | funded ad_114 $145, $0 open; ad_114 6.67% <= 10%; value order inside every cap reproduces the split |
| case_235 | PASS | launch_review | brief read, 11 sources cited, none after 2026-01-13 | 2 ad results recomputed | funded ad_55 $65, $65 open; ad_55 18.06% <= 20%; value order inside every cap reproduces the split |
| case_236 | PASS | placement_handoff | brief read, 17 sources cited, none after 2026-06-04 | 2 ad results recomputed, 1 proposed test checked | funded ad_13 $105, $25 open; ad_13 7.84% <= 10%; ad_12 skipped, it does not show what the placement requires |
| case_237 | PASS | placement_handoff | brief read, 20 sources cited, none after 2026-12-11 | 2 ad results recomputed | funded ad_23 $135, $0 open; ad_23 4.55% <= 8%; ad_21 skipped, it does not show what the placement requires |
| case_238 | PASS | minimum_outcomes | brief read, 7 sources cited, none after 2026-10-14 | 2 ad results recomputed | funded ad_97 $130, $0 open; ad_97 7.25% <= 10%; value order inside every cap reproduces the split |
| case_240 | PASS | past_reference | brief read, 13 sources cited, none after 2026-10-10 | 2 ad results recomputed | funded ad_135 $125, $0 open; ad_135 10% <= 12%; value order inside every cap reproduces the split |
| case_241 | PASS | placement_handoff | brief read, 14 sources cited, none after 2026-02-20 | 2 ad results recomputed, 1 analyzed test checked, 1 proposed test checked | funded ad_211 $140, $0 open; ad_211 5.56% <= 8%; ad_210 skipped, it does not show what the placement requires |
| case_242 | PASS | placement_cue | brief read, 10 sources cited, none after 2026-10-16 | 2 ad results recomputed, 1 proposed test checked | funded ad_97 $130, $0 open; ad_97 7.41% <= 10%; ad_98 skipped, it does not show what the placement requires |
| case_243 | PASS | general | brief read, 9 sources cited, none after 2026-06-21 | 2 ad results recomputed | funded ad_123 $155, $0 open; ad_123 8% <= 8%; value order inside every cap reproduces the split |
| case_244 | PASS | single_edit_claim | brief read, 11 sources cited, none after 2026-02-21 | 2 ad results recomputed, 1 analyzed test checked, 1 proposed test checked | funded ad_150 $140, $0 open; ad_150 6.84% <= 8%; value order inside every cap reproduces the split |
| case_245 | PASS | fixed_block | brief read, 11 sources cited, none after 2026-05-15 | 2 ad results recomputed | funded ad_33 $150, $0 open; ad_33 7.63% <= 10%; recomputed the best complete booking |
| case_246 | PASS | placement_handoff | brief read, 20 sources cited, none after 2026-10-08 | 2 ad results recomputed, 1 analyzed test checked, 1 proposed test checked | funded ad_206 $125, $0 open; ad_206 8.96% <= 12%; ad_207 skipped, it does not show what the placement requires |
| case_247 | PASS | fixed_block | brief read, 11 sources cited, none after 2026-08-27 | 2 ad results recomputed | funded ad_132 $107, $13 open; ad_132 7.04% <= 10%; recomputed the best complete booking |
| case_249 | PASS | placement_handoff | brief read, 24 sources cited, none after 2026-06-05 | 2 ad results recomputed, 1 analyzed test checked, 1 proposed test checked | funded ad_192 $130, $0 open; ad_192 5.13% <= 10%; ad_193 skipped, it does not show what the placement requires |
| case_250 | PASS | single_edit_claim | brief read, 11 sources cited, none after 2026-01-16 | 2 ad results recomputed, 1 analyzed test checked, 1 proposed test checked | funded ad_161 $130, $0 open; ad_161 19.09% <= 20%; value order inside every cap reproduces the split |
| case_251 | PASS | ab_review | brief read, 11 sources cited, none after 2026-05-08 | 2 ad results recomputed, 1 analyzed test checked | funded ad_183 $160, $0 open; ad_183 8.77% <= 10%; value order inside every cap reproduces the split |
| case_253 | PASS | minimum_outcomes | brief read, 7 sources cited, none after 2026-12-16 | 2 ad results recomputed | funded ad_67 $145, $0 open; ad_67 6.25% <= 8%; value order inside every cap reproduces the split |
| case_254 | PASS | minimum_outcomes | brief read, 8 sources cited, none after 2026-05-05 | 2 ad results recomputed | funded ad_128 $80, $80 open; ad_128 8.11% <= 10%; value order inside every cap reproduces the split |
| case_255 | PASS | breakdown | brief read, 13 sources cited, none after 2026-04-10 | 2 ad results recomputed | funded ad_61 $135, $0 open; ad_61 9.88% <= 12%; value order inside every cap reproduces the split |
| case_256 | PASS | planning_deck | brief read, 13 sources cited, none after 2026-11-18 | 3 ad results recomputed | funded ad_86 $60; ad_86 $35, $25 open; ad_86 7.14%, ad_86 7.41% <= 10%; value order inside every cap reproduces the split |
| case_257 | PASS | placement_cue | brief read, 10 sources cited, none after 2026-09-17 | 2 ad results recomputed, 1 proposed test checked | funded ad_63 $140, $0 open; ad_63 1.67% <= 5%; ad_64 skipped, it does not show what the placement requires |
| case_258 | PASS | planning_deck | brief read, 13 sources cited, none after 2026-10-22 | 3 ad results recomputed | funded ad_108 $70; ad_108 $35, $35 open; ad_108 0%, ad_108 0% <= 2%; value order inside every cap reproduces the split |
| case_260 | PASS | launch_review | brief read, 11 sources cited, none after 2026-08-19 | 2 ad results recomputed | funded ad_47 $60, $60 open; ad_47 5.31% <= 8%; value order inside every cap reproduces the split |
| case_261 | PASS | planning_deck | brief read, 13 sources cited, none after 2026-01-28 | 3 ad results recomputed | funded ad_05 $60; ad_05 $35, $25 open; ad_05 9.38%, ad_05 9.73% <= 12%; value order inside every cap reproduces the split |
| case_263 | PASS | launch_review | brief read, 11 sources cited, none after 2026-04-07 | 2 ad results recomputed | funded ad_61 $67, $68 open; ad_61 10.11% <= 12%; value order inside every cap reproduces the split |
| case_264 | PASS | shared_cap | brief read, 12 sources cited, none after 2026-02-18 | 2 ad results recomputed, 1 proposed test checked | funded ad_24 $80; ad_25 $60, $0 open; ad_24 4.6%, ad_25 5.68% <= 8%; value order inside every cap reproduces the split |
| case_265 | PASS | planning_deck | brief read, 13 sources cited, none after 2026-05-14 | 3 ad results recomputed | funded ad_33 $75; ad_34 $35, $40 open; ad_33 7.55%, ad_34 7.76% <= 10%; value order inside every cap reproduces the split |
| case_266 | PASS | planning_deck | brief read, 13 sources cited, none after 2026-01-14 | 3 ad results recomputed | funded ad_54 $65; ad_55 $35, $30 open; ad_54 17.97%, ad_55 17.71% <= 20%; value order inside every cap reproduces the split |
| case_267 | PASS | placement_cue | brief read, 10 sources cited, none after 2026-08-21 | 2 ad results recomputed, 1 proposed test checked | funded ad_47 $120, $0 open; ad_47 6.12% <= 8%; ad_46 skipped, it does not show what the placement requires |
| case_268 | PASS | placement_handoff | brief read, 20 sources cited, none after 2026-11-13 | 2 ad results recomputed, 1 analyzed test checked, 1 proposed test checked | funded ad_202 $130, $0 open; ad_202 8.2% <= 12%; ad_203 skipped, it does not show what the placement requires |
| case_270 | PASS | breakdown | brief read, 15 sources cited, none after 2026-07-25 | 4 ad results recomputed | funded ad_102 $135, $0 open; ad_102 5.08% <= 8%; value order inside every cap reproduces the split |
| case_272 | PASS | reported_discrepancy | brief read, 12 sources cited, none after 2026-12-18 | 2 ad results recomputed | funded ad_11 $125, $0 open; ad_11 4.17% <= 6%; value order inside every cap reproduces the split |
| case_273 | PASS | past_reference | brief read, 13 sources cited, none after 2026-12-20 | 2 ad results recomputed | funded ad_50 $125, $0 open; ad_50 4.44% <= 8%; value order inside every cap reproduces the split |
| case_274 | PASS | past_reference | brief read, 12 sources cited, none after 2026-01-31 | 2 ad results recomputed | funded ad_01 $120, $0 open; ad_01 9.09% <= 12%; value order inside every cap reproduces the split |
| case_275 | PASS | new_still_brief | brief read, 12 sources cited, none after 2026-04-26 | 2 ad results recomputed, 1 proposed test checked | funded ad_76 $130, $25 open; ad_76 13.64% <= 18%; value order inside every cap reproduces the split |
| case_276 | PASS | placement_cue | brief read, 10 sources cited, none after 2026-08-21 | 2 ad results recomputed, 1 proposed test checked | funded ad_46 $120, $0 open; ad_46 5% <= 8%; ad_47 skipped, it does not show what the placement requires |
| case_277 | PASS | past_reference | brief read, 12 sources cited, none after 2026-11-15 | 2 ad results recomputed | funded ad_139 $130, $0 open; ad_139 10.53% <= 12%; value order inside every cap reproduces the split |
| case_281 | PASS | launch_review | brief read, 12 sources cited, none after 2026-10-06 | 2 ad results recomputed, 1 proposed test checked | funded ad_136 $62, $63 open; ad_136 10.47% <= 12%; value order inside every cap reproduces the split |
| case_282 | PASS | fixed_block | brief read, 11 sources cited, none after 2026-05-15 | 2 ad results recomputed | funded ad_34 $150, $0 open; ad_34 7.25% <= 10%; recomputed the best complete booking |
| case_283 | PASS | peer_reference | brief read, 14 sources cited, none after 2026-03-28 | 2 ad results recomputed, 1 proposed test checked | funded ad_41 $160, $0 open; ad_41 7.69% <= 10%; value order inside every cap reproduces the split |
| case_285 | PASS | past_reference | brief read, 12 sources cited, none after 2026-06-21 | 2 ad results recomputed | funded ad_123 $155, $0 open; ad_123 4.55% <= 8%; value order inside every cap reproduces the split |
| case_287 | PASS | past_reference | brief read, 14 sources cited, none after 2026-05-23 | 2 ad results recomputed | funded ad_72 $150, $0 open; ad_72 7.5% <= 10%; value order inside every cap reproduces the split |
| case_288 | PASS | past_reference | brief read, 13 sources cited, none after 2026-03-15 | 2 ad results recomputed | funded ad_28 $145, $0 open; ad_28 6.67% <= 10%; value order inside every cap reproduces the split |
| case_289 | PASS | breakdown | brief read, 15 sources cited, none after 2026-10-09 | 4 ad results recomputed | funded ad_136 $125, $0 open; ad_136 9.41% <= 12%; value order inside every cap reproduces the split |
| case_290 | PASS | current_capacity | brief read, 11 sources cited, none after 2026-05-06 | 2 ad results recomputed | funded ad_128 $80, $80 open; ad_128 7.59% <= 10%; value order inside every cap reproduces the split |
| case_291 | PASS | fixed_block | brief read, 11 sources cited, none after 2026-05-07 | 2 ad results recomputed | funded ad_128 $160, $0 open; ad_128 7.46% <= 10%; recomputed the best complete booking |
| case_293 | PASS | fixed_options | brief read, 12 sources cited, none after 2026-06-02 | 3 ad results recomputed | funded ad_13 $60; ad_12 $60, $0 open; ad_13 8%, ad_12 8.33% <= 10%; re-enumerated the fixed booking options, best is both |
| case_294 | PASS | single_edit_claim | brief read, 11 sources cited, none after 2026-03-14 | 2 ad results recomputed, 1 analyzed test checked, 1 proposed test checked | funded ad_152 $145, $0 open; ad_152 8.66% <= 10%; value order inside every cap reproduces the split |
| case_295 | PASS | breakdown | brief read, 13 sources cited, none after 2026-01-30 | 2 ad results recomputed | funded ad_01 $120, $0 open; ad_01 9.24% <= 12%; value order inside every cap reproduces the split |
| case_296 | PASS | signed_unit_value | brief read, 7 sources cited, none after 2026-06-17 | 2 ad results recomputed | funded ad_124 $155, $0 open; ad_124 4.17% <= 8%; value order inside every cap reproduces the split |
| case_297 | PASS | breakdown | brief read, 15 sources cited, none after 2026-05-08 | 4 ad results recomputed | funded ad_127 $160, $0 open; ad_127 8.21% <= 10%; value order inside every cap reproduces the split |
| case_298 | PASS | minimum_outcomes | brief read, 8 sources cited, none after 2026-05-13 | 2 ad results recomputed | funded ad_34 $75, $75 open; ad_34 8% <= 10%; value order inside every cap reproduces the split |
| case_299 | PASS | general | brief read, 9 sources cited, none after 2026-10-10 | 2 ad results recomputed | funded ad_135 $125, $0 open; ad_135 12% <= 12%; value order inside every cap reproduces the split |
| case_300 | PASS | peer_reference | brief read, 14 sources cited, none after 2026-10-25 | 2 ad results recomputed, 1 proposed test checked | funded ad_107 $140, $0 open; ad_107 0% <= 2%; value order inside every cap reproduces the split |
| case_302 | PASS | ab_review | brief read, 11 sources cited, none after 2026-07-17 | 2 ad results recomputed, 1 analyzed test checked | funded ad_117 $150, $0 open; ad_117 9.32% <= 10%; value order inside every cap reproduces the split |
| case_303 | PASS | placement_handoff | brief read, 13 sources cited, none after 2026-05-15 | 2 ad results recomputed, 1 proposed test checked | funded ad_33 $150, $0 open; ad_33 8% <= 10%; ad_34 skipped, it does not show what the placement requires |
| case_304 | PASS | placement_cue | brief read, 10 sources cited, none after 2026-06-19 | 2 ad results recomputed, 1 proposed test checked | funded ad_124 $155, $0 open; ad_124 4.84% <= 8%; ad_123 skipped, it does not show what the placement requires |
| case_305 | PASS | placement_handoff | brief read, 14 sources cited, none after 2026-01-29 | 2 ad results recomputed, 1 analyzed test checked, 1 proposed test checked | funded ad_213 $120, $0 open; ad_213 8.82% <= 12%; ad_212 skipped, it does not show what the placement requires |
| case_306 | PASS | past_reference | brief read, 12 sources cited, none after 2026-09-19 | 2 ad results recomputed | funded ad_63 $140, $0 open; ad_63 2.56% <= 5%; value order inside every cap reproduces the split |
| case_307 | PASS | fixed_block | brief read, 11 sources cited, none after 2026-03-26 | 2 ad results recomputed | funded ad_42 $151, $9 open; ad_42 7.41% <= 10%; recomputed the best complete booking |
| case_308 | PASS | fixed_block | brief read, 11 sources cited, none after 2026-08-27 | 2 ad results recomputed | funded ad_131 $112, $8 open; ad_131 7.92% <= 10%; recomputed the best complete booking |
| case_309 | PASS | general | brief read, 9 sources cited, none after 2026-11-08 | 2 ad results recomputed | funded ad_38 $155, $0 open; ad_38 6% <= 8%; value order inside every cap reproduces the split |
| case_311 | PASS | minimum_outcomes | brief read, 8 sources cited, none after 2026-08-25 | 2 ad results recomputed | funded ad_132 $60, $60 open; ad_132 8.14% <= 10%; value order inside every cap reproduces the split |
| case_312 | PASS | current_capacity | brief read, 11 sources cited, none after 2026-12-17 | 2 ad results recomputed | funded ad_67 $145, $0 open; ad_67 5.56% <= 8%; value order inside every cap reproduces the split |
| case_313 | PASS | draft_question | brief read, 14 sources cited, none after 2026-07-01 | 3 ad results recomputed, 1 proposed test checked | funded ad_81 $95; ad_82 $65, $0 open; ad_81 6.67%, ad_82 7.89% <= 10%; value order inside every cap reproduces the split |
| case_314 | PASS | past_reference | brief read, 13 sources cited, none after 2026-11-15 | 2 ad results recomputed | funded ad_139 $130, $0 open; ad_139 10.53% <= 12%; value order inside every cap reproduces the split |
| case_315 | PASS | minimum_outcomes | brief read, 7 sources cited, none after 2026-07-14 | 2 ad results recomputed | funded ad_117 $150, $0 open; ad_117 7.14% <= 10%; value order inside every cap reproduces the split |
| case_316 | PASS | breakdown | brief read, 13 sources cited, none after 2026-02-21 | 3 ad results recomputed | funded ad_25 $140, $0 open; ad_25 5% <= 8%; value order inside every cap reproduces the split |
| case_317 | PASS | single_edit_claim | brief read, 10 sources cited, none after 2026-03-14 | 2 ad results recomputed, 1 analyzed test checked | funded ad_151 $145, $0 open; ad_151 8.73% <= 10%; value order inside every cap reproduces the split |
| case_318 | PASS | single_edit_claim | brief read, 10 sources cited, none after 2026-11-07 | 2 ad results recomputed, 1 analyzed test checked | funded ad_154 $155, $0 open; ad_154 6.9% <= 8%; value order inside every cap reproduces the split |
| case_319 | PASS | draft_question | brief read, 14 sources cited, none after 2026-11-04 | 3 ad results recomputed, 1 proposed test checked | funded ad_37 $92; ad_38 $63, $0 open; ad_37 6.25%, ad_38 5.59% <= 8%; value order inside every cap reproduces the split |
| case_320 | PASS | draft_question | brief read, 14 sources cited, none after 2026-07-14 | 3 ad results recomputed, 1 proposed test checked | funded ad_117 $55; ad_118 $85, $10 open; ad_117 6.45%, ad_118 6.67% <= 10%; value order inside every cap reproduces the split |
| case_322 | PASS | general | brief read, 9 sources cited, none after 2026-07-26 | 2 ad results recomputed | funded ad_102 $135, $0 open; ad_102 8% <= 8%; value order inside every cap reproduces the split |
| case_323 | PASS | signed_reconciliation | brief read, 11 sources cited, none after 2026-01-29 | 2 ad results recomputed | funded ad_05 $120, $0 open; ad_05 9.62% <= 12%; value order inside every cap reproduces the split |
| case_325 | PASS | past_reference | brief read, 13 sources cited, none after 2026-08-23 | 2 ad results recomputed | funded ad_46 $120, $0 open; ad_46 4.08% <= 8%; value order inside every cap reproduces the split |
| case_326 | PASS | placement_cue | brief read, 10 sources cited, none after 2026-04-09 | 2 ad results recomputed, 1 proposed test checked | funded ad_61 $135, $0 open; ad_61 8.2% <= 12%; ad_58 skipped, it does not show what the placement requires |
| case_327 | PASS | minimum_outcomes | brief read, 8 sources cited, none after 2026-11-17 | 2 ad results recomputed | funded ad_86 $60, $60 open; ad_86 8.22% <= 10%; value order inside every cap reproduces the split |
| case_328 | PASS | draft_question | brief read, 14 sources cited, none after 2026-07-14 | 3 ad results recomputed, 1 proposed test checked | funded ad_117 $90; ad_118 $60, $0 open; ad_117 6.45%, ad_118 6.67% <= 10%; value order inside every cap reproduces the split |
| case_329 | PASS | reported_discrepancy | brief read, 12 sources cited, none after 2026-05-21 | 2 ad results recomputed | funded ad_72 $150, $0 open; ad_72 8% <= 10%; value order inside every cap reproduces the split |
| case_330 | PASS | planning_deck | brief read, 13 sources cited, none after 2026-12-10 | 3 ad results recomputed | funded ad_21 $67; ad_23 $35, $33 open; ad_21 4.08%, ad_23 6.12% <= 8%; value order inside every cap reproduces the split |
| case_331 | PASS | peer_reference | brief read, 14 sources cited, none after 2026-11-21 | 2 ad results recomputed, 1 proposed test checked | funded ad_85 $120, $0 open; ad_85 6.25% <= 10%; value order inside every cap reproduces the split |
| case_332 | PASS | shared_cap | brief read, 12 sources cited, none after 2026-08-19 | 2 ad results recomputed, 1 proposed test checked | funded ad_46 $70; ad_47 $35, $15 open; ad_46 3.03%, ad_47 5.26% <= 8%; value order inside every cap reproduces the split |
| case_333 | PASS | shared_cap | brief read, 12 sources cited, none after 2026-05-19 | 2 ad results recomputed, 1 proposed test checked | funded ad_72 $85; ad_71 $50, $15 open; ad_72 8%, ad_71 9.09% <= 10%; value order inside every cap reproduces the split |
| case_334 | PASS | planning_deck | brief read, 13 sources cited, none after 2026-12-10 | 3 ad results recomputed | funded ad_23 $67; ad_23 $35, $33 open; ad_23 5.26%, ad_23 6.12% <= 8%; value order inside every cap reproduces the split |
| case_335 | PASS | current_capacity | brief read, 11 sources cited, none after 2026-05-14 | 2 ad results recomputed | funded ad_34 $75, $75 open; ad_34 7.14% <= 10%; value order inside every cap reproduces the split |
| case_336 | PASS | past_reference | brief read, 13 sources cited, none after 2026-09-19 | 2 ad results recomputed | funded ad_63 $140, $0 open; ad_63 2.56% <= 5%; value order inside every cap reproduces the split |
| case_337 | PASS | single_edit_claim | brief read, 10 sources cited, none after 2026-02-21 | 2 ad results recomputed, 1 analyzed test checked | funded ad_149 $140, $0 open; ad_149 7.26% <= 8%; value order inside every cap reproduces the split |
| case_339 | PASS | reported_discrepancy | brief read, 11 sources cited, none after 2026-12-18 | 2 ad results recomputed | funded ad_50 $125, $0 open; ad_50 5.34% <= 8%; value order inside every cap reproduces the split |
| case_340 | PASS | breakdown | brief read, 15 sources cited, none after 2026-02-07 | 4 ad results recomputed | funded ad_113 $145, $0 open; ad_113 6.45% <= 10%; value order inside every cap reproduces the split |
| case_342 | PASS | breakdown | brief read, 15 sources cited, none after 2026-07-25 | 4 ad results recomputed | funded ad_101 $135, $0 open; ad_101 5.58% <= 8%; value order inside every cap reproduces the split |
| case_343 | PASS | fixed_block | brief read, 11 sources cited, none after 2026-07-03 | 2 ad results recomputed | funded ad_82 $160, $0 open; ad_82 7.23% <= 10%; recomputed the best complete booking |
| case_346 | PASS | fixed_block | brief read, 11 sources cited, none after 2026-09-25 | 2 ad results recomputed | funded ad_93 $125, $0 open; ad_93 7% <= 10%; recomputed the best complete booking |
| case_347 | PASS | single_edit_claim | brief read, 11 sources cited, none after 2026-11-07 | 2 ad results recomputed, 1 analyzed test checked, 1 proposed test checked | funded ad_155 $155, $0 open; ad_155 6.8% <= 8%; value order inside every cap reproduces the split |
| case_348 | PASS | minimum_outcomes | brief read, 7 sources cited, none after 2026-05-13 | 2 ad results recomputed | funded ad_33 $150, $0 open; ad_33 7.41% <= 10%; value order inside every cap reproduces the split |
| case_349 | PASS | audited_share | brief read, 9 sources cited, none after 2026-02-20 | 2 ad results recomputed | funded ad_25 $140, $0 open; ad_25 80% >= 80%; value order inside every cap reproduces the split |
| case_350 | PASS | past_reference | brief read, 12 sources cited, none after 2026-07-05 | 2 ad results recomputed | funded ad_81 $160, $0 open; ad_81 6.25% <= 10%; value order inside every cap reproduces the split |
| case_351 | PASS | breakdown | brief read, 13 sources cited, none after 2026-11-07 | 2 ad results recomputed | funded ad_38 $155, $0 open; ad_38 6.06% <= 8%; value order inside every cap reproduces the split |
| case_352 | PASS | priced_test | brief read, 13 sources cited, none after 2026-03-11 | 3 ad results recomputed, 1 proposed test checked | funded ad_28 $69; ad_29 $75, $71 open; ad_28 7.55%, ad_29 7.84% <= 10%; value order inside every cap reproduces the split |
| case_353 | PASS | planning_deck | brief read, 13 sources cited, none after 2026-10-22 | 3 ad results recomputed | funded ad_107 $70; ad_108 $35, $35 open; ad_107 0%, ad_108 0% <= 2%; value order inside every cap reproduces the split |
| case_354 | PASS | past_reference | brief read, 12 sources cited, none after 2026-01-17 | 2 ad results recomputed | funded ad_54 $130, $0 open; ad_54 18.42% <= 20%; value order inside every cap reproduces the split |
| case_355 | PASS | assignment_audit | brief read, 14 sources cited, none after 2026-11-14 | 2 ad results recomputed, 1 analyzed test checked | funded ad_187 $130, $0 open; ad_187 10.48% <= 12%; value order inside every cap reproduces the split |
| case_358 | PASS | audited_share | brief read, 9 sources cited, none after 2026-11-13 | 2 ad results recomputed | funded ad_140 $130, $0 open; ad_140 84.44% >= 82%; value order inside every cap reproduces the split |
| case_359 | PASS | peer_reference | brief read, 14 sources cited, none after 2026-07-18 | 2 ad results recomputed, 1 proposed test checked | funded ad_117 $150, $0 open; ad_117 8.33% <= 10%; value order inside every cap reproduces the split |
| case_360 | PASS | general | brief read, 9 sources cited, none after 2026-12-20 | 2 ad results recomputed | funded ad_68 $145, $0 open; ad_68 6% <= 8%; value order inside every cap reproduces the split |
| case_361 | PASS | general | brief read, 9 sources cited, none after 2026-11-21 | 2 ad results recomputed | funded ad_85 $120, $0 open; ad_85 10% <= 10%; value order inside every cap reproduces the split |
| case_362 | PASS | breakdown | brief read, 13 sources cited, none after 2026-11-07 | 2 ad results recomputed | funded ad_37 $155, $0 open; ad_37 5.67% <= 8%; value order inside every cap reproduces the split |
| case_364 | PASS | past_reference | brief read, 13 sources cited, none after 2026-06-21 | 2 ad results recomputed | funded ad_123 $155, $0 open; ad_123 4.55% <= 8%; value order inside every cap reproduces the split |
| case_365 | PASS | current_capacity | brief read, 11 sources cited, none after 2026-05-06 | 2 ad results recomputed | funded ad_127 $160, $0 open; ad_127 6.38% <= 10%; value order inside every cap reproduces the split |
| case_366 | PASS | launch_review | brief read, 11 sources cited, none after 2026-03-11 | 2 ad results recomputed | funded ad_29 $72, $73 open; ad_29 7.55% <= 10%; value order inside every cap reproduces the split |
| case_367 | PASS | current_capacity | brief read, 11 sources cited, none after 2026-06-03 | 2 ad results recomputed | funded ad_12 $65, $65 open; ad_12 6.45% <= 10%; value order inside every cap reproduces the split |
| case_370 | PASS | current_capacity | brief read, 11 sources cited, none after 2026-03-25 | 2 ad results recomputed | funded ad_42 $80, $80 open; ad_42 4.88% <= 10%; value order inside every cap reproduces the split |
| case_371 | PASS | peer_reference | brief read, 14 sources cited, none after 2026-04-26 | 2 ad results recomputed, 1 proposed test checked | funded ad_75 $155, $0 open; ad_75 14.29% <= 18%; value order inside every cap reproduces the split |
| case_372 | PASS | breakdown | brief read, 13 sources cited, none after 2026-07-17 | 2 ad results recomputed | funded ad_118 $150, $0 open; ad_118 6% <= 10%; value order inside every cap reproduces the split |
| case_374 | PASS | priced_test | brief read, 13 sources cited, none after 2026-05-13 | 3 ad results recomputed, 1 proposed test checked | funded ad_33 $88; ad_34 $82, $37 open; ad_33 6.38%, ad_34 6.82% <= 10%; value order inside every cap reproduces the split |
| case_375 | PASS | shared_cap | brief read, 12 sources cited, none after 2026-02-04 | 2 ad results recomputed, 1 proposed test checked | funded ad_113 $82; ad_114 $48, $15 open; ad_113 7.69%, ad_114 7.45% <= 10%; value order inside every cap reproduces the split |
| case_376 | PASS | placement_handoff | brief read, 20 sources cited, none after 2026-10-23 | 2 ad results recomputed, 1 analyzed test checked, 1 proposed test checked | funded ad_205 $140, $0 open; ad_205 0% <= 2%; ad_204 skipped, it does not show what the placement requires |
| case_377 | PASS | peer_reference | brief read, 14 sources cited, none after 2026-06-06 | 2 ad results recomputed, 1 proposed test checked | funded ad_13 $130, $0 open; ad_13 6.52% <= 10%; value order inside every cap reproduces the split |
| case_378 | PASS | single_edit_claim | brief read, 10 sources cited, none after 2026-07-25 | 2 ad results recomputed, 1 analyzed test checked | funded ad_175 $135, $0 open; ad_175 7.41% <= 8%; value order inside every cap reproduces the split |
| case_379 | PASS | placement_handoff | brief read, 20 sources cited, none after 2026-10-08 | 2 ad results recomputed, 1 analyzed test checked, 1 proposed test checked | funded ad_207 $125, $0 open; ad_207 8.7% <= 12%; ad_206 skipped, it does not show what the placement requires |
| case_380 | PASS | audited_share | brief read, 9 sources cited, none after 2026-12-11 | 2 ad results recomputed | funded ad_21 $135, $0 open; ad_21 88.33% >= 85%; value order inside every cap reproduces the split |
| case_382 | PASS | audited_share | brief read, 11 sources cited, none after 2026-10-23 | 2 ad results recomputed | funded ad_107 $140, $0 open; ad_107 95% >= 95%; value order inside every cap reproduces the split |
| case_383 | PASS | shared_cap | brief read, 12 sources cited, none after 2026-11-17 | 2 ad results recomputed, 1 proposed test checked | funded ad_85 $70; ad_86 $50, $0 open; ad_85 7.97%, ad_86 7.79% <= 10%; value order inside every cap reproduces the split |
| case_384 | PASS | peer_reference | brief read, 14 sources cited, none after 2026-09-27 | 2 ad results recomputed, 1 proposed test checked | funded ad_92 $125, $0 open; ad_92 6.25% <= 10%; value order inside every cap reproduces the split |
| case_385 | PASS | current_capacity | brief read, 11 sources cited, none after 2026-10-15 | 2 ad results recomputed | funded ad_98 $65, $65 open; ad_98 6.45% <= 10%; value order inside every cap reproduces the split |
| case_386 | PASS | shared_cap | brief read, 13 sources cited, none after 2026-10-21 | 2 ad results recomputed, 1 proposed test checked | funded ad_107 $80; ad_108 $60, $0 open; ad_107 0%, ad_108 0% <= 2%; value order inside every cap reproduces the split |
| case_387 | PASS | breakdown | brief read, 13 sources cited, none after 2026-07-04 | 2 ad results recomputed | funded ad_81 $160, $0 open; ad_81 7.27% <= 10%; value order inside every cap reproduces the split |
| case_388 | PASS | placement_handoff | brief read, 14 sources cited, none after 2026-11-19 | 2 ad results recomputed, 1 analyzed test checked, 1 proposed test checked | funded ad_216 $120, $0 open; ad_216 7.46% <= 10%; ad_217 skipped, it does not show what the placement requires |
| case_389 | PASS | audited_share | brief read, 9 sources cited, none after 2026-01-15 | 2 ad results recomputed | funded ad_54 $130, $0 open; ad_54 75% >= 75%; value order inside every cap reproduces the split |
| case_390 | PASS | minimum_outcomes | brief read, 8 sources cited, none after 2026-07-14 | 2 ad results recomputed | funded ad_118 $75, $75 open; ad_118 8% <= 10%; value order inside every cap reproduces the split |
| case_391 | PASS | placement_handoff | brief read, 20 sources cited, none after 2026-07-03 | 2 ad results recomputed, 1 analyzed test checked, 1 proposed test checked | funded ad_221 $160, $0 open; ad_221 6.38% <= 10%; ad_220 skipped, it does not show what the placement requires |
| case_392 | PASS | shared_cap | brief read, 12 sources cited, none after 2026-02-18 | 2 ad results recomputed, 1 proposed test checked | funded ad_24 $80; ad_25 $45, $15 open; ad_24 4.6%, ad_25 5.68% <= 8%; value order inside every cap reproduces the split |
| case_393 | PASS | single_edit_claim | brief read, 11 sources cited, none after 2026-01-30 | 2 ad results recomputed, 1 analyzed test checked, 1 proposed test checked | funded ad_144 $120, $0 open; ad_144 10.89% <= 12%; value order inside every cap reproduces the split |
| case_394 | PASS | placement_handoff | brief read, 24 sources cited, none after 2026-06-05 | 2 ad results recomputed, 1 analyzed test checked, 1 proposed test checked | funded ad_193 $130, $0 open; ad_193 6.54% <= 10%; ad_192 skipped, it does not show what the placement requires |
| case_395 | PASS | general | brief read, 9 sources cited, none after 2026-11-21 | 2 ad results recomputed | funded ad_86 $120, $0 open; ad_86 8% <= 10%; value order inside every cap reproduces the split |
| case_396 | PASS | planning_deck | brief read, 13 sources cited, none after 2026-08-20 | 3 ad results recomputed | funded ad_46 $60; ad_47 $35, $25 open; ad_46 6.06%, ad_47 4.84% <= 8%; value order inside every cap reproduces the split |
| case_397 | PASS | placement_handoff | brief read, 20 sources cited, none after 2026-05-07 | 2 ad results recomputed, 1 analyzed test checked, 1 proposed test checked | funded ad_209 $160, $0 open; ad_209 7.41% <= 10%; ad_208 skipped, it does not show what the placement requires |
| case_398 | PASS | current_capacity | brief read, 11 sources cited, none after 2026-10-07 | 2 ad results recomputed | funded ad_135 $125, $0 open; ad_135 9.72% <= 12%; value order inside every cap reproduces the split |
| case_399 | PASS | ab_review | brief read, 11 sources cited, none after 2026-06-20 | 2 ad results recomputed, 1 analyzed test checked | funded ad_123 $155, $0 open; ad_123 6.61% <= 8%; value order inside every cap reproduces the split |
| case_400 | PASS | current_capacity | brief read, 11 sources cited, none after 2026-08-20 | 2 ad results recomputed | funded ad_46 $120, $0 open; ad_46 5.56% <= 8%; value order inside every cap reproduces the split |
| case_401 | PASS | shared_cap | brief read, 12 sources cited, none after 2026-08-19 | 2 ad results recomputed, 1 proposed test checked | funded ad_46 $70; ad_47 $50, $0 open; ad_46 3.03%, ad_47 5.26% <= 8%; value order inside every cap reproduces the split |
| case_402 | PASS | draft_question | brief read, 14 sources cited, none after 2026-12-16 | 3 ad results recomputed, 1 proposed test checked | funded ad_67 $52; ad_68 $83, $10 open; ad_67 5.33%, ad_68 4.88% <= 8%; value order inside every cap reproduces the split |
| case_404 | PASS | draft_question | brief read, 14 sources cited, none after 2026-12-16 | 3 ad results recomputed, 1 proposed test checked | funded ad_67 $87; ad_68 $58, $0 open; ad_67 5.33%, ad_68 4.88% <= 8%; value order inside every cap reproduces the split |
| case_406 | PASS | launch_review | brief read, 11 sources cited, none after 2026-02-04 | 2 ad results recomputed | funded ad_114 $72, $73 open; ad_114 7.48% <= 10%; value order inside every cap reproduces the split |
| case_407 | PASS | placement_cue | brief read, 10 sources cited, none after 2026-12-18 | 2 ad results recomputed, 1 proposed test checked | funded ad_51 $125, $0 open; ad_51 4.92% <= 8%; ad_50 skipped, it does not show what the placement requires |
| case_408 | PASS | general | brief read, 9 sources cited, none after 2026-02-08 | 2 ad results recomputed | funded ad_114 $145, $0 open; ad_114 8% <= 10%; value order inside every cap reproduces the split |
| case_409 | PASS | placement_handoff | brief read, 14 sources cited, none after 2026-01-29 | 2 ad results recomputed, 1 analyzed test checked, 1 proposed test checked | funded ad_212 $120, $0 open; ad_212 9.8% <= 12%; ad_213 skipped, it does not show what the placement requires |
| case_411 | PASS | single_edit_claim | brief read, 10 sources cited, none after 2026-11-20 | 2 ad results recomputed, 1 analyzed test checked | funded ad_171 $120, $0 open; ad_171 9.09% <= 10%; value order inside every cap reproduces the split |
| case_412 | PASS | assignment_audit | brief read, 14 sources cited, none after 2026-06-05 | 2 ad results recomputed, 1 analyzed test checked | funded ad_146 $130, $0 open; ad_146 8.89% <= 10%; value order inside every cap reproduces the split |
| case_413 | PASS | past_reference | brief read, 13 sources cited, none after 2026-05-09 | 2 ad results recomputed | funded ad_127 $160, $0 open; ad_127 8.11% <= 10%; value order inside every cap reproduces the split |
| case_414 | PASS | priced_test | brief read, 13 sources cited, none after 2026-09-23 | 3 ad results recomputed, 1 proposed test checked | funded ad_92 $73; ad_93 $70, $41 open; ad_92 7.55%, ad_93 8.16% <= 10%; value order inside every cap reproduces the split |
| case_415 | PASS | ab_review | brief read, 11 sources cited, none after 2026-12-19 | 2 ad results recomputed, 1 analyzed test checked | funded ad_166 $145, $0 open; ad_166 6.6% <= 8%; value order inside every cap reproduces the split |
| case_416 | PASS | shared_cap | brief read, 12 sources cited, none after 2026-10-21 | 2 ad results recomputed, 1 proposed test checked | funded ad_107 $80; ad_108 $45, $15 open; ad_107 0%, ad_108 0% <= 2%; value order inside every cap reproduces the split |
| case_417 | PASS | general | brief read, 9 sources cited, none after 2026-02-22 | 2 ad results recomputed | funded ad_24 $140, $0 open; ad_24 8% <= 8%; value order inside every cap reproduces the split |
| case_418 | PASS | minimum_outcomes | brief read, 8 sources cited, none after 2026-05-19 | 2 ad results recomputed | funded ad_72 $150, $0 open; ad_72 7.56% <= 10%; value order inside every cap reproduces the split |
| case_419 | PASS | planning_deck | brief read, 13 sources cited, none after 2026-01-28 | 3 ad results recomputed | funded ad_01 $60; ad_05 $35, $25 open; ad_01 9.46%, ad_05 9.73% <= 12%; value order inside every cap reproduces the split |
| case_421 | PASS | minimum_outcomes | brief read, 7 sources cited, none after 2026-02-18 | 2 ad results recomputed | funded ad_24 $140, $0 open; ad_24 5.83% <= 8%; value order inside every cap reproduces the split |
| case_422 | PASS | minimum_outcomes | brief read, 7 sources cited, none after 2026-01-27 | 2 ad results recomputed | funded ad_01 $120, $0 open; ad_01 9.52% <= 12%; value order inside every cap reproduces the split |
| case_423 | PASS | current_capacity | brief read, 11 sources cited, none after 2026-09-16 | 2 ad results recomputed | funded ad_64 $70, $70 open; ad_64 1.92% <= 5%; value order inside every cap reproduces the split |
| case_424 | PASS | single_edit_claim | brief read, 10 sources cited, none after 2026-08-22 | 2 ad results recomputed, 1 analyzed test checked | funded ad_157 $120, $0 open; ad_157 7.07% <= 8%; value order inside every cap reproduces the split |
| case_425 | PASS | past_reference | brief read, 13 sources cited, none after 2026-10-18 | 2 ad results recomputed | funded ad_97 $130, $0 open; ad_97 8.51% <= 10%; value order inside every cap reproduces the split |
| case_426 | PASS | priced_test | brief read, 13 sources cited, none after 2026-12-09 | 3 ad results recomputed, 1 proposed test checked | funded ad_21 $58; ad_23 $77, $46 open; ad_21 5.88%, ad_23 6.25% <= 8%; value order inside every cap reproduces the split |
| case_427 | PASS | single_edit_claim | brief read, 10 sources cited, none after 2026-10-09 | 2 ad results recomputed, 1 analyzed test checked | funded ad_185 $125, $0 open; ad_185 10.87% <= 12%; value order inside every cap reproduces the split |
| case_429 | PASS | audited_share | brief read, 10 sources cited, none after 2026-10-23 | 2 ad results recomputed | funded none, $140 open; no option qualifies; value order inside every cap reproduces the split |
| case_430 | PASS | planning_deck | brief read, 13 sources cited, none after 2026-12-17 | 3 ad results recomputed | funded ad_67 $72; ad_68 $35, $38 open; ad_67 4.65%, ad_68 5.88% <= 8%; value order inside every cap reproduces the split |
| case_431 | PASS | audited_share | brief read, 9 sources cited, none after 2026-02-20 | 2 ad results recomputed | funded ad_24 $140, $0 open; ad_24 85.71% >= 84%; value order inside every cap reproduces the split |
| case_432 | PASS | launch_review | brief read, 11 sources cited, none after 2026-12-09 | 2 ad results recomputed | funded ad_23 $67, $68 open; ad_23 6.06% <= 8%; value order inside every cap reproduces the split |
| case_433 | PASS | priced_test | brief read, 12 sources cited, none after 2026-02-22 | 1 ad result recomputed, 1 proposed test checked | funded ad_24 $110, $30 open; ad_24 5.56% <= 8%; value order inside every cap reproduces the split |
| case_434 | PASS | breakdown | brief read, 12 sources cited, none after 2026-09-18 | 2 ad results recomputed | funded ad_64 $140, $0 open; ad_64 2.63% <= 5%; value order inside every cap reproduces the split |
| case_435 | PASS | placement_handoff | brief read, 20 sources cited, none after 2026-07-03 | 2 ad results recomputed, 1 analyzed test checked, 1 proposed test checked | funded ad_220 $160, $0 open; ad_220 7.41% <= 10%; ad_221 skipped, it does not show what the placement requires |
| case_436 | PASS | current_capacity | brief read, 11 sources cited, none after 2026-12-17 | 2 ad results recomputed | funded ad_68 $72, $73 open; ad_68 6.35% <= 8%; value order inside every cap reproduces the split |
| case_437 | PASS | ab_review | brief read, 11 sources cited, none after 2026-05-08 | 2 ad results recomputed, 1 analyzed test checked | funded ad_127 $160, $0 open; ad_127 8.79% <= 10%; value order inside every cap reproduces the split |
| case_438 | PASS | single_edit_claim | brief read, 11 sources cited, none after 2026-04-10 | 2 ad results recomputed, 1 analyzed test checked, 1 proposed test checked | funded ad_163 $135, $0 open; ad_163 10.81% <= 12%; value order inside every cap reproduces the split |
| case_440 | PASS | fixed_block | brief read, 11 sources cited, none after 2026-03-13 | 2 ad results recomputed | funded ad_29 $138, $7 open; ad_29 7.46% <= 10%; recomputed the best complete booking |
| case_441 | PASS | planning_deck | brief read, 13 sources cited, none after 2026-08-20 | 3 ad results recomputed | funded ad_47 $60; ad_47 $35, $25 open; ad_47 5.84%, ad_47 4.84% <= 8%; value order inside every cap reproduces the split |
| case_442 | PASS | fixed_options | brief read, 12 sources cited, none after 2026-06-02 | 3 ad results recomputed | funded ad_13 $42; ad_12 $58, $20 open; ad_13 8%, ad_12 8.33% <= 10%; re-enumerated the fixed booking options, best is bundle |
| case_443 | PASS | current_capacity | brief read, 11 sources cited, none after 2026-09-16 | 2 ad results recomputed | funded ad_63 $140, $0 open; ad_63 2.54% <= 5%; value order inside every cap reproduces the split |
| case_444 | PASS | planning_deck | brief read, 13 sources cited, none after 2026-11-18 | 3 ad results recomputed | funded ad_85 $60; ad_86 $35, $25 open; ad_85 7.65%, ad_86 7.41% <= 10%; value order inside every cap reproduces the split |
| case_446 | PASS | priced_test | brief read, 13 sources cited, none after 2026-07-22 | 3 ad results recomputed, 1 proposed test checked | funded ad_102 $51; ad_101 $71, $54 open; ad_102 4.17%, ad_101 6.67% <= 8%; value order inside every cap reproduces the split |
| case_447 | PASS | breakdown | brief read, 13 sources cited, none after 2026-01-30 | 2 ad results recomputed | funded ad_05 $120, $0 open; ad_05 10.47% <= 12%; value order inside every cap reproduces the split |
| case_448 | PASS | past_reference | brief read, 12 sources cited, none after 2026-10-18 | 2 ad results recomputed | funded ad_97 $130, $0 open; ad_97 8.51% <= 10%; value order inside every cap reproduces the split |
| case_449 | PASS | assignment_audit | brief read, 14 sources cited, none after 2026-09-26 | 2 ad results recomputed, 1 analyzed test checked | funded ad_173 $125, $0 open; ad_173 9.17% <= 10%; value order inside every cap reproduces the split |
| case_450 | PASS | breakdown | brief read, 15 sources cited, none after 2026-05-08 | 4 ad results recomputed | funded ad_128 $160, $0 open; ad_128 8.33% <= 10%; value order inside every cap reproduces the split |
| case_451 | PASS | placement_cue | brief read, 10 sources cited, none after 2026-12-18 | 2 ad results recomputed, 1 proposed test checked | funded ad_50 $125, $0 open; ad_50 5.77% <= 8%; ad_51 skipped, it does not show what the placement requires |
| case_452 | PASS | placement_cue | brief read, 11 sources cited, none after 2026-05-21 | 2 ad results recomputed, 1 proposed test checked | funded ad_72 $150, $0 open; ad_72 8% <= 10%; ad_71 skipped, it does not show what the placement requires |
| case_453 | PASS | general | brief read, 9 sources cited, none after 2026-10-18 | 2 ad results recomputed | funded ad_98 $130, $0 open; ad_98 8% <= 10%; value order inside every cap reproduces the split |
| case_454 | PASS | placement_handoff | brief read, 14 sources cited, none after 2026-11-06 | 2 ad results recomputed, 1 analyzed test checked, 1 proposed test checked | funded ad_215 $155, $0 open; ad_215 5.97% <= 8%; ad_214 skipped, it does not show what the placement requires |
| case_455 | PASS | placement_handoff | brief read, 14 sources cited, none after 2026-11-19 | 2 ad results recomputed, 1 analyzed test checked, 1 proposed test checked | funded ad_217 $120, $0 open; ad_217 7.81% <= 10%; ad_216 skipped, it does not show what the placement requires |
| case_456 | PASS | placement_handoff | brief read, 20 sources cited, none after 2026-03-26 | 2 ad results recomputed, 1 analyzed test checked, 1 proposed test checked | funded ad_194 $160, $0 open; ad_194 7.46% <= 10%; ad_195 skipped, it does not show what the placement requires |
| case_457 | PASS | assignment_audit | brief read, 16 sources cited, none after 2026-05-22 | 2 ad results recomputed, 1 analyzed test checked | funded ad_167 $150, $0 open; ad_167 8.41% <= 10%; value order inside every cap reproduces the split |
| case_458 | PASS | ab_review | brief read, 11 sources cited, none after 2026-12-19 | 2 ad results recomputed, 1 analyzed test checked | funded ad_159 $125, $0 open; ad_159 7.08% <= 8%; value order inside every cap reproduces the split |
| case_459 | PASS | priced_test | brief read, 12 sources cited, none after 2026-02-22 | 2 ad results recomputed, 1 proposed test checked | funded ad_24 $110, $30 open; ad_24 4.65% <= 8%; value order inside every cap reproduces the split |
| case_460 | PASS | breakdown | brief read, 15 sources cited, none after 2026-06-20 | 4 ad results recomputed | funded ad_123 $155, $0 open; ad_123 5.77% <= 8%; value order inside every cap reproduces the split |
| case_461 | PASS | general | brief read, 9 sources cited, none after 2026-10-18 | 2 ad results recomputed | funded ad_97 $130, $0 open; ad_97 10% <= 10%; value order inside every cap reproduces the split |
| case_462 | PASS | current_capacity | brief read, 11 sources cited, none after 2026-12-17 | 2 ad results recomputed | funded ad_11 $62, $63 open; ad_11 2.53% <= 6%; value order inside every cap reproduces the split |
| case_463 | PASS | planning_deck | brief read, 13 sources cited, none after 2026-09-24 | 3 ad results recomputed | funded ad_92 $62; ad_93 $35, $28 open; ad_92 6.67%, ad_93 4.76% <= 10%; value order inside every cap reproduces the split |
| case_464 | PASS | breakdown | brief read, 13 sources cited, none after 2026-12-19 | 2 ad results recomputed | funded ad_11 $125, $0 open; ad_11 3.33% <= 6%; value order inside every cap reproduces the split |
| case_465 | PASS | draft_question | brief read, 14 sources cited, none after 2026-11-04 | 3 ad results recomputed, 1 proposed test checked | funded ad_37 $57; ad_38 $88, $10 open; ad_37 6.25%, ad_38 5.59% <= 8%; value order inside every cap reproduces the split |
| case_466 | PASS | general | brief read, 9 sources cited, none after 2026-12-20 | 2 ad results recomputed | funded ad_11 $125, $0 open; ad_11 4% <= 6%; value order inside every cap reproduces the split |
| case_467 | PASS | current_capacity | brief read, 11 sources cited, none after 2026-06-03 | 2 ad results recomputed | funded ad_13 $130, $0 open; ad_13 7.41% <= 10%; value order inside every cap reproduces the split |
| case_468 | PASS | current_capacity | brief read, 11 sources cited, none after 2026-06-18 | 2 ad results recomputed | funded ad_123 $155, $0 open; ad_123 4.76% <= 8%; value order inside every cap reproduces the split |
| case_469 | PASS | past_reference | brief read, 12 sources cited, none after 2026-11-08 | 2 ad results recomputed | funded ad_37 $155, $0 open; ad_37 5.41% <= 8%; value order inside every cap reproduces the split |
| case_470 | PASS | fixed_block | brief read, 10 sources cited, none after 2026-07-24 | 2 ad results recomputed | funded none, $135 open; no option qualifies; recomputed the best complete booking |
| case_471 | PASS | ab_review | brief read, 11 sources cited, none after 2026-05-16 | 2 ad results recomputed, 1 analyzed test checked | funded ad_153 $150, $0 open; ad_153 9.2% <= 10%; value order inside every cap reproduces the split |
| case_472 | PASS | planning_deck | brief read, 13 sources cited, none after 2026-12-17 | 3 ad results recomputed | funded ad_51 $62; ad_51 $35, $28 open; ad_51 5.45%, ad_51 5.43% <= 8%; value order inside every cap reproduces the split |
| case_473 | PASS | current_capacity | brief read, 11 sources cited, none after 2026-11-05 | 2 ad results recomputed | funded ad_38 $77, $78 open; ad_38 5.26% <= 8%; value order inside every cap reproduces the split |
| case_474 | PASS | ab_review | brief read, 11 sources cited, none after 2026-06-20 | 2 ad results recomputed, 1 analyzed test checked | funded ad_182 $155, $0 open; ad_182 7.53% <= 8%; value order inside every cap reproduces the split |
| case_477 | PASS | fixed_block | brief read, 11 sources cited, none after 2026-06-04 | 2 ad results recomputed | funded ad_12 $116, $14 open; ad_12 7.14% <= 10%; recomputed the best complete booking |
| case_479 | PASS | ab_review | brief read, 11 sources cited, none after 2026-07-17 | 2 ad results recomputed, 1 analyzed test checked | funded ad_181 $150, $0 open; ad_181 8.74% <= 10%; value order inside every cap reproduces the split |
| case_480 | PASS | current_capacity | brief read, 11 sources cited, none after 2026-04-08 | 2 ad results recomputed | funded ad_58 $135, $0 open; ad_58 8.75% <= 12%; value order inside every cap reproduces the split |
| case_481 | PASS | general | brief read, 9 sources cited, none after 2026-10-25 | 2 ad results recomputed | funded ad_107 $140, $0 open; ad_107 2% <= 2%; value order inside every cap reproduces the split |
| case_482 | PASS | launch_review | brief read, 12 sources cited, none after 2026-07-22 | 2 ad results recomputed, 1 proposed test checked | funded ad_101 $67, $68 open; ad_101 5.94% <= 8%; value order inside every cap reproduces the split |
| case_483 | PASS | past_reference | brief read, 12 sources cited, none after 2026-12-20 | 2 ad results recomputed | funded ad_67 $145, $0 open; ad_67 4.44% <= 8%; value order inside every cap reproduces the split |
| case_484 | PASS | breakdown | brief read, 12 sources cited, none after 2026-09-18 | 2 ad results recomputed | funded ad_63 $140, $0 open; ad_63 2.67% <= 5%; value order inside every cap reproduces the split |
| case_485 | PASS | past_reference | brief read, 12 sources cited, none after 2026-08-23 | 2 ad results recomputed | funded ad_46 $120, $0 open; ad_46 4.08% <= 8%; value order inside every cap reproduces the split |
| case_486 | PASS | single_edit_claim | brief read, 11 sources cited, none after 2026-09-18 | 2 ad results recomputed, 1 analyzed test checked, 1 proposed test checked | funded ad_165 $140, $0 open; ad_165 4.35% <= 5%; value order inside every cap reproduces the split |
| case_487 | PASS | minimum_outcomes | brief read, 8 sources cited, none after 2026-01-27 | 2 ad results recomputed | funded ad_05 $60, $60 open; ad_05 9.88% <= 12%; value order inside every cap reproduces the split |
| case_488 | PASS | current_capacity | brief read, 11 sources cited, none after 2026-04-23 | 2 ad results recomputed | funded ad_75 $155, $0 open; ad_75 15.62% <= 18%; value order inside every cap reproduces the split |
| case_490 | PASS | priced_test | brief read, 13 sources cited, none after 2026-04-22 | 3 ad results recomputed, 1 proposed test checked | funded ad_75 $85; ad_76 $78, $41 open; ad_75 16%, ad_76 15.22% <= 18%; value order inside every cap reproduces the split |
| case_491 | PASS | breakdown | brief read, 13 sources cited, none after 2026-08-28 | 2 ad results recomputed | funded ad_132 $120, $0 open; ad_132 7.14% <= 10%; value order inside every cap reproduces the split |
| case_492 | PASS | current_capacity | brief read, 11 sources cited, none after 2026-06-18 | 2 ad results recomputed | funded ad_124 $77, $78 open; ad_124 4.35% <= 8%; value order inside every cap reproduces the split |
| case_494 | PASS | peer_reference | brief read, 14 sources cited, none after 2026-12-20 | 2 ad results recomputed, 1 proposed test checked | funded ad_09 $125, $0 open; ad_09 2.7% <= 6%; value order inside every cap reproduces the split |
| case_495 | PASS | shared_cap | brief read, 12 sources cited, none after 2026-08-25 | 2 ad results recomputed, 1 proposed test checked | funded ad_131 $70; ad_132 $50, $0 open; ad_131 8.33%, ad_132 6.94% <= 10%; value order inside every cap reproduces the split |
| case_497 | PASS | general | brief read, 9 sources cited, none after 2026-02-08 | 2 ad results recomputed | funded ad_113 $145, $0 open; ad_113 10% <= 10%; value order inside every cap reproduces the split |
| case_498 | PASS | minimum_outcomes | brief read, 8 sources cited, none after 2026-12-16 | 2 ad results recomputed | funded ad_68 $72, $73 open; ad_68 5.41% <= 8%; value order inside every cap reproduces the split |
| case_499 | PASS | current_capacity | brief read, 11 sources cited, none after 2026-03-25 | 2 ad results recomputed | funded ad_41 $160, $0 open; ad_41 7.94% <= 10%; value order inside every cap reproduces the split |
| case_500 | PASS | shared_cap | brief read, 12 sources cited, none after 2026-11-11 | 2 ad results recomputed, 1 proposed test checked | funded ad_139 $75; ad_140 $55, $0 open; ad_139 9.15%, ad_140 8.93% <= 12%; value order inside every cap reproduces the split |
| case_501 | PASS | single_edit_claim | brief read, 10 sources cited, none after 2026-09-18 | 2 ad results recomputed, 1 analyzed test checked | funded ad_164 $140, $0 open; ad_164 3.74% <= 5%; value order inside every cap reproduces the split |
| case_502 | PASS | past_reference | brief read, 13 sources cited, none after 2026-01-31 | 2 ad results recomputed | funded ad_01 $120, $0 open; ad_01 9.09% <= 12%; value order inside every cap reproduces the split |
| case_503 | PASS | single_edit_claim | brief read, 11 sources cited, none after 2026-10-09 | 2 ad results recomputed, 1 analyzed test checked, 1 proposed test checked | funded ad_186 $125, $0 open; ad_186 11.46% <= 12%; value order inside every cap reproduces the split |
| case_505 | PASS | planning_deck | brief read, 13 sources cited, none after 2026-07-15 | 3 ad results recomputed | funded ad_117 $75; ad_118 $35, $40 open; ad_117 7.59%, ad_118 7.28% <= 10%; value order inside every cap reproduces the split |
| case_507 | PASS | general | brief read, 9 sources cited, none after 2026-11-08 | 2 ad results recomputed | funded ad_37 $155, $0 open; ad_37 8% <= 8%; value order inside every cap reproduces the split |
| case_510 | PASS | general | brief read, 9 sources cited, none after 2026-08-29 | 2 ad results recomputed | funded ad_132 $120, $0 open; ad_132 8% <= 10%; value order inside every cap reproduces the split |
| case_512 | PASS | planning_deck | brief read, 13 sources cited, none after 2026-12-17 | 3 ad results recomputed | funded ad_11 $62; ad_11 $35, $28 open; ad_11 3.7%, ad_11 3.45% <= 6%; value order inside every cap reproduces the split |
| case_513 | PASS | placement_handoff | brief read, 12 sources cited, none after 2026-07-24 | 2 ad results recomputed, 1 proposed test checked | funded none, $135 open; no option qualifies; ad_102 skipped, it does not show what the placement requires |
| case_514 | PASS | current_capacity | brief read, 11 sources cited, none after 2026-09-24 | 2 ad results recomputed | funded ad_93 $62, $63 open; ad_93 7.64% <= 10%; value order inside every cap reproduces the split |
| case_515 | PASS | shared_cap | brief read, 12 sources cited, none after 2026-05-19 | 2 ad results recomputed, 1 proposed test checked | funded ad_72 $85; ad_71 $65, $0 open; ad_72 8%, ad_71 9.09% <= 10%; value order inside every cap reproduces the split |
| case_516 | PASS | placement_cue | brief read, 10 sources cited, none after 2026-12-18 | 2 ad results recomputed, 1 proposed test checked | funded ad_11 $125, $0 open; ad_11 2.94% <= 6%; ad_09 skipped, it does not show what the placement requires |
| case_517 | PASS | past_reference | brief read, 13 sources cited, none after 2026-05-17 | 2 ad results recomputed | funded ad_33 $150, $0 open; ad_33 6.06% <= 10%; value order inside every cap reproduces the split |
| case_518 | PASS | fixed_block | brief read, 11 sources cited, none after 2026-05-07 | 2 ad results recomputed | funded ad_127 $160, $0 open; ad_127 7.69% <= 10%; recomputed the best complete booking |
| case_519 | PASS | breakdown | brief read, 13 sources cited, none after 2026-02-21 | 3 ad results recomputed | funded ad_24 $140, $0 open; ad_24 6.35% <= 8%; value order inside every cap reproduces the split |
| case_520 | PASS | fixed_block | brief read, 11 sources cited, none after 2026-06-04 | 2 ad results recomputed | funded ad_13 $123, $7 open; ad_13 7.89% <= 10%; recomputed the best complete booking |
| case_521 | PASS | general | brief read, 9 sources cited, none after 2026-04-26 | 2 ad results recomputed | funded ad_75 $155, $0 open; ad_75 18% <= 18%; value order inside every cap reproduces the split |
| case_522 | PASS | minimum_outcomes | brief read, 8 sources cited, none after 2026-09-23 | 2 ad results recomputed | funded ad_93 $62, $63 open; ad_93 7.69% <= 10%; value order inside every cap reproduces the split |
| case_523 | PASS | shared_cap | brief read, 12 sources cited, none after 2026-11-17 | 2 ad results recomputed, 1 proposed test checked | funded ad_85 $70; ad_86 $35, $15 open; ad_85 7.97%, ad_86 7.79% <= 10%; value order inside every cap reproduces the split |
| case_525 | PASS | launch_review | brief read, 11 sources cited, none after 2026-10-21 | 2 ad results recomputed | funded ad_108 $70, $70 open; ad_108 0% <= 2%; value order inside every cap reproduces the split |
| case_526 | PASS | planning_deck | brief read, 13 sources cited, none after 2026-10-15 | 3 ad results recomputed | funded ad_97 $65; ad_98 $35, $30 open; ad_97 5.88%, ad_98 6.25% <= 10%; value order inside every cap reproduces the split |
| case_528 | PASS | ab_review | brief read, 11 sources cited, none after 2026-10-17 | 2 ad results recomputed, 1 analyzed test checked | funded ad_174 $130, $0 open; ad_174 8.85% <= 10%; value order inside every cap reproduces the split |
| case_529 | PASS | planning_deck | brief read, 13 sources cited, none after 2026-09-24 | 3 ad results recomputed | funded ad_93 $62; ad_93 $35, $28 open; ad_93 7.5%, ad_93 4.76% <= 10%; value order inside every cap reproduces the split |
| case_531 | PASS | single_edit_claim | brief read, 10 sources cited, none after 2026-10-24 | 2 ad results recomputed, 1 analyzed test checked | funded ad_177 $140, $0 open; ad_177 1.18% <= 2%; value order inside every cap reproduces the split |
| case_532 | PASS | signed_unit_value | brief read, 7 sources cited, none after 2026-12-16 | 2 ad results recomputed | funded ad_11 $125, $0 open; ad_11 3.85% <= 6%; value order inside every cap reproduces the split |
| case_533 | PASS | draft_question | brief read, 14 sources cited, none after 2026-03-24 | 3 ad results recomputed, 1 proposed test checked | funded ad_41 $60; ad_42 $90, $10 open; ad_41 5.56%, ad_42 6.67% <= 10%; value order inside every cap reproduces the split |
| case_534 | PASS | past_reference | brief read, 13 sources cited, none after 2026-08-29 | 2 ad results recomputed | funded ad_131 $120, $0 open; ad_131 8.33% <= 10%; value order inside every cap reproduces the split |
| case_535 | PASS | minimum_outcomes | brief read, 7 sources cited, none after 2026-09-15 | 2 ad results recomputed | funded ad_63 $140, $0 open; ad_63 2.31% <= 5%; value order inside every cap reproduces the split |
| case_536 | PASS | placement_handoff | brief read, 20 sources cited, none after 2026-10-23 | 2 ad results recomputed, 1 analyzed test checked, 1 proposed test checked | funded ad_204 $140, $0 open; ad_204 0% <= 2%; ad_205 skipped, it does not show what the placement requires |
| case_537 | PASS | planning_deck | brief read, 13 sources cited, none after 2026-01-14 | 3 ad results recomputed | funded ad_55 $65; ad_55 $35, $30 open; ad_55 15.56%, ad_55 17.71% <= 20%; value order inside every cap reproduces the split |
| case_538 | PASS | breakdown | brief read, 15 sources cited, none after 2026-12-12 | 4 ad results recomputed | funded ad_23 $135, $0 open; ad_23 3.51% <= 8%; value order inside every cap reproduces the split |
| case_539 | PASS | single_edit_claim | brief read, 10 sources cited, none after 2026-01-30 | 2 ad results recomputed, 1 analyzed test checked | funded ad_143 $120, $0 open; ad_143 11.02% <= 12%; value order inside every cap reproduces the split |
| case_541 | PASS | assignment_audit | brief read, 13 sources cited, none after 2026-11-14 | 2 ad results recomputed, 1 analyzed test checked, 1 proposed test checked | funded ad_139 $130, $0 open; ad_139 10.87% <= 12%; value order inside every cap reproduces the split |
| case_542 | PASS | general | brief read, 9 sources cited, none after 2026-10-25 | 2 ad results recomputed | funded ad_108 $140, $0 open; ad_108 0% <= 2%; value order inside every cap reproduces the split |
| case_543 | PASS | breakdown | brief read, 13 sources cited, none after 2026-11-20 | 2 ad results recomputed | funded ad_85 $120, $0 open; ad_85 7.38% <= 10%; value order inside every cap reproduces the split |
| case_544 | PASS | current_capacity | brief read, 11 sources cited, none after 2026-07-15 | 2 ad results recomputed | funded ad_117 $150, $0 open; ad_117 7.41% <= 10%; value order inside every cap reproduces the split |
| case_545 | PASS | minimum_outcomes | brief read, 8 sources cited, none after 2026-10-14 | 2 ad results recomputed | funded ad_98 $65, $65 open; ad_98 7.95% <= 10%; value order inside every cap reproduces the split |
| case_546 | PASS | planning_deck | brief read, 13 sources cited, none after 2026-03-12 | 3 ad results recomputed | funded ad_29 $72; ad_29 $35, $38 open; ad_29 8.51%, ad_29 5.88% <= 10%; value order inside every cap reproduces the split |
| case_547 | PASS | breakdown | brief read, 15 sources cited, none after 2026-06-20 | 4 ad results recomputed | funded ad_124 $155, $0 open; ad_124 5% <= 8%; value order inside every cap reproduces the split |
| case_548 | PASS | reported_discrepancy | brief read, 11 sources cited, none after 2026-02-06 | 2 ad results recomputed | funded ad_113 $145, $0 open; ad_113 7.29% <= 10%; value order inside every cap reproduces the split |
| case_550 | PASS | ab_review | brief read, 11 sources cited, none after 2026-12-19 | 2 ad results recomputed, 1 analyzed test checked | funded ad_145 $125, $0 open; ad_145 5.36% <= 6%; value order inside every cap reproduces the split |
| case_551 | PASS | general | brief read, 9 sources cited, none after 2026-10-10 | 2 ad results recomputed | funded ad_136 $125, $0 open; ad_136 10% <= 12%; value order inside every cap reproduces the split |
| case_552 | PASS | planning_deck | brief read, 13 sources cited, none after 2026-09-16 | 3 ad results recomputed | funded ad_63 $70; ad_64 $35, $35 open; ad_63 2.56%, ad_64 1.89% <= 5%; value order inside every cap reproduces the split |
| case_553 | PASS | general | brief read, 9 sources cited, none after 2026-11-15 | 2 ad results recomputed | funded ad_139 $130, $0 open; ad_139 12% <= 12%; value order inside every cap reproduces the split |
| case_554 | PASS | reported_discrepancy | brief read, 12 sources cited, none after 2026-02-06 | 2 ad results recomputed | funded ad_114 $145, $0 open; ad_114 7% <= 10%; value order inside every cap reproduces the split |
| case_555 | PASS | minimum_outcomes | brief read, 8 sources cited, none after 2026-09-15 | 2 ad results recomputed | funded ad_64 $70, $70 open; ad_64 2% <= 5%; value order inside every cap reproduces the split |
| case_556 | PASS | planning_deck | brief read, 13 sources cited, none after 2026-03-12 | 3 ad results recomputed | funded ad_28 $72; ad_29 $35, $38 open; ad_28 8.06%, ad_29 5.88% <= 10%; value order inside every cap reproduces the split |
| case_557 | PASS | current_capacity | brief read, 11 sources cited, none after 2026-12-17 | 2 ad results recomputed | funded ad_51 $62, $63 open; ad_51 5.56% <= 8%; value order inside every cap reproduces the split |
| case_559 | PASS | minimum_outcomes | brief read, 8 sources cited, none after 2026-12-16 | 2 ad results recomputed | funded ad_51 $62, $63 open; ad_51 5.68% <= 8%; value order inside every cap reproduces the split |
| case_561 | PASS | ab_review | brief read, 11 sources cited, none after 2026-12-19 | 2 ad results recomputed, 1 analyzed test checked | funded ad_67 $145, $0 open; ad_67 7.29% <= 8%; value order inside every cap reproduces the split |
| case_562 | PASS | general | brief read, 9 sources cited, none after 2026-01-17 | 2 ad results recomputed | funded ad_54 $130, $0 open; ad_54 20% <= 20%; value order inside every cap reproduces the split |
| case_565 | PASS | assignment_audit | brief read, 14 sources cited, none after 2026-08-28 | 2 ad results recomputed, 1 analyzed test checked | funded ad_184 $120, $0 open; ad_184 8.77% <= 10%; value order inside every cap reproduces the split |
| case_567 | PASS | current_capacity | brief read, 11 sources cited, none after 2026-11-05 | 2 ad results recomputed | funded ad_37 $155, $0 open; ad_37 4.6% <= 8%; value order inside every cap reproduces the split |
| case_568 | PASS | minimum_outcomes | brief read, 7 sources cited, none after 2026-12-16 | 2 ad results recomputed | funded ad_09 $125, $0 open; ad_09 2.96% <= 6%; value order inside every cap reproduces the split |
| case_569 | PASS | signed_unit_value | brief read, 7 sources cited, none after 2026-12-16 | 2 ad results recomputed | funded ad_51 $125, $0 open; ad_51 4.84% <= 8%; value order inside every cap reproduces the split |
| case_570 | PASS | placement_handoff | brief read, 17 sources cited, none after 2026-06-04 | 2 ad results recomputed, 1 proposed test checked | funded ad_12 $130, $0 open; ad_12 6.52% <= 10%; ad_13 skipped, it does not show what the placement requires |
| case_571 | PASS | launch_review | brief read, 12 sources cited, none after 2026-12-09 | 2 ad results recomputed, 1 proposed test checked | funded ad_23 $67, $68 open; ad_23 6.06% <= 8%; value order inside every cap reproduces the split |
| case_572 | PASS | placement_cue | brief read, 10 sources cited, none after 2026-08-27 | 2 ad results recomputed, 1 proposed test checked | funded ad_131 $120, $0 open; ad_131 7.84% <= 10%; ad_132 skipped, it does not show what the placement requires |
| case_573 | PASS | past_reference | brief read, 12 sources cited, none after 2026-02-08 | 2 ad results recomputed | funded ad_113 $145, $0 open; ad_113 7.32% <= 10%; value order inside every cap reproduces the split |
| case_574 | PASS | current_capacity | brief read, 11 sources cited, none after 2026-05-14 | 2 ad results recomputed | funded ad_33 $150, $0 open; ad_33 5.71% <= 10%; value order inside every cap reproduces the split |
| case_575 | PASS | planning_deck | brief read, 13 sources cited, none after 2026-05-14 | 3 ad results recomputed | funded ad_34 $75; ad_34 $35, $40 open; ad_34 8.51%, ad_34 7.76% <= 10%; value order inside every cap reproduces the split |
| case_576 | PASS | current_capacity | brief read, 11 sources cited, none after 2026-04-08 | 2 ad results recomputed | funded ad_61 $67, $68 open; ad_61 9.21% <= 12%; value order inside every cap reproduces the split |
| case_577 | PASS | general | brief read, 9 sources cited, none after 2026-12-20 | 2 ad results recomputed | funded ad_51 $125, $0 open; ad_51 6% <= 8%; value order inside every cap reproduces the split |
| case_578 | PASS | launch_review | brief read, 12 sources cited, none after 2026-10-21 | 2 ad results recomputed, 1 proposed test checked | funded ad_108 $70, $70 open; ad_108 0% <= 2%; value order inside every cap reproduces the split |
| case_579 | PASS | placement_handoff | brief read, 14 sources cited, none after 2026-02-20 | 2 ad results recomputed, 1 analyzed test checked, 1 proposed test checked | funded ad_210 $140, $0 open; ad_210 5.88% <= 8%; ad_211 skipped, it does not show what the placement requires |
| case_580 | PASS | general | brief read, 9 sources cited, none after 2026-07-05 | 2 ad results recomputed | funded ad_82 $160, $0 open; ad_82 8% <= 10%; value order inside every cap reproduces the split |
| case_581 | PASS | placement_cue | brief read, 10 sources cited, none after 2026-12-18 | 2 ad results recomputed, 1 proposed test checked | funded ad_67 $145, $0 open; ad_67 5% <= 8%; ad_68 skipped, it does not show what the placement requires |
| case_582 | PASS | past_reference | brief read, 13 sources cited, none after 2026-05-23 | 2 ad results recomputed | funded ad_72 $150, $0 open; ad_72 7.5% <= 10%; value order inside every cap reproduces the split |
| case_584 | PASS | planning_deck | brief read, 13 sources cited, none after 2026-03-25 | 3 ad results recomputed | funded ad_42 $80; ad_42 $35, $45 open; ad_42 6.25%, ad_42 7.25% <= 10%; value order inside every cap reproduces the split |
| case_585 | PASS | planning_deck | brief read, 13 sources cited, none after 2026-07-15 | 3 ad results recomputed | funded ad_118 $75; ad_118 $35, $40 open; ad_118 6.67%, ad_118 7.28% <= 10%; value order inside every cap reproduces the split |
| case_586 | PASS | fixed_block | brief read, 11 sources cited, none after 2026-04-24 | 2 ad results recomputed | funded ad_75 $139, $16 open; ad_75 15.66% <= 18%; recomputed the best complete booking |
| case_587 | PASS | past_reference | brief read, 13 sources cited, none after 2026-04-11 | 2 ad results recomputed | funded ad_58 $135, $0 open; ad_58 10.42% <= 12%; value order inside every cap reproduces the split |
| case_588 | PASS | placement_handoff | brief read, 14 sources cited, none after 2026-09-25 | 2 ad results recomputed, 1 analyzed test checked, 1 proposed test checked | funded ad_218 $125, $0 open; ad_218 7.14% <= 10%; ad_219 skipped, it does not show what the placement requires |
| case_589 | PASS | current_capacity | brief read, 11 sources cited, none after 2026-12-17 | 2 ad results recomputed | funded ad_50 $125, $0 open; ad_50 5.19% <= 8%; value order inside every cap reproduces the split |
| case_590 | PASS | general | brief read, 9 sources cited, none after 2026-08-29 | 2 ad results recomputed | funded ad_131 $120, $0 open; ad_131 10% <= 10%; value order inside every cap reproduces the split |
| case_591 | PASS | planning_deck | brief read, 13 sources cited, none after 2026-06-18 | 3 ad results recomputed | funded ad_124 $77; ad_124 $35, $43 open; ad_124 5.56%, ad_124 4.55% <= 8%; value order inside every cap reproduces the split |
| case_592 | PASS | priced_test | brief read, 13 sources cited, none after 2026-04-22 | 3 ad results recomputed, 1 proposed test checked | funded ad_75 $69; ad_76 $78, $57 open; ad_75 16%, ad_76 15.22% <= 18%; value order inside every cap reproduces the split |
| case_593 | PASS | breakdown | brief read, 13 sources cited, none after 2026-11-14 | 2 ad results recomputed | funded ad_139 $130, $0 open; ad_139 10.22% <= 12%; value order inside every cap reproduces the split |
| case_595 | PASS | placement_cue | brief read, 11 sources cited, none after 2026-05-21 | 2 ad results recomputed, 1 proposed test checked | funded ad_71 $150, $0 open; ad_71 7.69% <= 10%; ad_72 skipped, it does not show what the placement requires |
| case_596 | PASS | assignment_audit | brief read, 13 sources cited, none after 2026-03-27 | 2 ad results recomputed, 1 analyzed test checked, 1 proposed test checked | funded ad_41 $160, $0 open; ad_41 8.7% <= 10%; value order inside every cap reproduces the split |
| case_597 | PASS | minimum_outcomes | brief read, 8 sources cited, none after 2026-12-16 | 2 ad results recomputed | funded ad_11 $62, $63 open; ad_11 3.54% <= 6%; value order inside every cap reproduces the split |
| case_598 | PASS | priced_test | brief read, 13 sources cited, none after 2026-05-13 | 3 ad results recomputed, 1 proposed test checked | funded ad_33 $60; ad_34 $82, $65 open; ad_33 6.38%, ad_34 6.82% <= 10%; value order inside every cap reproduces the split |
| case_599 | PASS | placement_cue | brief read, 10 sources cited, none after 2026-04-09 | 2 ad results recomputed, 1 proposed test checked | funded ad_58 $135, $0 open; ad_58 9.68% <= 12%; ad_61 skipped, it does not show what the placement requires |
| case_600 | PASS | draft_question | brief read, 14 sources cited, none after 2026-09-15 | 3 ad results recomputed, 1 proposed test checked | funded ad_63 $50; ad_64 $80, $10 open; ad_63 2.8%, ad_64 2.65% <= 5%; value order inside every cap reproduces the split |
| case_601 | PASS | peer_reference | brief read, 14 sources cited, none after 2026-06-06 | 2 ad results recomputed, 1 proposed test checked | funded ad_13 $130, $0 open; ad_13 6.52% <= 10%; value order inside every cap reproduces the split |
| case_602 | PASS | breakdown | brief read, 13 sources cited, none after 2026-08-28 | 2 ad results recomputed | funded ad_131 $120, $0 open; ad_131 4.88% <= 10%; value order inside every cap reproduces the split |
| case_603 | PASS | breakdown | brief read, 13 sources cited, none after 2026-12-19 | 2 ad results recomputed | funded ad_67 $145, $0 open; ad_67 5.35% <= 8%; value order inside every cap reproduces the split |
| case_604 | PASS | reported_discrepancy | brief read, 13 sources cited, none after 2026-05-21 | 2 ad results recomputed | funded ad_71 $150, $0 open; ad_71 6.67% <= 10%; value order inside every cap reproduces the split |
| case_605 | PASS | planning_deck | brief read, 13 sources cited, none after 2026-12-17 | 3 ad results recomputed | funded ad_68 $72; ad_68 $35, $38 open; ad_68 5.45%, ad_68 5.88% <= 8%; value order inside every cap reproduces the split |
| case_606 | PASS | past_reference | brief read, 12 sources cited, none after 2026-12-20 | 2 ad results recomputed | funded ad_50 $125, $0 open; ad_50 4.44% <= 8%; value order inside every cap reproduces the split |
| case_607 | PASS | past_reference | brief read, 13 sources cited, none after 2026-11-08 | 2 ad results recomputed | funded ad_37 $155, $0 open; ad_37 5.41% <= 8%; value order inside every cap reproduces the split |
| case_608 | PASS | breakdown | brief read, 15 sources cited, none after 2026-03-14 | 4 ad results recomputed | funded ad_29 $145, $0 open; ad_29 7.47% <= 10%; value order inside every cap reproduces the split |
| case_609 | PASS | minimum_outcomes | brief read, 8 sources cited, none after 2026-11-11 | 2 ad results recomputed | funded ad_140 $65, $65 open; ad_140 9.82% <= 12%; value order inside every cap reproduces the split |
| case_610 | PASS | placement_cue | brief read, 10 sources cited, none after 2026-06-19 | 2 ad results recomputed, 1 proposed test checked | funded ad_123 $155, $0 open; ad_123 5% <= 8%; ad_124 skipped, it does not show what the placement requires |
| case_611 | PASS | breakdown | brief read, 15 sources cited, none after 2026-10-09 | 4 ad results recomputed | funded ad_135 $125, $0 open; ad_135 10.34% <= 12%; value order inside every cap reproduces the split |
| case_612 | PASS | placement_handoff | brief read, 20 sources cited, none after 2026-03-13 | 2 ad results recomputed, 1 analyzed test checked, 1 proposed test checked | funded ad_197 $145, $0 open; ad_197 6.45% <= 10%; ad_196 skipped, it does not show what the placement requires |
| case_613 | PASS | single_edit_claim | brief read, 11 sources cited, none after 2026-02-07 | 2 ad results recomputed, 1 analyzed test checked, 1 proposed test checked | funded ad_180 $145, $0 open; ad_180 9.38% <= 10%; value order inside every cap reproduces the split |
| case_614 | PASS | placement_handoff | brief read, 20 sources cited, none after 2026-12-11 | 2 ad results recomputed | funded ad_21 $116, $19 open; ad_21 5% <= 8%; ad_23 skipped, it does not show what the placement requires |
| case_617 | PASS | current_capacity | brief read, 11 sources cited, none after 2026-09-24 | 2 ad results recomputed | funded ad_92 $125, $0 open; ad_92 7.41% <= 10%; value order inside every cap reproduces the split |
| case_618 | PASS | draft_question | brief read, 14 sources cited, none after 2026-03-24 | 3 ad results recomputed, 1 proposed test checked | funded ad_41 $95; ad_42 $65, $0 open; ad_41 5.56%, ad_42 6.67% <= 10%; value order inside every cap reproduces the split |
| case_619 | PASS | minimum_outcomes | brief read, 8 sources cited, none after 2026-07-01 | 2 ad results recomputed | funded ad_82 $80, $80 open; ad_82 7.53% <= 10%; value order inside every cap reproduces the split |
| case_620 | PASS | planning_deck | brief read, 13 sources cited, none after 2026-09-16 | 3 ad results recomputed | funded ad_64 $70; ad_64 $35, $35 open; ad_64 2.61%, ad_64 1.89% <= 5%; value order inside every cap reproduces the split |
| case_621 | PASS | minimum_outcomes | brief read, 7 sources cited, none after 2026-11-17 | 2 ad results recomputed | funded ad_85 $120, $0 open; ad_85 7.08% <= 10%; value order inside every cap reproduces the split |
| case_622 | PASS | current_capacity | brief read, 11 sources cited, none after 2026-10-15 | 2 ad results recomputed | funded ad_97 $130, $0 open; ad_97 6.12% <= 10%; value order inside every cap reproduces the split |
| case_624 | PASS | breakdown | brief read, 13 sources cited, none after 2026-07-17 | 2 ad results recomputed | funded ad_117 $150, $0 open; ad_117 7.62% <= 10%; value order inside every cap reproduces the split |
| case_625 | PASS | placement_handoff | brief read, 13 sources cited, none after 2026-04-24 | 2 ad results recomputed, 1 proposed test checked | funded ad_76 $128, $27 open; ad_76 14.29% <= 18%; ad_75 skipped, it does not show what the placement requires |
| case_626 | PASS | fixed_block | brief read, 11 sources cited, none after 2026-07-03 | 2 ad results recomputed | funded ad_81 $160, $0 open; ad_81 8% <= 10%; recomputed the best complete booking |
| case_627 | PASS | placement_handoff | brief read, 20 sources cited, none after 2026-11-13 | 2 ad results recomputed, 1 analyzed test checked, 1 proposed test checked | funded ad_203 $130, $0 open; ad_203 8.16% <= 12%; ad_202 skipped, it does not show what the placement requires |
| case_628 | PASS | draft_question | brief read, 14 sources cited, none after 2026-07-01 | 3 ad results recomputed, 1 proposed test checked | funded ad_81 $60; ad_82 $90, $10 open; ad_81 6.67%, ad_82 7.89% <= 10%; value order inside every cap reproduces the split |
| case_629 | PASS | current_capacity | brief read, 11 sources cited, none after 2026-04-23 | 2 ad results recomputed | funded ad_76 $77, $78 open; ad_76 15.07% <= 18%; value order inside every cap reproduces the split |
| case_631 | PASS | draft_question | brief read, 14 sources cited, none after 2026-10-14 | 3 ad results recomputed, 1 proposed test checked | funded ad_97 $80; ad_98 $50, $0 open; ad_97 7.69%, ad_98 6.76% <= 10%; value order inside every cap reproduces the split |
| case_632 | PASS | single_edit_claim | brief read, 10 sources cited, none after 2026-04-25 | 2 ad results recomputed, 1 analyzed test checked | funded ad_168 $155, $0 open; ad_168 17.14% <= 18%; value order inside every cap reproduces the split |
| case_634 | PASS | minimum_outcomes | brief read, 7 sources cited, none after 2026-11-04 | 2 ad results recomputed | funded ad_37 $155, $0 open; ad_37 6.19% <= 8%; value order inside every cap reproduces the split |
| case_635 | PASS | minimum_outcomes | brief read, 7 sources cited, none after 2026-11-11 | 2 ad results recomputed | funded ad_139 $130, $0 open; ad_139 10.53% <= 12%; value order inside every cap reproduces the split |
| case_638 | PASS | address_check | brief read, 15 sources cited, none after 2026-05-22 | 2 ad results recomputed, 1 analyzed test checked | funded ad_188 $150, $0 open; ad_188 8.41% <= 10%; value order inside every cap reproduces the split |
| case_639 | PASS | address_check | brief read, 13 sources cited, none after 2026-05-22 | 2 ad results recomputed, 1 analyzed test checked | funded none, $150 open; no option qualifies; nothing can run, the image prints another store's address |
| case_640 | PASS | language_test | brief read, 10 sources cited, none after 2026-11-20 | 2 ad results recomputed, 1 analyzed test checked | funded ad_189 $120, $0 open; ad_189 9.09% <= 10%; value order inside every cap reproduces the split |
| case_641 | PASS | language_test | brief read, 11 sources cited, none after 2026-11-20 | 2 ad results recomputed, 1 analyzed test checked, 1 proposed test checked | funded ad_190 $120, $0 open; ad_190 8.85% <= 10%; value order inside every cap reproduces the split |
| case_642 | PASS | bounded_rate | brief read, 10 sources cited, none after 2026-10-24 | 2 ad results recomputed, 1 analyzed test checked | funded ad_191 $140, $0 open; ad_191 2% at worst <= 2%; value order inside every cap reproduces the split |
| case_643 | PASS | bounded_rate | brief read, 10 sources cited, none after 2026-10-24 | 2 ad results recomputed, 1 analyzed test checked | funded ad_107 $140, $0 open; ad_107 0.99% <= 2%; value order inside every cap reproduces the split |
