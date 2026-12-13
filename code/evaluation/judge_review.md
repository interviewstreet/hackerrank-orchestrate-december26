**Follow-up on the marked-down cases.** The coding agent went through all 17 on 2026-12-13. No person has reviewed them.

- An earlier grading marked many explanations down because the creative idea was only in the plan columns. That was a fair point, so the idea is now the last line of the explanation.
- Most of the rest question a correct statement. In case_389 the cheaper ad misses the 75% floor. In case_490 the test costs 2 × $28 = $56 against $41 left. In case_570 the caption-only rule is in the signed note.
- Two points are partly fair and were left as they are. Case_352 gives the switching rule only in `comparisons_json`. Case_494 uses a line already in the ad, because no model idea passed the checks, so its link to the other brand is weak.

**Judging was tried more than once.** The first version, with `gemini-3-flash-preview`, gave full marks to 191 of 210. It saw only the metrics, so it marked down answers for ideas, tests and records it had not been shown. The fact sheet now holds the other columns of the row, and the prompt says so. A trial of `gemma-4-31b-it` on 20 cases agreed with the new setup but hit the free-tier limit. The table above is the final version on all 500. The judge is a small model, and the planted mistakes it missed show that a full mark is not proof.
