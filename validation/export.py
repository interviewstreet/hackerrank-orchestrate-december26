import json,re,os,collections
from pathlib import Path as P
root=P.home()/'.codex/sessions/2026/12/13'
target=P('agent-trace/codex');target.mkdir(parents=True,exist_ok=True)
secret=re.compile(r'(?i)(?:AIza[\w-]{30,}|sk-[\w-]{20,}|gh[pousr]_[a-z0-9_]{20,}|[\w.+-]+@[\w.-]+\.[a-z]{2,}|bearer\s+[\w.-]{12,}|-----BEGIN \w+ PRIVATE KEY|(?:password|api_key|access_token|cookie)\s*["\x27]?\s*[:=]\s*["\x27]?[^\s,]{8,}|https?://[^\s]+[?&](?:token|signature|key)=)')
def clean(s):
 if not isinstance(s,str):return s
 s=re.sub(r'(?i)C:[\\/]+Users[\\/]+nanda','[local profile]',s)
 s=re.sub(r'(?i)nandaninaulaa2','[account]',s)
 s=re.sub(r'[\w+/=-]{160,}','[binary omitted]',s)
 return '\n'.join('[sensitive line omitted]' if secret.search(line) else line for line in s.split('\n'))
for p in sorted(root.glob('rollout-*.jsonl')):
 if os.getenv('CODEX_THREAD_ID','') in p.name:continue
 rows=list(map(json.loads,p.open(encoding='utf8')))
 if P(rows[0]['payload']['cwd'])!=P.cwd() or not any(r['payload'].get('type')=='task_complete' for r in rows):continue
 if any(r['payload'].get('type')=='task_started' for r in rows[1+max(j for j,r in enumerate(rows) if r['payload'].get('type')=='task_complete'):]):continue
 out=[]
 for r in rows:
  x=r['payload'];kind=x.get('type')
  if kind=='message' and x['role'] in ('assistant','user'):
   x['content']=[{'type':item['type'],'text':clean(item['text'])} for item in x['content'] if 'text' in item]
  elif kind in ('custom_tool_call','function_call'):
   for k in ['input','arguments']:
    if k in x:x[k]=clean(x[k])
  elif kind in ('custom_tool_call_output','function_call_output'):
   if isinstance(x['output'],str) and len(x['output'])<6000 and not re.search('(?i)account|credential|cookie|secret|authorization|token|userprofile|@|api.key|password|session|profile|http',x['output']):x['output']=clean(x['output'])
   else:x['output']='[tool result omitted for privacy or size]'
  elif kind in ('task_started','task_complete','turn_aborted'):r['payload']={'type':kind}
  else:continue
  line=json.dumps(r,ensure_ascii=False)
  if secret.search(line):continue
  out.append(line)
 blob='\n'.join(out)+'\n'
 assert not secret.search(blob)
 (target/p.name).write_bytes(blob.encode())
 print(len(out),len(blob),blob.count('tool result omitted'))

