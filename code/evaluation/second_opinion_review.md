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
