from pathlib import Path as P
import zipfile,subprocess,sys,hashlib,shutil
r=P('revised')
e=r/'code/evaluation'
note="""
### Final verification

The final run changes no allocations. Four retests now isolate the observed extra opening line while keeping the remaining caption, media and button fixed. The 12 pending comparisons clarify timing or count limits. For case_58, the individual pending deliveries would need at least 34 and 22 qualifying events respectively to beat the control on standalone cost. Neither count is available. For case_192 the native frame review covered 243 frames. At 3.066667 seconds the alternate view remains oblique. At 33.566667 seconds the funded variant shows a side view in motion. No review flag was removed.
"""
if note not in (e/'review.md').read_text('utf8'):
 with (e/'review.md').open('a',encoding='utf8') as f:f.write(note)
(e/'review.sha256').write_bytes(hashlib.sha256((r/'output.csv').read_bytes()).hexdigest().encode())
def run(d,*args):subprocess.run([sys.executable,'-B',*args],check=True,cwd=d)
run(r,'code/evaluation/main.py')
with zipfile.ZipFile('../code.zip') as old,zipfile.ZipFile(r/'code.zip','x',zipfile.ZIP_DEFLATED) as z:
 for n in old.namelist()+['agent/retest.py']:
  p=r/'code'/n
  if n.startswith('evaluation/') and n.endswith('.py'):assert old.read(n)==p.read_bytes()
  z.write(p,n)
with zipfile.ZipFile(r/'code.zip') as z:
 assert not z.testzip()
 z.extractall('clean/code')
shutil.copytree('dataset','clean/dataset')
run('clean','code/main.py')
run('clean','code/evaluation/main.py')
for n in ['output.csv','code/traces.jsonl','code/usage.json','code/evaluation/evaluation.md','code/evaluation/usage_report.md']:
 print(n,(r/n).read_bytes()==(P('clean')/n).read_bytes())
run(r,'code/evaluation/assessment.py','../clean')

