import csv,json,sqlite3,re,hashlib
from pathlib import Path as P
from collections import defaultdict,Counter
def read(name):
 with P(name).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def index(name):return {r['case_id']:r for r in read(name)}
def save(name,rs):
 with P(name).open('w',encoding='utf8',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rs[0]));w.writeheader();w.writerows(rs)
def rows(table):
 con=sqlite3.connect('file:dataset/'+table+'.sqlite?mode=ro',uri=True);con.row_factory=sqlite3.Row
 try:return [dict(x) for x in con.execute('select * from '+table)]
 finally:con.close()
prior=index('../remaining_review_cases.csv')
summary=index('../final_audit/summary_17.csv')
assignment=index('../final_audit/assignment_audit.csv')
timeline={r['delivery']:r for r in read('../final_audit/settlement_audit.csv')}
reports=P('../evaluation/evaluation.md').read_text('utf8')
assert set(summary)==set(prior)==set(re.findall(r'\| (case_\d+) \| NEEDS_REVIEW \|',reports)) and len(prior)==17
q=index('dataset/marketing_requests.csv');base=index('../candidate_500/output.csv')
briefs={re.search(r'campaign_\d+',p.read_text('utf8'))[0]:(p.name,p.read_text('utf8')) for p in P('dataset/campaign_briefs').glob('*.md')}
scopes={x['scope_id']:x for x in rows('case_scopes') if x['case_id'] in summary}
ads={x['ad_id']:x for x in rows('ads')}
def cid(d):return scopes[d['scope_id']]['case_id']
ds={d['delivery_id']:d for d in rows('delivery_report') if d['scope_id'] in scopes and d['delivery_date']<=q[cid(d)]['as_of']}
def visible(table):
 return [x for x in rows(table) if x['delivery_id'] in ds and x['reported_on']<=q[cid(ds[x['delivery_id']])]['as_of']]
tests=visible('ab_tests');segments=visible('video_segment_metrics');outcomes=visible('outcome_reports');guard=visible('secondary_reports')
limits=[x for x in rows('ad_limits') if x['scope_id'] in scopes and max(x['reported_on'],x['effective_on'] or '')<=q[cid(x)]['as_of']]
if __name__=='__main__':
 print('timeline extras',set(ds)-set(timeline))
 print('repeated deliveries',Counter(x['delivery_id'] for x in tests).most_common(2))
 for i in summary:
  print(i,briefs[q[i]['campaign_id']][0],q[i]['secondary_metric'],[(d['delivery_id'],d['ad_id'],scopes[d['scope_id']]['eligible'],d['impressions'],d['clicks']) for d in ds.values() if cid(d)==i])
 for x in limits:print(cid(x),x['ad_id'],x['max_spend_usd'],x['remaining_capacity'],x['reason'][:130])
 for x in outcomes:
  if x['delivery_id'] in timeline and timeline[x['delivery_id']]['events']=='':print(x)
 for x in guard:
  if x['delivery_id'] in timeline and timeline[x['delivery_id']]['numerator']=='':print(x)


