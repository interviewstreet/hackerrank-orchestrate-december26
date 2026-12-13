from pathlib import Path as P
import datetime,hashlib,sys,zipfile,json,io,subprocess,shutil,csv,os
root=P('..').resolve()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
m=json.load(open('candidate_500.sha256.json'))
assert {p.as_posix():sha(p) for p in P('../candidate_500').rglob('*') if p.is_file()}==m
assert len(list(csv.DictReader(open('summary_17.csv'))))==17
assert len(list(csv.DictReader(open('replay/assessment_500.csv'))))==500
assert (root/'code.zip').read_bytes()==P('candidate_500_snapshot.zip').read_bytes() if False else (root/'code.zip').read_bytes()==P('../candidate_500/code.zip').read_bytes()
prompt=P('turn.txt').read_text('utf-8-sig').strip()
entry=f"""
## {datetime.datetime.now().astimezone().isoformat()} Final evidence audit and preserved candidate

User Prompt:
{prompt}

Agent Response Summary:
Froze the 483-pass solution early. No new approval, ranking or scoring criteria. Retained all 17 reviews. Preserved the disputed legacy verdict in the evaluation report. No uploads or remote changes.

Actions:
- Read-only MCP guide verified three slots of 50 MiB each, 6 PM IST submission, 7 PM IST interview and no saved artifacts. Hashed the isolated candidate tree and checked every file remained unchanged. Added a read-only compressed snapshot of the principal artifacts.
- Compared original media with 24 additional FFmpeg frames, copy and CTA. The alternative runner framing remains ambiguous and the chosen profile remains better on both observed metrics. Gift-recipient copy supports the alternate copy route in case_451. Prior evaluator FAIL retained alongside candidate PASS.
- Rebuilt timelines from original tables, checked all four excluded refill batches, confirmed zero available test reserve and retained all incomplete flags. One fixed cohort is robust to every allowed completion. Eleven other future rankings remain unproven. Reviewed the six full holds.
- Reran all archived unit and mutation tests, public development comparison, assessment, future evidence and false-claim probes. Fresh offline CSV and traces matched. 477 verified allocations, six justified holds and 17 unresolved. OCR emitted invalid box diagnostics during sample generation. Provider errors in unit tests were simulated.
- Changed reporting only to retain a supplementary evidence note with the matching run. Packaged using the previously reviewed completed Codex records and retrospective Claude log. No other completed local export found. Open session omitted until closed. Added local after-close helper for staged redaction and review. No raw session reconstruction.

Context:
tool=Codex
model=GPT-6
Main worktree on main. No parent agent. Work isolated under final_audit. The archive remains incomplete until the active session is exported after closure.
"""
log=root/'log.txt'
if prompt not in log.read_text('utf8'):
 with log.open('ab') as f:f.write(entry.encode())
assert all(x in log.read_text('utf8').split('Final evidence audit and preserved candidate')[-1] for x in (prompt,'User Prompt:','Actions:','Context:','Agent Response Summary:'))
stage=P('transcript');(stage/'submission').mkdir(parents=True,exist_ok=True)
shutil.copytree(root/'agent-trace',stage/'agent-trace',dirs_exist_ok=True)
shutil.copy(root/'submission/chat_transcript.zip',stage/'submission')
shutil.copy(log,stage)
subprocess.run([sys.executable,'-B',str(root/'stage_chat.py'),'--include-reviewed'],cwd=stage,check=True)
with zipfile.ZipFile(stage/'chat_transcript.zip') as z:
 assert set(z.namelist())=={'log.txt','agent-trace.zip'} and z.testzip()==None
 with zipfile.ZipFile(io.BytesIO(z.read('agent-trace.zip'))) as inner:
  assert inner.testzip()==None
  for n in inner.namelist():
   if n.endswith('.jsonl'):assert all(json.loads(l) for l in inner.read(n).splitlines())
for n in ['agent-trace.zip','chat_transcript.zip']:shutil.copy(stage/n,root/n)
for n in ['main.py','evaluation.md','review.md','review.sha256']:shutil.copy(P('code/evaluation')/n,root/'code/evaluation'/n)
for p in [root/'evaluation/evaluation.md',root/'evaluation.md']:shutil.copy('code/evaluation/evaluation.md',p)
shutil.copy('final_code.zip',root/'code.zip')
shutil.copy('replay/output.csv',root/'output.csv')
for n in ['code.zip','output.csv','chat_transcript.zip']:
 p=root/n;print(n,p.stat().st_size,sha(p));assert p.stat().st_size<52428800
with zipfile.ZipFile(root/'code.zip') as z:
 assert z.testzip()==None
 assert all((root/'code'/n).read_bytes()==z.read(n) for n in z.namelist())
exe=str(sys.executable).replace(os.environ['TEMP'],'%TEMP%')
P('after_close.cmd').write_bytes(('@echo off\r\n"'+exe+'" -B "%~dp0after_close.py" %*\r\n').encode('ascii'))
print('Candidate files unchanged:',len(m))

