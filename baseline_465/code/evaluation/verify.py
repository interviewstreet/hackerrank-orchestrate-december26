"""Rebuild comparison batches and verify the agent's reasoning against raw rows."""
from agent import data
from agent.clearance import SCHEMA,CACHE
from collections import Counter
from datetime import date,timedelta
import hashlib,json,re,math

def require(ok,reason):
    if not ok:raise ValueError(reason)

def reports(d,q):
    def last(name,col,value):
        rows=[r for r in data.index(name,'delivery_id').get(d,[]) if r[col]==value and r['reported_on']<=q['as_of']
          and r.get('stage','outcome')=='outcome' and not re.search('dashboard placeholder|operational dashboard',r.get('measurement_definition') or '',re.I)]
        row=max(rows,key=lambda r:r['reported_on'],default=None)
        if row and (row['settles_on'] or '')<=q['as_of'] and row.get('count',row.get('numerator')) is not None:return row
    return last('outcome_reports','event',q['success_event']),last('secondary_reports','metric',q['secondary_metric'])

def primary(q,ad,sid,n,cost):
    if n is None:return None
    if q['objective']=='cost_per_outcome':return cost/n if n else None
    if q['objective']=='max_confirmed_outcomes':return n
    found=re.search(r'\$([\d.]+)(?: per qualifying unit)? for '+re.escape(ad)+r'\b',q['question'])
    amt=float(found[1]) if found else (data.contribution(sid,ad,q['as_of']) or float(q['outcome_value_usd'] or 0))
    return n*(amt-float(q['incentive_cost_usd'] or 0))-cost if amt else None

def comparison(c,q,rows,review):
    audit=c['design_audit']
    source={r['delivery_id']:r for r in rows if r['comparison_id']==c['comparison_id']}
    require(set(c['assignment_evidence'])=={r['assignment_method'] for r in source.values()},'assignment citation')
    require(set(c['varied'])=={r['changed_element'] for r in source.values()} and set(c['held_fixed'])=={r['held_fixed'] for r in source.values()},'treatment labels')
    notes=' '.join(c['assignment_evidence']).lower()
    if audit['random_documented']:require(all(re.search(r'\brandom',s,re.I) for s in c['assignment_evidence']),'unsupported randomization')
    if audit['exclusive_documented']:require(re.search('disjoint|mutually exclusive|one eligible assignment|passed deduplication',notes),'unsupported exclusivity')
    if re.search('refill|repeat shoppers|already exposed|legacy crm|open countertop|replenish|expansion',notes):
        require(audit['contamination_signal'] and not audit['exclusive_documented'],'cohort contamination')
        review.append('roster contamination limits transfer')
    require('package association' in audit['interpretation'].lower(),'overclaimed attribution')
    batches=audit['batches']
    require(Counter(d for b in batches for d in b['deliveries'])==Counter(source.keys()),'delivery coverage')
    details={x['delivery']:x for x in audit['deliveries']}
    for b in batches:
        ids=b['deliveries']
        ds=[data.index('delivery_report','delivery_id')[d][0] for d in ids]
        require(all(source[d]['arm_id']==b['arm'] for d in ids),'wrong delivery arm')
        os=[];ss=[]
        for did in ids:
            o,s=reports(did,q);info=details[did]
            require(info['outcome']==(o and o['report_id']) and info['secondary']==(s and s['report_id']) and info['mature']==bool(o and s and s['denominator']),'report provenance')
            os.append(o);ss.append(s)
        if len(ds)>1:
            require(not c['risks'] and audit['exclusive_documented'] and audit['random_documented'] and len({(d['ad_id'],d['scope_id']) for d in ds})==1 and all(os) and all(ss) and len({s['window_days'] for s in ss})==1,'unsafe pooling')
        cost=sum(d['spend_usd'] for d in ds)
        n=sum(o['count'] for o in os) if all(os) else None
        x=y=None
        if all(s and s['denominator'] for s in ss):
            x=sum(s['numerator'] for s in ss);y=sum(s['denominator'] for s in ss)
        if n is None or not y:
            if 'incomplete measurement' not in review:review.append('incomplete measurement')
        p=primary(q,ds[0]['ad_id'],ds[0]['scope_id'],n,cost)
        require(b['events']==n and b['spend_usd']==round(cost,2) and b['primary']==(round(p,4) if p is not None else None),'arm primary')
        require((b['numerator'],b['denominator'],b['secondary_pct'])==(x,y,round(100*x/y,4) if y else None),'arm secondary')
        require(all(d in c['finding'] for d in ids) and (not y or f'{x}/{y}' in c['finding']) and (n is None or f'{n} qualifying outcomes' in c['finding']),'finding disagrees with evidence')
    if 'secondary_sensitivity' in audit:
        require(not c['risks'] and len(batches)==2 and audit['random_documented'] and audit['exclusive_documented'],'ineligible inference')
        from scipy.stats import fisher_exact
        require(abs(fisher_exact([[b['numerator'],b['denominator']-b['numerator']] for b in batches]).pvalue-audit['secondary_sensitivity']['p'])<1e-7,'test mismatch')

def proposal(c,q,left):
    require(len(c['arms'])==2 and 'audience' in c['held_fixed'] and 'disjoint' in c['decision_rule'],'experiment isolation')
    if 'estimated_cost_usd' in c:
        require(c['available_for_test_usd']==left and c['fits_budget']==(c['estimated_cost_usd']<=left),'trial balance')
    for option in [c]+c.get('options',[]):
        if 'per_arm_usd' in option:require(round(2*option['per_arm_usd']+option['setup_usd'],2)==option['estimated_cost_usd'],'both arm costs')
        if 'result_date' not in option:continue
        n=option['required_per_arm']
        days=math.ceil(n/option['daily_per_arm'])
        end=date.fromisoformat(option['start_date'])+timedelta(days=days)
        result=str(end+timedelta(days=option['review_days']))
        deadline=option['review_deadline']
        if deadline!=q['decision_deadline']:
            require(date.fromisoformat(deadline).strftime('%B %d').replace(' 0',' ') in q['question'],'unsupported readout date')
        require(option['fits_review']==(result<=deadline),'incorrect review feasibility')
        require(str(end)==option['delivery_complete'] and result==option['result_date'] and option['fits_deadline']==(result<=q['decision_deadline']) and option['fits_inventory']==(n<=option['available_per_arm']) and option['fits_budget']==(option['estimated_cost_usd']<=left),'trial schedule')
    if c.get('options'):
        valid=[o['slot'] for o in c['options'] if o['fits_review'] and o['fits_inventory'] and o['fits_budget']]
        require(c['slot'] in (valid or [None]),'infeasible launch')

def validate(q,row,t,review):
    fields={k:json.loads(v) for k,v in row.items() if k.endswith('_json')}
    require(all(type(a)==list and all(type(v)==dict for v in a) for a in fields.values()),'json shape')
    require(not re.search(r'\b(wins|caused|proved|guarantees|is the winner|statistically significant)\b',row['rationale']+' '+' '.join(c.get('finding','') for c in fields['comparisons_json']),re.I),'unsupported causal claim')
    scopes={s['scope_id'] for s in data.scopes(q['case_id'])}
    ds={d['delivery_id']:d for sid in scopes for d in data.index('delivery_report','scope_id').get(sid,[]) if d['delivery_date']<=q['as_of']}
    tests=[r for r in data.table('ab_tests') if r['delivery_id'] in ds and r['reported_on']<=q['as_of']]
    for c in fields['comparisons_json']:
        if c['status']=='analyzed':comparison(c,q,tests,review)
        else:proposal(c,q,float(row['unallocated_budget_usd']))
    for m in fields['decision_metrics_json']:
        sid=m['scope']['scope_id'];aid=m['ad_variant_id']
        subset=[d for d in ds.values() if d['ad_id']==aid and d['scope_id']==sid]
        require(subset and m['secondary']['name']==q['secondary_metric'] and m['secondary']['limit']==float(q['secondary_limit_pct']) and m['secondary']['operator']==q['secondary_operator'],'metric identity')
        settled=[(d,o) for d in subset if (o:=reports(d['delivery_id'],q)[0])]
        if m['secondary']['status']=='partial_window':
            cohort=re.search(r'fixed (\d+)-checkout cohort: (\d+) have been adjudicated.*?records (\d+) misroutes',q['question'])
            require(cohort,'unverified cohort')
            n,k,bad=map(int,cohort.groups())
            sec=m['secondary']
            require(sec['best_case_pct']==100*bad/n and sec['worst_case_pct']==100*(bad+n-k)/n and sec['additional_tolerable']==math.floor(n*float(q['secondary_limit_pct'])/100)-bad,'uncertainty bounds')
        if len(settled)==len(subset) and not m.get('projection'):
            val=primary(q,aid,sid,sum(o['count'] for d,o in settled),sum(d['spend_usd'] for d,o in settled))
            require(m['primary']['value']==(round(val,2) if val is not None else None),'metric mismatch')
    funded={(a['scope']['scope_id'],a['ad_variant_id']) for a in fields['allocations_json']}
    approvals={(v['scope'],v['ad_id']) for v in t['creative_review'] if v['condition'] and (v['verdict'] or {}).get('passes') is True}
    for sid,aid in funded:
        lim=data.ad_limit(sid,aid,q['as_of'])
        required=re.search(r'placement approval requires|signed placement crop|storefront image|artwork clearance',q['question'],re.I)
        if lim and re.search(r'placement sign-off|trafficking handoff|video clearance|artwork|caption-only|gallery|framing|requires the offer|placement requires|only cleared render|inventory is signed',lim['reason'],re.I):required=True
        if required:require((sid,aid) in approvals,'missing approval record')
    for v in t['creative_review']:
        z=v['verdict']
        if not z:continue
        require(SCHEMA.is_valid(z),'visual schema')
        ad=data.ad(v['ad_id']);label=z['frame']
        if z['passes']:
            require(v['ad_id'] in {x['source_id'] for x in fields['evidence_refs_json']},'uncited visual approval')
            if v.get('observations') or label=='copy':
                from agent.clearance import resolve
                paths=(ad['media_path'] or '').splitlines()
                samples={k:(data.DATA/paths[int(k.split()[1])-1 if k.startswith('image ') else 0],None if k.startswith('image ') else round(float(k[:-1])*1000)) for k in v['ocr']}
                require(resolve(dict(v,samples=samples))==z,'unsupported placement')
        
        if label=='copy':
            require(not ad['media_path'] and z['description'] in ad['ad_copy'],'copy provenance')
        else:
            ms=None if label.startswith('image ') else round(float(label[:-1])*1000)
            path=data.DATA/ad['media_path'].splitlines()[int(label.split()[1])-1 if ms is None else 0]
            if ms is not None and v['segments']:require(any(s['segment_start_ms']<=ms<s['segment_end_ms'] for s in v['segments']),'outside played footage')
            key=hashlib.sha256(path.read_bytes()+str(ms).encode()).hexdigest()
            if key in CACHE:require(CACHE[key]==z['description'],'unsupported frame description')
            else:review.append('independent frame confirmation needed')

