import shutil,subprocess,time,sys,json,hashlib
from pathlib import Path as P
root=P(sys.argv[1])
root.mkdir(exist_ok=False)
shutil.copytree('dataset',root/'dataset')
shutil.copytree('code',root/'code',ignore=shutil.ignore_patterns('.cache','__pycache__','*.tmp','*.jsonl','*.md','usage.json','pilot.json'))
times=[]
for args in [['code/main.py'],['code/evaluation/main.py']]:
 start=time.monotonic();subprocess.run([sys.executable,'-B',*args],cwd=root,check=True)
 times.append(time.monotonic()-start)
print(times)
(root/'times.json').write_text(json.dumps(times))
for n in ['output.csv','code/traces.jsonl','code/evaluation/evaluation.md','code/evaluation/usage_report.md']:
 print(n,(root/n).read_bytes()==P(n).read_bytes())

