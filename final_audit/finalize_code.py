from pathlib import Path as P
import hashlib,shutil,zipfile,json,stat,csv,subprocess,sys
orig=P('../candidate_500')
for n in ('output.csv','code/traces.jsonl','code/usage.json','code/evaluation/evaluation.md','code/evaluation/usage_report.md'):
 assert (orig/n).read_bytes()==(P('replay')/n).read_bytes()==(P('..')/n).read_bytes(),n
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
backup=P('candidate_483_snapshot.zip')
with zipfile.ZipFile(backup,'x',zipfile.ZIP_DEFLATED) as z:
 for n in ['code.zip','chat_transcript.zip','output.csv','assessment_500.csv','validation_report.md','remaining_review_cases.csv','allocation_changes.csv','timeline.csv']:
  z.write(orig/n,n)
 z.write('candidate_500.sha256.json')
with zipfile.ZipFile(backup) as z:assert z.testzip()==None
backup.chmod(stat.S_IREAD)
p=P('code/evaluation/main.py')
s=p.read_text('utf8')
idx=s.index('    (CODE / "evaluation" / "evaluation.md")')
s=s[:idx]+'''    # The supplementary review applies only to the archived run.
    import hashlib
    memo=CODE/'evaluation'/'review.md'
    if memo.exists() and hashlib.sha256((data.ROOT/'output.csv').read_bytes()).hexdigest()==(memo.with_suffix('.sha256')).read_text().strip():
        lines.extend(['',memo.read_text(encoding='utf8').strip()])
'''+s[idx:]
p.write_text(s,encoding='utf8')
P('code/evaluation/review.md').write_text(P('review.md').read_text('utf-8-sig'),encoding='utf8')
P('code/evaluation/review.sha256').write_text(digest(P('output.csv')))
subprocess.run([sys.executable,'-B','code/evaluation/main.py'],check=True)
assert P('code/evaluation/evaluation.md').read_text('utf8').startswith((orig/'code/evaluation/evaluation.md').read_text('utf8').strip())
with zipfile.ZipFile(orig/'code.zip') as base,zipfile.ZipFile('final_code.zip','x',zipfile.ZIP_DEFLATED) as z:
 for n in base.namelist()+['evaluation/review.md','evaluation/review.sha256']:
  if n not in ('evaluation/main.py','evaluation/evaluation.md','evaluation/review.md','evaluation/review.sha256'):assert base.read(n)==(P('code')/n).read_bytes()
  z.write(P('code')/n,n)
with zipfile.ZipFile('final_code.zip') as z:
 assert z.testzip()==None
 z.extractall('verify/code')
 for n in z.namelist():assert (P('verify/code')/n).read_bytes()==(P('code')/n).read_bytes()
print('Archive checked, unchanged prediction and scored trace bytes, evaluator notes appended.')

