from pathlib import Path as P
import re,zipfile,shutil,subprocess,sys,json,hashlib,csv,importlib.metadata
def safe(b):
    assert not re.search(rb'AIza[\w-]{35}|sk-[\w-]{28,}|-----BEGIN \w+ PRIVATE KEY|ghp_[a-zA-Z0-9]{32,}|Bearer [a-zA-Z0-9_\-]{25,}',b)
for requirement in P('code/requirements.txt').read_text().splitlines():
    if requirement:
        name,v=requirement.split('==')
        assert importlib.metadata.version(name)==v
files=[]
for p in sorted(P('code').rglob('*')):
    if not p.is_file() or p.name in ('compare.py','__init__.pyc'):continue
    if p.suffix=='.py' or p.name in ('requirements.txt','README.md','observations.json','scenes.json','evaluation.md','usage_report.md','traces.jsonl','usage.json'):
        safe(p.read_bytes());files.append(p)
assert len(list(map(json.loads,open('code/traces.jsonl'))))==500
safe(P('output.csv').read_bytes())
with zipfile.ZipFile('code.zip','x',zipfile.ZIP_DEFLATED) as z:
    for p in files:z.write(p,p.relative_to('code').as_posix())
test=P('archive_check')
with zipfile.ZipFile('code.zip') as z:
    assert z.testzip()==None
    assert {'evaluation/evaluation.md','evaluation/usage_report.md','main.py','README.md','agent/scenes.json','requirements.txt','traces.jsonl'}<=set(z.namelist())
    z.extractall(test/'code')
shutil.copytree('dataset',test/'dataset')
for cmd in [['code/main.py'],['code/evaluation/main.py']]:
    subprocess.run([sys.executable,'-B']+cmd,cwd=test,check=True)
for n in ['output.csv','code/traces.jsonl','code/evaluation/evaluation.md','code/evaluation/usage_report.md','code/usage.json']:
    assert P(n).read_bytes()==(test/n).read_bytes(),n
    print(n,hashlib.sha256(P(n).read_bytes()).hexdigest())
print(len(files),'members verified')

