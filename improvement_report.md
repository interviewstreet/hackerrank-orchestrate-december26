# Campaign allocation audit | 13 December 2026

## Findings

All 500 API-generated rows have matching case IDs, scored traces and verdicts. The revised evaluator reports 465 PASS, 35 NEEDS_REVIEW and zero FAIL. These are internal checks. HackerRank has not graded these files. The evaluator changed, so the 93 additional passes do not measure a 93-case improvement in prediction accuracy.

| Phase | PASS | NEEDS_REVIEW | FAIL | Interpretation |
| --- | ---: | ---: | ---: | --- |
| 1. Original audit | 372 | 128 | 0 | Original evaluator reproduced |
| 2. Assignment audit | 372 | 128 | 0 | Isolated replay with the original visual observations and evaluator |
| 3. Media review | 372 | 128 | 0 | New screen, original evaluator |
| 4. Budget search | 372 | 128 | 0 | Same counts after correcting a negated SKU condition |
| 5. First schedule pass | 372 | 128 | 0 | Later review identified missing overlay schedules |
| 6. Independent checks | 422 | 78 | 0 | First evidence-based comparison audit |
| 7. Regression review | 465 | 35 | 0 | Final checks after explicit creative conflicts and date corrections |
| 8. Packaged evaluation | 465 | 35 | 0 | Archived report and traces |

An intermediate visual check yielded 454/46/0. An expanded approval check briefly reported 413/35/52. Inspection showed the new matcher interpreted ordinary signed spend clearance as a requirement to verify artwork. It now checks actual media restrictions. The change retained a negative test for a deleted approval record. All 372 original passes still pass. Of 128 previously flagged cases, 93 pass the updated checks. No official score is inferred.

## Allocation effects and unresolved cases

- Of 52 original full holds, 45 now have supported allocations totaling $6,097 across separate requests. Seven remain fully held. One earlier funded decision changed creative, bringing total allocation changes to 46. No case ID controls an allocation. The original files remain in submission/.
- In case_457 both Nashik captions are eligible for the signed top-76% crop. The treatment has 81 confirmed outcomes at $4.35 each and 27/321 invalid codes. The lower observed cost supports ad_167. The audit does not establish randomization or the isolated effect of the opening.
- Of the 46 changed decisions, 32 pass. The other 14 have a pending visual check for an alternative. No uncleared creative receives spend.
- The remaining full holds are case_75 (a team-level breakdown is unconfirmed), case_429 (independent routing checks), case_451 (unboxing or gift language unclear), case_470 (whole-booking economics), case_513 (8.91% cancellations versus an 8% ceiling), case_595 (store address conflict) and case_639 (full image locked with a conflicting address).
- The 35 outstanding reviews cover 19 incomplete placement decisions, 12 comparisons with incomplete measurement and four with contaminated rosters. Cases can have an admissible rollout even when an alternative or a causal conclusion remains unresolved.

## Systematic weaknesses and changes

### Attribution

The original evaluation flagged every completed comparison. The new audit checks 96 comparisons against actual assignment notes, delivery membership and settled reports. It found 59 without positive exclusivity evidence, 12 without established randomization, 12 with incomplete measures, and four with evidence of contamination. Categories overlap. The comparison record lists the actual catalog and playback differences and keeps risky batches separate. The agent does not credit single elements from uncontrolled package changes.

Thirty comparisons include two-sided Fisher sensitivity calculations on secondary counts. Interpretation requires independent binary observations, which aggregate data alone cannot guarantee. No spend decision uses these p-values. Primary outcomes lack suitable exposure denominators or variance for a reliable causal significance claim. No causal winner is declared.

### Media

The review covered 132 ad-placement checks, including shared media and text-only units. Development used local frame extraction, Tesseract and GPT-6 visual inspection of frame sheets and selected larger details. The hash cache contains observations only. Current copy, CTA, media, timestamps and placement rules determine eligibility at run time. The agent approved 65 combinations, rejected 48 and retained 19 unresolved checks. The evaluator checks the hash and playback window, and shares the placement matcher with the agent. Rechecking a cache cannot independently prove a visual description. Sampling may miss brief overlays, transitions or audio. The checks do not replace full human creative sign-off.

### Spend

The search compares greedy priority with every ordering of eligible pairs in the small release instances. No better objective value was found within this model. Signed packages use their own discrete combinations. A signed offer with a future effective date is ineligible. The agent separately checks both live-mode errors and first-attempt routing where required, uses signed values and incentives for net value, and handles bounded unresolved checkout cohorts conservatively. Historical efficiency is an assumption for incremental returns. The solution does not establish an optimal response curve.

### Test planning

There are 201 separate proposals. Twenty have prices, six have enough detail for a dated enrollment and settlement calculation. Missing prices or timing remain unverified. Three of the six can be funded and settled for the requested review. Earlier analysis incorrectly treated the rollout deadline as the only results deadline and missed two overlay schedules. The final CSV carries both dates. Do not rely on the test to authorize the earlier rollout.

| Request | Cost | Settles | Client review | Conclusion |
| --- | ---: | --- | --- | --- |
| case_50 | $50 | Jan 31 | Jan 31 | Fits, after Jan 30 rollout decision |
| case_88 | $50 | Jan 31 | Jan 31 | Short by $33 |
| case_138 | $46 | Dec 13 | Dec 13 | Fits, after Dec 11 rollout decision |
| case_426 | $46 | Dec 14 | Dec 13 | Postpone review or obtain earlier clearance |
| case_433 | $22 | Feb 25 | Feb 25 | Accelerated slot fits |
| case_459 | $28 | Feb 26 | Feb 25 | Standard slot is late. Accelerated inventory needs three more people per arm |

### Regression and usage

All 37 worked allocations match. The sample comparison identifiers match 9/9 and creative identifiers and element labels match 7/7. Evidence reference overlap is 741 of 949 predictions and 741 of 752 reference citations, giving 78.1% precision and 98.5% recall. Some extra references describe eligibility and rejected alternatives. More citations can still obscure relevant evidence. Sample agreement does not establish correctness on unseen requests.

The four safety tests and ten evidence tests passed. They cover invalid model data, quota handling, forged trial dates and outcomes, future report mutations, missing references and approvals, unsupported winner language, malformed arrays, budget overrun and guardrail boundaries. The tests use representative fixtures and cannot rule out every false natural-language claim. No hosted API was called during the final full scoring run. Development vision usage is outside the run and its token cost is unavailable. See usage_report.md.

## Supporting files

failure_analysis.csv tracks all 128 initial reviews. allocation_changes.csv lists the 46 changes. hold_review.csv covers all original holds. all_cases.csv lists limits and economic inputs. comparison_audit.csv records the assignment and measurement findings. creative_review.csv lists the media conditions and observations. test_feasibility.csv separates test proposals from rollout spending.

The development transcript is incomplete. The supplied hosted reconstructions were excluded from the new agent-trace archive. Only the supplied retrospective participant log was available there. The outer log includes historical and current project entries. The active Codex session must be closed before its genuine rollout is eligible for collection. No upload or submission was performed.

## Reproduction and archive check

A second extraction used a clean OCR cache and the same kickoff inputs. The CSV and both reports matched byte for byte. OCR strings differed in 288 traces. A structured comparison after dropping only the OCR text showed that all other fields matched, including verdicts, sampled-frame descriptions, financial inputs and allocation rows. The supplied traces come from the original scored run. OCR is advisory and insufficient for approval by itself. The archive also includes a blank optional runtime settings example.

The three local files passed size and integrity checks. The remote MCP reports all slots empty. No upload or final submission was attempted.
