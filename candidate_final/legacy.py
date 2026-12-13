import shutil,zipfile,subprocess,sys
with zipfile.ZipFile('../baseline_465/code.zip') as z:z.extractall('legacy/code')
shutil.copytree('dataset','legacy/dataset')
for n in ['output.csv','code/traces.jsonl','code/usage.json']:shutil.copyfile('revised/'+n,'legacy/'+n)
subprocess.run([sys.executable,'-B','code/evaluation/main.py'],cwd='legacy',check=True)
