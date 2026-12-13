"""Use only after closing the contributing conversation. No network operations."""
from pathlib import Path as P
import os,sys,json,zipfile,io,subprocess,shutil,re
root=P(__file__).resolve().parents[1]
os.chdir(root)
name='rollout-2026-12-13T15-22-04-01a26ed1-0e32-7a00-a28b-6dd07c212f4a.jsonl'
src=P(os.environ.get('CODEX_HOME') or P.home()/'.codex')/'sessions/2026/12/13'/name
if os.getenv('CODEX_THREAD_ID') and os.environ['CODEX_THREAD_ID'] in name:raise SystemExit('Close the contributing session first.')
rows=list(map(json.loads,src.open(encoding='utf8')))
assert P(rows[0]['payload']['cwd'])==root
events=[r['payload'].get('type') for r in rows if r['payload'].get('type') in ('task_started','task_complete','turn_aborted')]
assert events[-1]=='task_complete','Wait until the session is complete.'
stage=root/'final_audit'/'after_close'
target=stage/'agent-trace'/'codex'/name
if '--reviewed' not in sys.argv:
 target.parent.mkdir(parents=True,exist_ok=True)
 if target.exists():raise SystemExit('Staged copy exists. Review it before proceeding.')
 out=[]
 for r in rows:
  x=r['payload'];kind=x.get('type')
  if kind=='message' and x['role'] in ('user','assistant'):
   x['content']=[item for item in x['content'] if 'text' in item]
  elif kind in ('custom_tool_call','function_call'):pass
  elif kind in ('custom_tool_call_output','function_call_output'):
   if not isinstance(x.get('output'),str) or len(x['output'])>4000 or re.search(r'(?i)cookie|account|credential|token|secret|authorization|https?://|session|password|api.key|@',x['output']):
    x['output']='[tool output omitted for size or privacy]'
  elif kind in ('task_complete','task_started','turn_aborted'):r['payload']={'type':kind}
  else:continue
  line=json.dumps(r,ensure_ascii=False)
  line=re.sub(r'(?i)C:[\\/]+Users[\\/]+nanda','[local profile]',line)
  line=re.sub('(?i)nandaninaulaa2','[account]',line)
  line=re.sub(r'[\w+/=-]{160,}','[binary omitted]',line)
  if re.search(r'(?i)AIza[\w-]{30,}|sk-[\w-]{20,}|gh[pousr]_[a-z0-9_]{20,}|[\w.+-]+@[\w.-]+\.[a-z]{2,}|bearer\s+[\w.-]{12,}|BEGIN \w+ PRIVATE KEY',line):continue
  json.loads(line);out.append(line)
 target.write_bytes(('\n'.join(out)+'\n').encode())
 print('Check privacy and completeness in',target)
else:
 assert target.exists()
 staged=list(map(json.loads,target.open(encoding='utf8')))
 assert any(x['payload'].get('role')=='assistant' for x in staged) and any(x['payload'].get('role')=='user' for x in staged)
 shutil.copytree('agent-trace',stage/'agent-trace',dirs_exist_ok=True)
 (stage/'submission').mkdir(exist_ok=True)
 shutil.copy('submission/chat_transcript.zip',stage/'submission')
 note='\nClosed Codex export added after participant review. Internal context, binary attachments and sensitive or oversized tool data were omitted. Local profile and account were redacted.\n'
 if note not in P('log.txt').read_text('utf8'):
  with open('log.txt','ab') as f:f.write(note.encode())
 shutil.copy('log.txt',stage)
 subprocess.run([sys.executable,'-B',str(root/'stage_chat.py'),'--include-reviewed'],cwd=stage,check=True)
 with zipfile.ZipFile(stage/'chat_transcript.zip') as z:
  assert z.testzip()==None and set(z.namelist())=={'log.txt','agent-trace.zip'}
  with zipfile.ZipFile(io.BytesIO(z.read('agent-trace.zip'))) as inner:
   assert inner.testzip()==None and inner.read('agent-trace/codex/'+name)==target.read_bytes()
 assert (stage/'chat_transcript.zip').stat().st_size<52428800
 shutil.copy(target,root/'agent-trace/codex')
 for n in ['agent-trace.zip','chat_transcript.zip']:shutil.copy(stage/n,root/n)
 print('Updated local transcript only.')

