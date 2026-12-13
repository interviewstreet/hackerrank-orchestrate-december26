from pathlib import Path as P
import hashlib,json,csv,sqlite3,re,math,collections
def manifest():
 return {p.as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in P('../candidate_500').rglob('*') if p.is_file()}
mp=P('candidate_500.sha256.json')
if not mp.exists():
 with mp.open('x') as f:json.dump(manifest(),f,indent=1)
def sql(tbl):
 db=sqlite3.connect(f'file:dataset/{tbl}.sqlite?mode=ro',uri=True);db.row_factory=sqlite3.Row
 return list(map(dict,db.execute('select * from '+tbl)))
def read(p):
 return {x['case_id']:x for x in csv.DictReader(open(p,encoding='utf8'))}
scope={s['scope_id']:s for s in sql('case_scopes')}
deliveries=sql('delivery_report');tests=sql('ab_tests');out=sql('outcome_reports');sec=sql('secondary_reports')
review=read('../remaining_review_cases.csv');qs=read('dataset/marketing_requests.csv');rows=read('output.csv')
lines=[];trials=[];summary=[]
for i in review:
 q=qs[i];r=rows[i];cut=q['as_of'];limit=float(q['secondary_limit_pct'])
 a,=json.loads(r['allocations_json']);key=(a['scope']['scope_id'],a['ad_variant_id'])
 c,p=json.loads(r['comparisons_json'])
 selected=[];batch=[];open_items=[]
 for d in deliveries:
  sid=d['scope_id'];s=scope[sid];did=d['delivery_id']
  if s['case_id']!=i or d['delivery_date']>cut:continue
  roster=[x for x in tests if x['delivery_id']==did and x['reported_on']<=cut]
  if not roster:continue
  arm,=roster
  assert arm['comparison_id']==c['comparison_id']
  def latest(pool):
   return max((z for z in pool if z['delivery_id']==did and z['reported_on']<=cut),key=lambda z:z['reported_on'])
  o=latest([z for z in out if z['event']==q['success_event'] and z['stage']=='outcome' and not re.search('operational dashboard|dashboard placeholder',z.get('measurement_definition') or '',re.I)])
  b=latest([z for z in sec if z['metric']==q['secondary_metric']])
  n=o['count'] if (o['settles_on'] or '')<=cut else None
  den=b['denominator'];num=b['numerator'] if (b['settles_on'] or '')<=cut else None
  lo=hi=num;reason='settled';robust='settled'
  if num==None:
   match=re.search(r'fixed (\d+)-checkout cohort: (\d+) have been adjudicated.*?records (\d+) misroutes',q['question'])
   if match:
    size,known,bad=map(int,match.groups());assert den==size and 'at most one' in q['question']
    lo,hi=bad,bad+size-known
   else:lo,hi=0,den
   robust='always within guardrail' if 100*hi<=limit*den else 'guardrail may pass or fail'
   reason='Wait for '+b['report_id']+' adjudication. Require numerator <= '+str(math.floor(limit*den/100))+' at current denominator.'
  if n==None:
   reason='Await verified count in '+o['report_id']+'. Zero possible, no defensible finite upper count from available assignment data.'
   robust='primary ranking uncertain'
  funded=key==(sid,d['ad_id'])
  if funded:
   assert s['eligible'] and n and 100*hi<=limit*den
   selected.append(did)
  if n==None or num==None:open_items.append(robust)
  item=dict(case_id=i,as_of=cut,delivery=did,delivered=d['delivery_date'],ad=d['ad_id'],scope=sid,eligible=s['eligible'],audience=s['audience'],arm=arm['arm_id'],funded=funded,spend=d['spend_usd'],event_report=o['report_id'],event_reported=o['reported_on'],event_settles=o['settles_on'],events=n,secondary_report=b['report_id'],reported=b['reported_on'],settles=b['settles_on'],window=b['window_days'],numerator=num,denominator=den,lower_pct=100*lo/den,upper_pct=100*hi/den,limit=limit,max_allowed=math.floor(limit*den/100),release=reason,assignment=arm['assignment_method'])
  batch.append(item);lines.append(item)
 assert len(selected)==1 and {x['delivery'] for x in batch}=={x['delivery'] for x in c['design_audit']['deliveries']}
 if open_items:
  decision='robust under signed bounds' if set(open_items)=={'always within guardrail'} else 'feasible now, future optimum unproven'
 elif c['design_audit']['contamination_signal']:
  assert not c['design_audit']['exclusive_documented'] and 'No winner' in c['finding']
  assert all(len(x['deliveries'])==1 for x in c['design_audit']['batches'])
  assert len(p['varied'])==1 and len(p['arms'])==2 and not p['launch_authorized'] and p['spending_ceiling_usd']==float(r['unallocated_budget_usd'])==0
  assert all(s in p['decision_rule'] for s in ('disjoint',q['success_event'],q['secondary_metric'],q['secondary_limit_pct']+'%'))
  decision='descriptive control only, overlap unresolved'
  trials.append(dict(case_id=i,control=selected[0],assignment=json.dumps([x['assignment'] for x in batch]),test=json.dumps(p),conclusion=decision))
 else:
  decision='lower cost and return rate even if alternative clears'
  chosen,=[x for x in batch if x['funded']]
  assert all(chosen['spend']/chosen['events']<=x['spend']/x['events'] and chosen['upper_pct']<=x['upper_pct'] for x in batch)
 summary.append(dict(case_id=i,selected=selected[0],verdict='NEEDS_REVIEW',decision=decision))
for name,records in [('settlement_audit',lines),('assignment_audit',trials),('summary_17',summary)]:
 with open(name+'.csv','w',newline='',encoding='utf8') as f:
  w=csv.DictWriter(f,fieldnames=list(records[0]));w.writeheader();w.writerows(records)
print(collections.Counter(x['decision'] for x in summary))
print([(x['case_id'],x['arm'],x['eligible'],x['events'],x['denominator'],x['max_allowed']) for x in lines if x['case_id'] in {r['case_id'] for r in trials} or x['numerator']==None])

