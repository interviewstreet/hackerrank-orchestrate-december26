# Run monitoring

Run: `marketing_requests.csv`. Status: **Healthy**.

Written by `monitor.py` from the output, the traces and the model call log. It shows whether the agent is working normally. It does not show whether the answers are right, which is the evaluator's job.

| Status | Signal | This run | Alarm above | Examples |
| --- | --- | --- | --- | --- |
| ok | Requests without exactly one answer and one trace | 0 of 500 | 0 |  |
| ok | Plans where funded plus open money is not the budget | 0 of 500 | 0 |  |
| ok | Funded ads that fail or lack the limit check | 0 of 500 | 0 |  |
| ok | Answers that differ from their trace | 0 of 500 | 0 |  |
| ok | Requests no model read | 0 of 500 (0.0%) | 2% |  |
| ok | Requests where the two readers split | 33 of 500 (6.6%) | 12% | case_107, case_111, case_141, case_216, case_218 |
| ok | Signed conditions the models read past | 9 of 500 (1.8%) | 5% | case_426, case_433, case_451, case_452, case_456 |
| ok | Stated facts filled by pattern | 27 of 500 (5.4%) | 12% | case_132, case_157, case_160, case_221, case_229 |
| ok | Chosen analysis could not run | 0 of 500 (0.0%) | 1% |  |
| ok | Requests handled by the general analysis | 36 of 500 (7.2%) | 15% | case_111, case_116, case_141, case_147, case_151 |
| ok | Creative checks where vision and written facts differ | 7 of 124 (5.6%) | 15% | case_157, case_397, case_407, case_572, case_595 |
| ok | Creative checks no model viewed | 0 of 124 (0.0%) | 15% |  |
| ok | Explanations where code restored a sentence | 76 of 500 (15.2%) | 25% | case_100, case_107, case_113, case_121, case_122 |
| ok | Explanations left as the full rules draft | 1 of 500 (0.2%) | 2% | case_275 |
| ok | Money left open | $7082 of $70136 (10.1%) | 30% |  |
| ok | Requests with text that tries to instruct the agent | 0 of 500 (0.0%) | 0% |  |
| ok | Results not settled at the cutoff | 43 of 1107 (3.9%) | 20% | case_118, case_128, case_129, case_139, case_189 |
| ok | Plans where the second AI chose other ads | 44 of 500 (8.8%) | 15% | case_135, case_153, case_156, case_182, case_191 |
| ok | Plans without a second opinion | 0 of 500 (0.0%) | 2% |  |
| ok | Creative ideas no model wrote | 6 of 142 (4.2%) | 10% | case_233, case_331, case_494, case_599, case_601 |
| ok | Model cost per request at list price | $0.00241 | $0.003 |  |

## What to do when an alarm goes off

| Signal | Action |
| --- | --- |
| Requests without exactly one answer and one trace | Rerun the missing cases before sending anything. |
| Plans where funded plus open money is not the budget | Hold the plans. Check planner.py and the request file. |
| Funded ads that fail or lack the limit check | Hold those plans. Check the secondary reports for the scope. |
| Answers that differ from their trace | Hold the plans. The CSV was changed or mixed with another run. |
| Requests no model read | Check the Gemini key, quota and status page. Patterns answered these. |
| Requests where the two readers split | Read ten split cases. New request wording may need a prompt change. |
| Signed conditions the models read past | Code enforced them. Add the missed wording to interpret.md. |
| Stated facts filled by pattern | Models are leaving out facts. Check the reply format and model version. |
| Chosen analysis could not run | Read the route step for the error. A record or fact is missing. |
| Requests handled by the general analysis | A new kind of request may have appeared. Consider a new handler. |
| Creative checks where vision and written facts differ | Look at the media. New creatives may lack written facts. |
| Creative checks no model viewed | Check media paths and the vision quota. |
| Explanations where code restored a sentence | The model is dropping needed sentences. Review select_sentences.md. |
| Explanations left as the full rules draft | Check the explanation model. Answers are still safe, only longer. |
| Money left open | Check for late reports, or caps that were cut. |
| Requests with text that tries to instruct the agent | Read the flagged text and find out who wrote it. Plans ignore it. |
| Results not settled at the cutoff | Reports may be arriving late. Check the publishing feed. |
| Plans where the second AI chose other ads | Have a person read those cases. The trace step second_opinion gives the AI's reason. |
| Plans without a second opinion | Check the Gemini key and quota. The plans stand, but nobody compared them. |
| Creative ideas no model wrote | Read the refusals in agent/library/ideas.json, then check the quota and ideate.md. A plain line from the ad stood in. |
| Model cost per request at list price | Check for repeated calls and lost cache in agent/library. |

The limits were set by hand from one run of 500 requests. There is no live history behind them yet.
