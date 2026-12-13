import sys,csv,json
sys.path.insert(0,'code')
from agent import data
ids={r['case_id']:r['root_cause'] for r in csv.DictReader(open('../remaining_review_cases.csv'))}
for t in map(json.loads,open('code/traces.jsonl')):
 i=t['case_id']
 if i not in ids:continue
 if 'visual' in ids[i]:
  for v in t['creative_review']:
   if v['verdict']:continue
   a=data.ad(v['ad_id']);print(i,v['condition'].split('placement. ')[-1].split('The approved package')[0],a['cta'],a['ad_copy'][:115])
 else:
  c=json.loads(t['output']['comparisons_json']);print(i,t['output']['allocations_json'],[(b['arm'],b['events'],b['numerator'],b['denominator']) for b in c[0]['design_audit']['batches']],len(c))
  if 'roster' in ids[i]:print(c[0]['assignment_evidence'])
