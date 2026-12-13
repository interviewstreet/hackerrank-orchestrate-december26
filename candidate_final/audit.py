from source import *
from fractions import Fraction as F
from math import floor
new=index('revised/output.csv')
assert base==index('output.csv') and list(new)==list(q) and len(q)==500
def verdicts(path):
 return dict(re.findall(r'^\| (case_\d+) \| (\w+) \|',P(path).read_text('utf8'),re.M))
old=verdicts('../evaluation/evaluation.md')
current=verdicts('revised/code/evaluation/evaluation.md')
assert old==current and len(old)==500
assert len({x['delivery_id'] for x in tests})==len(tests)
assert len({x['report_id'] for x in outcomes+guard})==len(outcomes+guard)
assert len(ds)==sum(1 for d in rows('delivery_report') if d['scope_id'] in scopes and d['delivery_date']<=q[cid(d)]['as_of'])
delivery=[];check=[];design=[];sensitivity=[];changes=[]
def latest(xs):
 m=max(x['reported_on'] for x in xs)
 item,=[x for x in xs if x['reported_on']==m]
 return item
def collect(i,r):
 case=q[i];day=case['as_of'];lim=F(case['secondary_limit_pct'])
 group=[];excluded=[]
 refs={z['source_id'] for z in json.loads(r['evidence_refs_json'])}
 for did,d in ds.items():
  if cid(d)!=i:continue
  sid=d['scope_id'];s=scopes[sid];aid=d['ad_id']
  rosters=[z for z in tests if z['delivery_id']==did]
  if not rosters:
   assert not s['eligible']
   excluded.append(did+' ineligible outside experiment');continue
  tr,=rosters
  a=[z for z in outcomes if z['delivery_id']==did and z['event']==case['success_event'] and z['stage']=='outcome' and not re.search('operational dashboard|dashboard placeholder',z['measurement_definition'] or '',re.I)]
  b=[z for z in guard if z['delivery_id']==did and z['metric']==case['secondary_metric']]
  o=latest(a);g=latest(b)
  assert o['report_id']==timeline[did]['event_report'] and g['report_id']==timeline[did]['secondary_report']
  assert {o['report_id'],g['report_id'],did,tr['comparison_id']}<=refs
  n=o['count'] if (o['settles_on'] or '')<=day else None
  bad=g['numerator'] if (g['settles_on'] or '')<=day else None
  D=g['denominator'];assert D and case['secondary_operator']=='<='
  lo=hi=bad;model='settled'
  if bad is None:
   match=re.search(r'fixed (\d+)-checkout cohort: (\d+) have been adjudicated.*?records (\d+) misroutes',case['question'])
   if match:
    total,known,errors=map(int,match.groups())
    assert total==D and 0<=errors<=known<=D and 'at most one' in case['question'] and f'denominator stays {D}' in case['question']
    lo,hi=errors,errors+D-known;model='signed fixed cohort'
   else:lo,hi=0,D;model='binary count at reported denominator, subject to revision'
  cap=floor(D*lim/100);assert 0<=lo<=hi<=D
  spend=F(str(d['spend_usd']));score=n/spend if n!=None else None
  if case['objective']=='net_value':score=score*(F(case['outcome_value_usd'])-F(case['incentive_cost_usd'] or 0))-1
  logs=[x for x in limits if x['ad_id']==aid and x['scope_id']==sid]
  active=max(logs,key=lambda x:(x['effective_on'],x['reported_on']),default=None)
  rec=dict(case_id=i,as_of=day,deadline=case['decision_deadline'],delivery=did,delivered=d['delivery_date'],scope=sid,ad=aid,arm=tr['arm_id'],eligible=s['eligible'],audience=s['audience'],channel=s['channel'],language=s['language'],historical_spend=float(spend),event=o['event'],outcome_report=o['report_id'],outcome_published=o['reported_on'],outcome_settles=o['settles_on'],events=n,metric=g['metric'],secondary_report=g['report_id'],secondary_published=g['reported_on'],secondary_settles=g['settles_on'],days=g['window_days'],numerator=bad,denominator=D,low_count=lo,high_count=hi,low_pct=float(F(100*lo,D)),high_pct=float(F(100*hi,D)),limit_pct=float(lim),allowed=cap,assumption=model,limit_id=active and active['limit_id'],snapshots=json.dumps([z['report_id'] for z in a+b]),excluded_funnel=json.dumps([(z['report_id'],z['event'],z['count']) for z in outcomes if z['delivery_id']==did and z['stage']!='outcome']),assignment_date=tr['reported_on'],assignment=tr['assignment_method'])
  delivery.append(rec)
  if not s['eligible']:
   excluded.append(did+' ineligible batch, no pooling');continue
  assert ads[aid]['ad_source']=='campaign' and ads[aid]['campaign_id']==case['campaign_id']
  assert F(str(s['max_spend_usd']))>=F(case['budget_usd'])
  if active:assert active['limit_id'] in refs and active['max_spend_usd']>=float(case['budget_usd']) and active['remaining_capacity']==None
  group.append(dict(rec,score=score,spend=spend))
 return group,excluded
def cpo(x):return float(x['spend']/x['events'])
def analyze(i,r):
 case=q[i];limit=F(case['secondary_limit_pct']);a,=json.loads(r['allocations_json'])
 assert F(str(a['allocation_usd']))==F(case['budget_usd'])
 comp,p=json.loads(r['comparisons_json'])
 group,excluded=collect(i,r)
 chosen,=[z for z in group if z['ad']==a['ad_variant_id']]
 assert chosen['scope']==a['scope']['scope_id'] and chosen['delivery']==summary[i]['selected']
 assert chosen['high_count']<=chosen['allowed'] and chosen['score']>0
 assert not re.search(r'\b(wins|caused|proved|is the winner|statistically significant)\b',r['rationale']+' '+comp['finding'],re.I)
 assert {x['delivery'] for x in comp['design_audit']['deliveries']}=={x['delivery'] for x in delivery if x['case_id']==i}
 alt=[z for z in group if z is not chosen]
 pending=[z for z in group if z['events']==None or z['numerator']==None]
 proof=[];release=[]
 if pending:
  for x in pending:
   metric='secondary' if x['numerator']==None else 'outcome'
   report=x[metric+'_report'];settle=x[metric+'_settles'];D=x['denominator']
   assert settle>case['as_of']
   info,=[z for z in comp['design_audit']['pending_reports'] if z['report_id']==report]
   assert info['scheduled_by_decision']==(settle<=case['decision_deadline'])
   entry=dict(case_id=i,delivery=x['delivery'],report=report,scheduled=settle,deadline=case['decision_deadline'],objective=case['objective'])
   if metric=='secondary':
    assert info['max_adverse_at_reported_denominator']==x['allowed']
    states=range(x['low_count'],x['high_count']+1)
    winners=Counter()
    for m in states:
     options=[z for z in group if (m if z is x else z['numerator'])<=z['allowed']]
     winners[max(options,key=lambda z:z['score'])['ad']]+=1
    count=winners[chosen['ad']];total=len(states)
    result='robust under signed completions' if count==total else 'feasible now, ranking depends on settlement'
    proof.append(f"{report} allows {states.start}–{states.stop-1} adverse at D={D}. Maximum passing count {x['allowed']}. Current choice optimal in {count}/{total} numerator states at historical rates.")
    release.append(f"Verify {report} on {settle}. For final D>0 the count must be at most floor({limit} D / 100).")
    entry.update(winners_by_count=json.dumps(winners),low=states.start,high=states.stop-1,denominator=D,threshold=x['allowed'],D_sensitivity='fixed' if x['assumption']=='signed fixed cohort' else json.dumps({d:floor(d*limit/100) for d in [D-1,D,D+1]}),chosen_yield_per_usd=float(chosen['score']),alternative_yield_per_usd=float(alt[0]['score']))
   else:
    threshold=floor(chosen['score']*x['spend'])+1
    proof.append(f"{x['delivery']} requires at least {threshold} unique successes to beat control on its own spend. Zero possible. Session rows do not bound eligible verified events.")
    result='feasible now, primary ranking unidentified'
    release.append(f"Await verified IDs and counts in {report} on {settle}. Do not pool.")
    entry.update(low=0,high='no certified finite upper bound',minimum_events_to_beat_control=threshold)
   sensitivity.append(entry)
  risk='Experimental readout incomplete. Counts of feasible states are not probabilities.'
 elif i in assignment:
  other,=alt
  assert chosen['score']>other['score'] and other['high_count']<=other['allowed']
  assert all(len(b['deliveries'])==1 for b in comp['design_audit']['batches'])
  assert 'No winner' in comp['finding'] and not comp['design_audit']['exclusive_documented']
  A,B=ads[chosen['ad']],ads[other['ad']]
  prefix,rest=B['ad_copy'].split('\n',1)
  assert rest==A['ad_copy'] and A['cta']==B['cta'] and A['media_path']==B['media_path']
  assert prefix in p['arms'][1] and p['treatment_copy_source']==other['ad'] and p['varied']==['opening line of caption']
  assert all(z in p['decision_rule'] for z in ('1:1','disjoint',case['success_event'],case['secondary_metric'],str(limit)+'%'))
  assert not p['launch_authorized'] and F(r['unallocated_budget_usd'])==p['spending_ceiling_usd']==0
  assert all(z in p['held_fixed'] for z in ('audience','offer','CTA','destination','equal spend','measurement window','media and playback window'))
  proof.append(f"Eligible control USD {cpo(chosen):.4f} vs USD {cpo(other):.4f} per qualifying outcome. Both pass guardrail after excluding refill.")
  result='descriptive control supported, no causal certificate'
  risk='Subject keys missing. Independence and counterfactual not recoverable.'
  release.append('Reconcile randomized roster, get signed price and mature readout. Entire two-arm quote plus setup requires incremental approval.')
  design.append(dict(case_id=i,control=chosen['delivery'],treatment=other['delivery'],excluded=' | '.join(excluded),assignment=chosen['assignment'],original=json.loads(assignment[i]['test'])['arms'][1],revision=p['arms'][1],fixed=json.dumps(p['held_fixed']),rule=p['decision_rule'],protocol=p['assignment_protocol'],budget=p['budget_gap'],testing_ceiling=briefs[case['campaign_id']][1].split('Testing allowance**')[-1].splitlines()[0],launch='defer'))
 else:
  other,=alt
  assert chosen['score']>other['score'] and other['high_count']<=other['allowed']
  for approve in (False,True):
   assert max([chosen]+([other] if approve else []),key=lambda z:z['score'])==chosen
  result='same optimum under either clearance scenario'
  proof.append(f"{chosen['ad']} USD {cpo(chosen):.4f}/order vs {other['ad']} USD {cpo(other):.4f}. Projected outcomes at equal budget {float(chosen['score']*a['allocation_usd']):.3f} vs {float(other['score']*a['allocation_usd']):.3f}.")
  release.append('Obtain sign-off on the oblique angle. Allocation is unaffected.')
  risk='Oblique view at 3.066667s, clear later profile at 33.566667s. See frame manifest.'
 name,brief=briefs[case['campaign_id']]
 check.append(dict(case_id=i,original_verdict=old[i],root_cause=prior[i]['uncertainty'],as_of=case['as_of'],brief=name,objective=case['objective'],scope=chosen['scope'],audience=chosen['audience'],channel=chosen['channel'],market=scopes[chosen['scope']]['region'],records=json.dumps([[z['delivery'],z['outcome_report'],z['secondary_report'],z['limit_id']] for z in group]),exclusions=' | '.join(excluded),new_evidence=' '.join(proof),allocation_before=base[i]['allocations_json'],allocation_after=r['allocations_json'],maximum_selected_rate=chosen['high_pct'],limit=float(limit),decision_validity=result,uncertainty=risk,release=' '.join(release),final_verdict=current[i]))
for i,r in new.items():
 cols=[k for k in r if base[i][k]!=r[k]]
 assert set(cols)<=set(['comparisons_json','creative_recommendations_json'])
 if cols:
  assert i in summary
  changes.append(dict(case_id=i,changed=','.join(cols),before=base[i]['comparisons_json'],after=r['comparisons_json']))
 if i in summary:analyze(i,r)
assert len(check)==17
for name,rs in [('evidence_checklist',check),('delivery_audit',delivery),('assignment_retests',design),('sensitivity',sensitivity),('changes',changes)]:
 keys=list(dict.fromkeys(k for r in rs for k in r))
 save(name+'.csv',[{k:r.get(k,'') for k in keys} for r in rs])
print(Counter(r['decision_validity'] for r in check),len(changes))

