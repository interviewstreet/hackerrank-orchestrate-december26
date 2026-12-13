import sys,json,csv
sys.path.insert(0,'code')
from agent import data
cases={r['case_id']:r for r in csv.DictReader(open('dataset/marketing_requests.csv'))}
rows=[]
for t in map(json.loads,open('code/traces.jsonl')):
 q=cases[t['case_id']];cut=q['as_of']
 cs=json.loads(t['output']['comparisons_json'])
 for c in cs:
  if c['status']!='analyzed':continue
  a=c['design_audit']
  for x in a['deliveries']:
   did=x['delivery'];d=data.index('delivery_report','delivery_id')[did][0]
   hist={}
   for kind,key,field in [('outcome_reports','event','success_event'),('secondary_reports','metric','secondary_metric')]:
    hist[kind]=sorted([r for r in data.index(kind,'delivery_id').get(did,[]) if r[key]==q[field] and r['reported_on']<=cut],key=lambda r:r['reported_on'])
   m=next(y for y in t['records'] if did in y['deliveries'])
   bound=m['bounds']
   proposal=next((p for p in cs if p['status']=='proposed'),None)
   funding=[r for r in json.loads(t['output']['allocations_json']) if (r['ad_variant_id'],r['scope']['scope_id'])==(x['ad'],x['scope'])]
   unknown=[]
   if not x['outcome']:unknown.append('Await confirmed '+q['success_event']+'. No finite event upper bound established.')
   if not x['secondary'] and not bound:unknown.append('Require settled '+q['secondary_metric']+' numerator and denominator. Without a signed bound the rate could span 0–100%.')
   if bound:unknown.append('Use fixed cohort bounds for spending only. Wait for reconciliation before interpreting experiment.')
   if a['contamination_signal']:unknown.append('Separate deliveries. Require a reconciled unique-subject roster. Aggregate counts cannot identify individuals.')
   if not x['mature']:print(q['case_id'],did,[(r['report_id'],r['reported_on'],r['settles_on'],r.get('count'),r.get('numerator'),r.get('denominator')) for rr in hist.values() for r in rr],bound,bool(funding))
   rows.append(dict(case_id=q['case_id'],as_of=cut,comparison=c['comparison_id'],delivery_date=d['delivery_date'],**x,history=json.dumps(hist),assignment=json.dumps([s['assignment_method'] for s in data.index('ab_tests','delivery_id')[did] if s['reported_on']<=cut]),contamination=a['contamination_signal'],batch=json.dumps(next(z for z in a['batches'] if did in z['deliveries'])),funded=bool(funding),bounds=json.dumps(bound),uncertainty=' '.join(unknown),retest=json.dumps(proposal)))
with open('timeline.csv','w',newline='',encoding='utf8') as f:
 w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)

