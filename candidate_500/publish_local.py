"""Local staging only. Do not contact a remote service."""
from pathlib import Path as P
import json,csv,zipfile,shutil,hashlib,subprocess,sys,datetime,io
root=P('..').resolve()
assert P.cwd().parent==root and P.cwd().name=='candidate_500'
for n in ['output.csv','code/traces.jsonl','code/evaluation/evaluation.md','code/evaluation/usage_report.md','code/usage.json']:
    assert P(n).read_bytes()==(P('archive_check')/n).read_bytes()
assert (root/'baseline_465/output.csv').read_bytes()==(root/'output.csv').read_bytes()
entry=f"""
## {datetime.datetime.now().astimezone().isoformat()} Targeted candidate audit and local artifacts

User Prompt:
{P('prompt.txt').read_text('utf-8-sig').strip()}

Agent Response Summary:
Prepared candidate_500 separately. The prior baseline remains intact. New checks recorded 483 PASS, 17 NEEDS_REVIEW and zero failures. The prior evaluator applied to this candidate produced 482 PASS, 17 reviews and one disagreement on the recipient-oriented copy. No uploads or submissions.

Actions:
- Read the official challenge context first. The 6 PM IST deadline leaves a 5:15 PM stop for features. The user authorized targeted changes only. Worked in candidate_500 with copies of code and original data.
- Extracted and inspected additional frames, captions and CTA for 19 placements using FFmpeg, local OCR and development-time Codex vision. Added content-addressed sampled evidence supporting 17 holds. One alternative remains visually ambiguous.
- Verified the gift-shopper audience, recipient-directed message, package frame and settled rate. Only case_451 changed spend, from a full hold to $125 on ad_50. The older evaluator calls its previous matcher and disputes the copy. Restored missing phone-model evidence after the legacy check flagged case_456. Fixed a gallery citation check to examine the additional image and corrected a gift-shopping reference on a different playset.
- Rebuilt 96 trial audits and settlement timelines, retained 12 measurement and four roster flags, and documented launch restrictions. One bounded cohort passed the worst-case limit and the other exceeded it. No guaranteed future delivery, test price or lift inferred.
- Added an independent placement and numeric claim audit, LP and package checks, an assessment table for 500 requests, missing media and button checks, and a new OCR cache namespace. Fixed an explicit button lookup that failed when the only catalog instance changed. Corrected the dependency file encoding. Kept original uncertainty criteria.
- All 14 unit tests passed. False performance claims preserved all allocations and future inputs preserved all plans. Missing media, injected buttons, swapped assets and false timestamps failed for all 66 approvals. False budget and causal claims failed across 500. All 37 sample allocations and reserves matched. Fresh archive replay reproduced output, traces, usage and evaluation. Provider errors in unit tests were simulated. Model pilot skipped for absent configuration.
- Retained the two previously redacted completed Codex records and supplied Claude summary. No new completed export located. The open session cannot be included until closed. Earlier omissions and redactions remain. No reconstructed sessions or credentials added.

Context:
tool=Codex
model=GPT-6
Main branch and worktree. No parent agent. Local files only. Existing rule coverage is incomplete. The independent evaluator shares visual descriptions and selected retrieval utilities.
"""
log=root/'log.txt'
if P('prompt.txt').read_text('utf-8-sig').strip() not in log.read_text('utf8'):
    with log.open('ab') as f:f.write(entry.encode())
last=log.read_text('utf8').rsplit('Targeted candidate audit and local artifacts',1)[1]
assert all(k in last for k in ['User Prompt:','Agent Response Summary:','Actions:','Context:'])
stage=P('chat_stage');stage.mkdir(exist_ok=True)
(stage/'submission').mkdir(exist_ok=True)
shutil.copy(root/'submission/chat_transcript.zip',stage/'submission')
shutil.copytree(root/'agent-trace',stage/'agent-trace',dirs_exist_ok=True)
shutil.copy(log,stage)
subprocess.run([sys.executable,'-B',str(root/'stage_chat.py'),'--include-reviewed'],cwd=stage,check=True)
for n in ('chat_transcript.zip','agent-trace.zip'):shutil.copy(stage/n,n)
with zipfile.ZipFile('chat_transcript.zip') as z:
    assert z.testzip()==None and set(z.namelist())=={'log.txt','agent-trace.zip'}
    assert b'Targeted candidate audit' in z.read('log.txt')
    with zipfile.ZipFile(io.BytesIO(z.read('agent-trace.zip'))) as raw:
        assert raw.testzip()==None
        for item in raw.namelist():
            if item.endswith('.jsonl'):assert all(json.loads(s) for s in raw.read(item).splitlines())
with zipfile.ZipFile('code.zip') as z:
    assert z.testzip()==None
    for n in z.namelist():
        p=P('code')/n
        assert p.read_bytes()==z.read(n)
        if (root/p).exists() and n!="README.md":assert (root/p).read_bytes() in [p.read_bytes(),(root/'baseline_465'/p).read_bytes()]
    for n in z.namelist():
        p=P('code')/n
        shutil.copyfile(p,root/p)
for n in ['agent-trace.zip','output.csv','code.zip','chat_transcript.zip','assessment_500.csv','allocation_changes.csv','remaining_review_cases.csv','review_analysis.csv','interview_preparation.md','validation_report.md','sample_predictions.csv','sample_evidence_gaps.csv','timeline.csv','evaluation/evaluation.md','evaluation/usage_report.md']:
    shutil.copyfile(n,root/n)
for n in ['evaluation.md','usage_report.md']:shutil.copyfile(P('evaluation')/n,root/n)
for n in ['output.csv','code.zip','chat_transcript.zip']:
    p=root/n;assert p.stat().st_size<52428800
    print(n,p.stat().st_size,hashlib.sha256(p.read_bytes()).hexdigest())

