from pathlib import Path as P
import sys,zipfile,hashlib,re,csv,json
d=P(sys.argv[1])
base=zipfile.ZipFile('pre-audit-backup.zip')
for n in base.namelist():
 if n.startswith(('submission/','dataset/')):assert P(n).read_bytes()==base.read(n)
def screen(b):
 assert not re.search(rb'AIza[\w-]{35}|sk-[\w-]{28,}|-----BEGIN \w+ PRIVATE KEY|ghp_[a-zA-Z0-9]{32,}|Bearer [a-zA-Z0-9_\-]{25,}',b)
with zipfile.ZipFile('code.zip','x',zipfile.ZIP_DEFLATED) as z:
 for p in sorted(P('code').rglob('*')):
  if not p.is_file() or p.name in ['compare.py','probes.py']:continue
  if p.suffix=='.py' or p.name in ('requirements.txt','README.md','observations.json','evaluation.md','usage_report.md','traces.jsonl','usage.json'):
   screen(p.read_bytes());z.write(p,p.relative_to('code').as_posix())
for f in ['evaluation.md','usage_report.md']:
 P(f).write_bytes((P('code/evaluation')/f).read_bytes())
with zipfile.ZipFile('code.zip') as z:
 assert z.testzip() is None
 print(len(z.namelist()))
 z.extractall(d/'final/code')
screen(P('output.csv').read_bytes())
assert len(list(csv.DictReader(open('output.csv',encoding='utf8'))))==500
print('Original dataset and submitted files unchanged')

