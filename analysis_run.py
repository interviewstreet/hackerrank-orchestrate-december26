import csv,json,zipfile,re,sys
from pathlib import Path
from collections import Counter
z=zipfile.ZipFile('submission/code.zip')
def verdict(s):
 return {a:(b,c) for a,b,c in re.findall(r'^\| (case_\d+) \| (\w+) \| .*?allocated\. (.*?)\s*\|$',s,re.M)}
old=verdict(z.read('evaluation/evaluation.md').decode())
new=verdict(Path('code/evaluation/evaluation.md').read_text('utf8'))
def decision(t):
 return t['output']['allocations_json']+' reserve $'+t['output']['unallocated_budget_usd']
def write(name,rows):
 with open(name+'.csv','w',encoding='utf8',newline='') as f:
  w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
analysis=[];changes=[];holds=[]
for a,b in zip(map(json.loads,z.read('traces.jsonl').splitlines()),map(json.loads,open('code/traces.jsonl',encoding='utf8')),strict=True):
 k=a['case_id'];assert b['case_id']==k
 status,why=old[k];missing=[];fix=[]
 for v in a['creative_review']:
  if v['condition']:
   missing.append(v['ad_id']+' '+('verify existing observation' if v['verdict'] else 'clearance unresolved')+' '+v['condition'])
   fix.append('Check '+v['ad_id']+' against '+', '.join(v['ocr'] or ['body copy'])+' and CTA')
 for c in json.loads(a['output']['comparisons_json']):
  if c['status']=='analyzed':
   missing.append(c['comparison_id']+' '+', '.join(c['risks'] or ['verify exclusion and isolation'])+' '+c['varied'][0][:120])
   fix.append('Audit '+','.join(c['arms'])+' rosters, maturity, pooling and both metrics')
 row=dict(case_id=k,review_reason=why,missing_evidence=' | '.join(missing),proposed_fix=' | '.join(fix),confidence='limited' if new[k][0]!='PASS' else 'rule verified',before_decision=decision(a),after_decision=decision(b),verification_status=' '.join(new[k]))
 if status=='NEEDS_REVIEW':analysis.append(row)
 if decision(a)!=decision(b):changes.append(row)
 if a['output']['allocations_json']=='[]':holds.append(row|dict(reason=b['output']['rationale']))
assert len(analysis)==128 and len(new)==500
write('failure_analysis',analysis);write('hold_review',holds)
if changes:write('allocation_changes',changes)
print(Counter(x[0] for x in new.values()),len(changes),len(holds))
