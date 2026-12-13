"""Run from the candidate checkout. Pass a second independently generated directory."""
import csv,sys,json,collections,re,math
from pathlib import Path
from main import CODE,check,data
from optimality import value_check
from verify import reports
root=CODE.parent
def csvrows(p):
    with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def traces(p):
    return list(map(json.loads,(p/'code/traces.jsonl').read_text('utf8').splitlines()))
def status(ok):return 'PASS' if ok else 'FAIL'
def assess(q,r,t,replay,same):
    fails,flags,detail=check(q,r,t)
    alloc,metrics,edits,cs,refs=[json.loads(r[k+'_json']) for k in ('allocations','decision_metrics','creative_recommendations','comparisons','evidence_refs')]
    scored=value_check(q,t)
    if scored.startswith('review'):flags.append('objective discrepancy')
    result={'case_id':q['case_id']}
    def add(name,state,proof):
        result[name]=state
        result[name+'_evidence']=json.dumps(proof,ensure_ascii=False,separators=(',',':')) if not isinstance(proof,str) else proof
        if state=='FAIL':fails.append(name)
    dates=[];scope={s['scope_id']:s for s in data.scopes(q['case_id'])}
    cited={x['source_id'] for x in refs}
    for table,key,col in [('delivery_report','delivery_id','delivery_date'),('outcome_reports','report_id','reported_on'),('secondary_reports','report_id','reported_on'),('video_segment_metrics','segment_report_id','reported_on'),('ad_limits','limit_id','reported_on')]:
        for ref in cited:
            dates.extend(x[col] for x in data.index(table,key).get(ref,[]))
    add('retrieval',status('incomplete reference coverage' not in flags and not any('citation' in x for x in fails)),[detail,t['brief'],sorted(cited)])
    add('cutoff',status(max(dates,default='')<=q['as_of'] and t['as_of']==q['as_of']),dict(cutoff=q['as_of'],last_cited_report=max(dates,default=None)))
    add('allocation','REVIEW' if scored.startswith('review') else status(not fails),[scored,alloc])
    total=sum(x['allocation_usd'] for x in alloc);balance=float(r['unallocated_budget_usd'])
    add('budget',status(abs(total+balance-float(q['budget_usd']))<0.005 and balance>=0),dict(budget=q['budget_usd'],booked=total,reserve=balance))
    funded={(x['scope']['scope_id'],x['ad_variant_id']) for x in alloc}
    checks=[];guard=True
    for m in metrics:
        k=m['scope']['scope_id'],m['ad_variant_id']
        sec=m['secondary'];v=sec.get('worst_case_pct',sec['value'])
        if m.get('projection'):v=m['projection']['rollout_pct']
        checks.append([*k,v,sec['operator'],sec['limit'],sec['status'],k in funded])
        if k in funded:guard &= v!=None and (v<=sec['limit'] if sec['operator']=='<=' else v>=sec['limit'])
    add('secondary',status(guard),[q['secondary_metric'],checks])
    add('eligibility',status(all(scope[s]['eligible'] and data.ad(a)['campaign_id']==q['campaign_id'] for s,a in funded)),[[s,scope[s]['region'],scope[s]['audience'],scope[s]['channel'],scope[s]['eligible']] for s in scope])
    visuals=[dict(ad=v['ad_id'],scope=v['scope'],term=v['condition'],verdict=v['verdict'],scene=v.get('scene_review'),package=v['package']) for v in t['creative_review'] if v['condition']]
    unknown=any(not v['verdict'] for v in visuals)
    add('creative','REVIEW' if unknown else 'PASS' if visuals or edits else 'N/A',visuals or edits)
    analyzed=[c for c in cs if c['status']=='analyzed'];proposed=[c for c in cs if c['status']=='proposed']
    add('comparison','REVIEW' if any('measurement' in x or 'roster' in x for x in flags) else 'PASS' if analyzed else 'N/A',[[x['comparison_id'],x['risks'],x['design_audit']] for x in analyzed])
    feasibility=[]
    for p in proposed:
        feasible=all(p.get(x) is True for x in ['fits_inventory','fits_budget','fits_review'])
        feasibility.append(dict(status='feasible for requested review' if feasible else 'defer or unverified',cost=p.get('estimated_cost_usd'),readout=p.get('result_date'),deadline=p.get('review_deadline'),guard=p['decision_rule'],reason=p.get('remedy') or p.get('timing')))
    add('experiment',('DEFER' if any(x['status'].startswith('defer') for x in feasibility) else 'PASS') if feasibility else 'N/A',feasibility)
    prose=r['rationale']
    correct=bool(prose) and len(prose.split())<70 and all(x in {m['ad_variant_id'] for m in metrics} or x in cited for x in re.findall(r'\bad_\d+\b',prose))
    for ad,region,dollars in re.findall(r'(?:Fund|Book) (ad_\d+) in (.*?) (?:with|for) \$([\d.]+)',prose):
        correct &= any(a['ad_variant_id']==ad and scope[a['scope']['scope_id']]['region']==region and a['allocation_usd']==float(dollars.rstrip('.')) for a in alloc)
    add('rationale',status(correct),{'scope':'length, ad references, funding amounts, primary figures, guardrail rates, region and causal language','text':prose})
    add('uncertainty','REVIEW' if flags else 'PASS',flags or 'No open evaluator flags. Sampled frames and historical forecasts remain limited.')
    add('reproducibility',status(replay==r and same),dict(csv_match=replay==r,trace_match=same))
    result['verdict']='FAIL' if fails else 'NEEDS_REVIEW' if flags else 'PASS'
    result['decision']='actual decision failure' if fails else 'unresolved evidence' if flags else 'verified correct allocation' if alloc else 'verified justified abstention'
    result['errors']=json.dumps(fails)
    return result
if __name__=='__main__':
    other=Path(sys.argv[1]);records=[]
    cases=csvrows(root/'dataset/marketing_requests.csv');pred=csvrows(root/'output.csv')
    assert len(cases)==len({r['case_id'] for r in pred})==500
    for q,r,t,b,u in zip(cases,pred,traces(root),csvrows(other/'output.csv'),traces(other),strict=True):
        assert q['case_id']==r['case_id']==t['case_id']
        records.append(assess(q,r,t,b,u==t))
    with (root/'assessment_500.csv').open('w',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(records[0]));w.writeheader();w.writerows(records)
    print(collections.Counter(x['decision'] for x in records))
    print(collections.Counter(x['errors'] for x in records))

