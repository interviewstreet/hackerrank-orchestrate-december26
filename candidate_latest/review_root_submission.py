from pathlib import Path
import zipfile,shutil,subprocess,sys
root=Path(r'C:\Users\nanda\hackerrank-orchestrate-december26')
stage=root/'candidate_latest'/'root_submission_review'
if stage.exists():raise SystemExit('Review directory already exists')
with zipfile.ZipFile(root/'code.zip') as z:
 names=z.namelist()
 for n in names:
  p=Path(n)
  if p.is_absolute() or '..' in p.parts or '\\' in n:raise SystemExit('Unsafe archive path '+n)
 if z.testzip():raise SystemExit('Corrupt code ZIP')
 z.extractall(stage/'code')
shutil.copytree(root/'dataset',stage/'dataset')
shutil.copy2(root/'output.csv',stage/'output.csv')
r=subprocess.run([sys.executable,'-B','code/evaluation/main.py'],cwd=stage,text=True,capture_output=True,timeout=180)
print('exit',r.returncode);print(r.stdout[-2500:]);print(r.stderr[-1500:])
if r.returncode:raise SystemExit(r.returncode)
