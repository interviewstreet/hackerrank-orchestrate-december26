"""Validate numeric funding sentences against observed delivery cohorts."""
import math,re
from agent import data

def funding_claims(q,r,fields,ds,lookup,primary):
    pattern=r'Fund (ad_\d+) in (.*?) with \$([\d.]+) at \$?([\d.]+) (per qualifying outcome|net per dollar|projected outcomes|projected net) and (?:worst case )?([\d.]+)%'
    scopes={s['scope_id']:s for s in data.scopes(q['case_id'])}
    for aid,region,amount,number,unit,rate in re.findall(pattern,r['rationale']):
        matches=[x for x in fields['allocations_json'] if x['ad_variant_id']==aid and scopes[x['scope']['scope_id']]['region']==region and x['allocation_usd']==float(amount)]
        valid=False
        for x in matches:
            sid=x['scope']['scope_id']
            rows=[d for d in ds.values() if d['ad_id']==aid and d['scope_id']==sid]
            evidence=[lookup(d['delivery_id'],q) for d in rows]
            if not rows or not all(o for o,b in evidence):continue
            n=sum(o['count'] for o,b in evidence)
            cost=sum(d['spend_usd'] for d in rows)
            if not cost or not n:continue
            if all(b and b['denominator'] for o,b in evidence):
                percent=100*sum(b['numerator'] for o,b in evidence)/sum(b['denominator'] for o,b in evidence)
            else:
                audit=re.search(r'fixed (\d+)-checkout cohort: (\d+) have been adjudicated.*?records (\d+) misroutes',q['question'])
                if not audit:continue
                total,known,bad=map(int,audit.groups());percent=100*(bad+total-known)/total
            if abs(percent-float(rate))>0.005001:continue
            projected=math.floor(float(amount)*n/cost+1e-9)
            if q['objective']=='cost_per_outcome':expected=cost/n;label='per qualifying outcome'
            elif q['objective']=='max_confirmed_outcomes':expected=projected;label='projected outcomes'
            elif 'project whole qualifying outcomes' in q['question'].lower():
                expected=primary(q,aid,sid,projected,float(amount));label='projected net'
            else:expected=primary(q,aid,sid,n,cost)/cost;label='net per dollar'
            if label==unit and abs(expected-float(number))<0.005001:valid=True
        if not valid:raise ValueError('unsubstantiated numeric rationale for '+aid)
    if len(re.findall(pattern,r['rationale']))!=len(re.findall(r'\bFund ad_\d+ in ',r['rationale'])):raise ValueError('unverified funding sentence')

