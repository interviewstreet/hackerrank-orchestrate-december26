from pathlib import Path as P
from datetime import datetime
import zipfile,json,csv,re,shutil,subprocess,sys,hashlib
V=P('validation')
def traces(path):
 for t in map(json.loads,open(path)):
  for v in t['creative_review']:v.pop('ocr',None)
  yield t
assert list(traces('code/traces.jsonl'))==list(traces(V/'clean/code/traces.jsonl'))
for p in P('dataset').rglob('*'):
 if p.is_file():assert p.read_bytes()==(V/p).read_bytes()
assert P('output.csv').read_bytes()==(V/'clean/output.csv').read_bytes()==(V/'output.csv').read_bytes()
shutil.copyfile(V/'output.csv','output.csv')
note="""## December 13 validation

The frozen offline run produced 500 predictions, 465 local passes, 35 reviews and no local failures. Seven plans hold all spending. The sample was used during development. All 37 allocations matched, as did 9 of 9 comparison IDs and statuses and 7 of 7 creative variant and element pairs. Evidence ID precision was 741/949 and recall was 741/752. No measured objective improved over greedy across the 500 recorded searches. These checks do not estimate the hidden score.

The cached offline run took 66 seconds and evaluation took 15 seconds on the validation machine. A clean extraction with fresh OCR reproduced the CSV and both reports exactly. OCR text differed in 288 traces. Other trace fields matched. All 14 unit tests passed. False performance claims preserved 500 allocation arrays and future evidence preserved 500 plans.

The evaluator flagged all injected causal claims, zeroed budgets, missing citation sets, forged batch counts and incorrect batch denominators. It rejected all 65 swapped assets, false descriptions and invalid approval timestamps. Missing files raised exceptions in 61 of 65 mutations. Of 65 CTA substitutions containing adversarial text, 34 passed, 17 received review and 14 failed. Some placements do not constrain the CTA. No live prompt-injection resistance is established. The evaluator shares placement rules with the planner. Campaign-specific phrase matching remains in clearance.py. Manual review is appropriate before relying on these approvals.

The queue contains 19 unresolved visual approvals on unfunded variants, 12 incomplete measurements and four roster concerns. A missing cue in a sparse frame sample cannot establish absence throughout a video. No hosted pilot was possible with the available configuration.
"""
for p in [P('README.md'),P('code/README.md')]:
 if '## December 13 validation' not in p.read_text('utf8'):
  with p.open('a',encoding='utf8',newline='\n') as f:f.write('\n'+note)
P('evaluation').mkdir(exist_ok=True)
for n in ('evaluation.md','usage_report.md'):
 assert (P('code/evaluation')/n).read_bytes()==(V/'clean/code/evaluation'/n).read_bytes()
 shutil.copyfile(V/'clean/code/evaluation'/n,P('evaluation')/n)
with zipfile.ZipFile('baseline_465/code.zip') as original,zipfile.ZipFile(V/'code.zip','w',zipfile.ZIP_DEFLATED) as z:
 for n in original.namelist():
  if n!='README.md':assert original.read(n)==(P('code')/n).read_bytes()
  z.write(P('code')/n,n)
with zipfile.ZipFile(V/'code.zip') as z:
 assert z.testzip() is None
 z.extractall(V/'verified/code')
 for n in z.namelist():assert (V/'verified/code'/n).read_bytes()==(P('code')/n).read_bytes()
shutil.copyfile(V/'code.zip','code.zip')
prompt=(V/'request.txt').read_text('utf-8-sig').strip()
if prompt not in P('log.txt').read_text('utf8'):
 entry=f"""
## {datetime.now().astimezone().isoformat()} Frozen baseline validation and local packaging

User Prompt:
{prompt}

Agent Response Summary:
Observed the participant's 3 PM feature freeze. Verified the existing deterministic solution and retained 35 reviews. No upload or submission. Prompt redaction above removes the local profile path.

Actions:
- Read-only challenge guide confirmed 6 PM IST submission and 7 PM interview deadlines. Backed up files under baseline_465 and reran the API, evaluator and samples in validation.
- Verified 500 ordered plans, 465 PASS and 35 NEEDS_REVIEW. Matched all sample allocations, creative pairs and comparisons. Fourteen tests passed. Checked 96 comparisons and 20 images or frames. Generated audit CSVs and interview notes.
- Five-case pilot skipped before network access because configuration was absent. Simulated provider failures belong to unit tests. No live results claimed.
- Tested future evidence, false claims, batch forgery, denominators, missing references, changed assets and CTA, timing and visual descriptions. CTA mutation passed 34 times and 61 missing files raised errors. No scored logic changed. Clean replay matched the CSV and reports. OCR text varied.
- Staged two prior completed local Codex records. The second had no assistant message in its source. Redacted profile, account, sensitive lines and binary content. Omitted internal metadata, duplicate events, developer context, sensitive calls and private or long results. Retained supplied retrospective Claude log, no original Claude JSONL located. No reconstruction. Active session excluded until closed.

Context:
tool=Codex
model=GPT-6
Branch main, main worktree, no parent agent. Model-assisted comparison and new planner features deferred under freeze.
"""
 with open('log.txt','ab') as f:f.write(entry.encode())
last=P('log.txt').read_text('utf8').rsplit('SESSION START',1)[1]
assert all(s in last for s in ('User Prompt:','Agent Response Summary:','Actions:','Context:',prompt))
stage=V/'transcript';stage.mkdir(exist_ok=True)
for n in ('submission','agent-trace'):
 shutil.copytree(n,stage/n,dirs_exist_ok=True)
shutil.copy('log.txt',stage)
subprocess.run([sys.executable,'-B',str(P('stage_chat.py').resolve()),'--include-reviewed'],cwd=stage,check=True)
for n in ('agent-trace.zip','chat_transcript.zip'):shutil.copyfile(stage/n,n)
for n in ('output.csv','code.zip','chat_transcript.zip'):
 p=P(n);print(n,p.stat().st_size,hashlib.sha256(p.read_bytes()).hexdigest());assert p.stat().st_size<52428800
