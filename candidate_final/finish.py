from pathlib import Path as P
import datetime,shutil,subprocess,sys,zipfile,io,hashlib
stamp=datetime.datetime.now().astimezone().isoformat()
log=P('../log.txt')
entry=f"""
## [{stamp}] Final independent evidence audit

User Prompt:
{P('prompt.txt').read_text('utf-8-sig').strip()}

Agent Response Summary:
Kept the verified candidate and prepared a separate revision. No change to allocations or verdicts. Corrected four one-line retests and clarified twelve pending comparisons. Two decisions survive the modeled alternatives. All 17 evidence gaps remain.

Actions:
- Checked the December guide through MCP, instructions, original records and briefs. Audited reporting, roster exclusions and 243 frames. Recorded evidence and sensitivity tables.
- Ran both versions, 14 tests, invariance and mutation checks. Candidate evaluator 483/17/0. Legacy evaluator 482/17/1, disputed gift copy. Fresh extraction reproduced all five files byte for byte.
- Prepared local code and transcript staging only. An earlier snapshot of this resumed conversation is excluded from the draft. Two other completed Codex exports and participant-supplied history are available. Raw Claude history unavailable. Collect this session after closure. No upload.

Context:
tool=Codex
model=GPT-6
Branch main, main worktree, no parent agent. Work under candidate_final. Scored runs offline.
"""
if 'Final independent evidence audit\n\nUser Prompt:' not in log.read_text('utf8'):
 with log.open('ab') as f:f.write(entry.encode())
s=log.read_text('utf8')
assert 'SESSION START' in s and all(x in s.split('Final independent evidence audit')[-1] for x in ['User Prompt:','Agent Response Summary:','Actions:','Context:'])
shutil.copy(log,'transcript')
subprocess.run([sys.executable,'-B',str(P('../stage_chat.py').resolve()),'--include-reviewed'],cwd='transcript',check=True)
shutil.copy('transcript/chat_transcript.zip','revised')
with zipfile.ZipFile('revised/chat_transcript.zip') as z:
 assert not z.testzip() and set(z.namelist())=={'log.txt','agent-trace.zip'}
 with zipfile.ZipFile(io.BytesIO(z.read('agent-trace.zip'))) as a:assert not a.testzip() and len(a.namelist())==3
with open('README.md','a',encoding='utf8') as f:
 f.write('\nClean extraction with the same local dependencies reproduced output.csv, traces.jsonl, usage.json, evaluation.md and usage_report.md byte for byte. See revised/assessment_500.csv for 477 verified allocations, six verified full holds and 17 unresolved decisions. All 500 budget, eligibility, cutoff and secondary checks passed. Of 201 experiments, 198 are deferred and three pass feasibility checks.\n')
for n in ['output.csv','code.zip','chat_transcript.zip']:
 p=P('revised')/n
 print(n,p.stat().st_size,hashlib.sha256(p.read_bytes()).hexdigest())

