"""Read-only comparison of the original and final API runs."""
from analysis_run import *
sys.path.insert(0,'code')
from agent import data
traces=list(map(json.loads,open('code/traces.jsonl',encoding='utf8')))
requests=list(csv.DictReader(open('dataset/marketing_requests.csv',encoding='utf8')))
csvrows=list(csv.DictReader(open('output.csv',encoding='utf8')))
assert list(csvrows[0])==next(csv.reader(open('dataset/output.csv')))
assert len(set(t['case_id'] for t in traces))==len(requests)==len(csvrows)==500
def compact(x):return json.dumps(x,separators=(',',':'),ensure_ascii=False)
byid={t['case_id']:t for t in traces}
allcases=[];comparison=[];feasibility=[];media=[]
for q,t,r in zip(requests,traces,csvrows,strict=True):
 k=t['case_id'];assert q['case_id']==k==r['case_id'] and t['output']==r and t['as_of']==q['as_of']
 a=json.loads(r['allocations_json']);allocated=sum(x['allocation_usd'] for x in a)
 assert abs(float(q['budget_usd'])-allocated-float(r['unallocated_budget_usd']))<.005
 choices=[]
 for rec in t['records']:
  if not rec['eligible']:continue
  sid=rec['scope_id'];ad=rec['ad_id']
  scope=data.index('case_scopes','scope_id')[sid][0]
  lim=data.ad_limit(sid,ad,q['as_of']) or {}
  choices.append(dict(ad=ad,scope=sid,scope_cap=scope['max_spend_usd'],limit=lim.get('limit_id'),ad_cap=lim.get('max_spend_usd'),capacity=lim.get('remaining_capacity'),outcomes=rec['outcomes'],history_usd=rec['spend'],secondary=[rec['num'],rec['den']],bounds=rec['bounds'],signed_value=t['terms']['unit_values'].get(ad) or data.contribution(sid,ad,q['as_of']) or q['outcome_value_usd']))
 allcases.append(dict(case_id=k,before=old[k][0],after=new[k][0],reason=new[k][1],budget=q['budget_usd'],funded=allocated,reserve=r['unallocated_budget_usd'],shared_cap=t['terms']['shared_cap'],incentive=q['incentive_cost_usd'],choices=compact(choices),optimizer=compact(t['terms']['optimizer']),rationale=r['rationale']))
 for c in json.loads(r['comparisons_json']):
  if c['status']=='analyzed':comparison.append(dict(case_id=k,comparison_id=c['comparison_id'],risks=compact(c['risks']),assignment=compact(c['assignment_evidence']),variation=compact(c['varied']),evidence=compact(c['design_audit']),finding=c['finding']))
  else:feasibility.append(dict(case_id=k,decision_deadline=q['decision_deadline'],balance=r['unallocated_budget_usd'],cost=c.get('estimated_cost_usd'),readout=c.get('result_date'),review_by=c.get('review_deadline'),slot=c.get('slot'),proposal=compact(c)))
 for v in t['creative_review']:
  if v['condition']:media.append(dict(case_id=k,ad=v['ad_id'],scope=v['scope'],requirement=v['condition'],observations=compact(v.get('observations')),verdict=compact(v['verdict']),ocr=compact(v['ocr'])))
for h in holds:h.update(next(item for item in allcases if item['case_id']==h['case_id']))
for h in changes:h.update(reason=byid[h['case_id']]['output']['rationale'])
for f,rows in [('allocation_changes',changes),('hold_review',holds),('all_cases',allcases),('comparison_audit',comparison),('test_feasibility',feasibility),('creative_review',media)]:
 write(f,rows)
print(len(comparison),len(feasibility),len(media),Counter((x['before'],x['after']) for x in allcases))
print(sum(float(x['funded']) for x in holds),len([x for x in holds if x['funded']]),Counter(x['reason'] for x in allcases))
print('provenance',sum(bool(v['verdict'] and v['verdict']['passes']) for t in traces for v in t['creative_review']))

