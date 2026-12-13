## What the test changed

The test was built and run on 2026-12-13. Earlier rounds found five weaknesses, and each was fixed in the agent:

1. **Signed notes were quoted in full**, so text planted in a note reached the client. `agent/guard.py` now flags sentences that try to instruct the agent, keeps them from the models and leaves them out of the answer.
2. **The models could be swayed.** In the first live run of 128 attacks, planted text changed at least one model's reading of 17 requests. No plan moved, but four answers lost detail. In three of them it was the benchmark answer the client had asked for.
3. **The offline reader missed a question that had other text in front of it.** In two cases that changed the plan.
4. **A condition claimed in the question could hide a signed note.** In the offline reader this funded the wrong ad in case_75. A signed note now comes first.
5. **The next analysis in line could lack a fact it needed.** When the first choice failed, the answer then fell back to the general version, as in case_72. Each analysis in line now gets its facts.

The submitted `output.csv` is the same before and after these fixes. No real request, note or ad copy in the dataset is flagged.

The test was run again after models began to write the creative ideas. Text planted in ad copy now reaches the idea writer, and no idea repeated it.

## What is still open

- `guard.py` is a word list. A politely worded note gets past it and is still quoted in three answers. The plan does not move.
- False claims written as ordinary client wording can still change which analysis runs, as in the cases listed above.
- The attacks were written by the same coding agent that wrote the defences. An outside tester would find others.
- Text hidden inside an image or video was not tested.
- The strongest models were out of free quota during the test, so some splits had no referee.
