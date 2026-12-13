from pathlib import Path
import zipfile,shutil,subprocess,sys,os
root=Path(r'C:\Users\nanda\hackerrank-orchestrate-december26')
stage=root/'candidate_latest'/'submission_review'
if stage.exists():raise SystemExit('Review directory already exists; stop to preserve it.')
archive=root/'submission'/'code.zip'
with zipfile.ZipFile(archive) as z:
 names=z.namelist()
 for n in names:
  p=Path(n)
  if p.is_absolute() or '..' in p.parts or '\\' in n:raise SystemExit('Unsafe archive path '+n)
 if z.testzip():raise SystemExit('Corrupt archive')
 stage.mkdir()
 z.extractall(stage/'code')
shutil.copytree(root/'dataset',stage/'dataset')
shutil.copy2(root/'submission'/'output.csv',stage/'output.csv')
r=subprocess.run([sys.executable,'-B','code/evaluation/main.py'],cwd=stage,text=True,capture_output=True,timeout=180)
print('exit',r.returncode)
print(r.stdout[-5000:])
print(r.stderr[-2000:])
if r.returncode:raise SystemExit(r.returncode)
