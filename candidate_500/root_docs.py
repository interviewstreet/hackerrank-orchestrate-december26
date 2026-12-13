from pathlib import Path as P
import shutil,json,csv
root=P('..')
p=root/'README.md'
s=p.read_text('utf8').split('## December 13 validation')[0]
s=s.rstrip()+"""

## December 13 candidate validation

The local candidate has 500 ordered predictions. The current checks give 483 PASS, 17 NEEDS_REVIEW and zero FAIL. The original evaluator on the candidate reports 482 PASS, 17 reviews and one disagreement about recipient-oriented copy. The preserved baseline had 465 passes. One allocation changed. A fresh archive extraction reproduced the CSV, scored traces and both evaluation reports offline.

Read [reproduction steps](code/README.md), [validation findings](validation_report.md), [the 500 assessments](assessment_500.csv), [the remaining reviews](remaining_review_cases.csv) and [interview practice](interview_preparation.md). The original checkout snapshot remains in baseline_465. The candidate and its isolated validation work are in candidate_500. No files have been uploaded. The current session is absent from the trace archive until closed.
"""
p.write_text(s,encoding='utf8')
shutil.copyfile('code/traces_sample.jsonl',root/'code/traces_sample.jsonl')
shutil.copyfile('validation_report.md',root/'code/evaluation/regression.md')
shutil.copyfile('interview_preparation.md',root/'code/interview.md')
print('verified root artifacts')
for name in ('output.csv','code.zip','chat_transcript.zip','assessment_500.csv','code/traces.jsonl','code/evaluation/usage_report.md','code/evaluation/evaluation.md'):
 assert (root/name).read_bytes()==P(name).read_bytes()
assert len(list(csv.DictReader(open(root/'assessment_500.csv'))))==500

