"""Cross-check divisible bookings by LP and discrete reservations by direct scoring.
Conditional on supplied eligibility and source-supported creative screening.
"""
from scipy.optimize import linprog
from collections import defaultdict
import math,re,json
from agent import data
from verify import reports
from packages import check_packages

def value_check(q,t):
    text=q['question'];day=q['as_of'];budget=float(q['budget_usd'])
    actual={(x['scope']['scope_id'],x['ad_variant_id']):x['allocation_usd'] for x in json.loads(t['output']['allocations_json'])}
    if 'fixed booking options' in text:return check_packages(q,t)
    blocked={(x['scope'],x['ad_id']) for x in t['creative_review'] if x['condition'] and not (x['verdict'] or {}).get('passes')}
    caps={};rates={};scope_caps={};whole=False
    for s in data.scopes(q['case_id']):
        if not s['eligible']:continue
        sid=s['scope_id'];pool=defaultdict(list)
        scope_caps[sid]=s['max_spend_usd'] if s['max_spend_usd']!=None else budget
        for d in data.index('delivery_report','scope_id').get(sid,[]):
            if d['delivery_date']<=day:pool[d['ad_id']].append(d)
        for aid,ds in pool.items():
            ad=data.ad(aid);k=(sid,aid)
            if k in blocked or ad['campaign_id']!=q['campaign_id'] or ad['ad_source']!='campaign':continue
            pairs=[reports(d['delivery_id'],q) for d in ds]
            if not all(o for o,b in pairs):continue
            n=sum(o['count'] for o,b in pairs);cost=sum(d['spend_usd'] for d in ds)
            minimum=re.search(r'at least (\d+) confirmed outcomes',text,re.I)
            if not cost or n<(int(minimum[1]) if minimum else 1):continue
            if all(b and b['denominator'] for o,b in pairs):
                pct=100*sum(b['numerator'] for o,b in pairs)/sum(b['denominator'] for o,b in pairs)
            else:
                signed=re.search(r'fixed (\d+)-checkout cohort: (\d+) have been adjudicated.*?records (\d+) misroutes',text)
                if not signed or len(ds)!=1:continue
                total,known,bad=map(int,signed.groups());pct=100*(total-known+bad)/total
            if (pct-float(q['secondary_limit_pct']))*(1 if q['secondary_operator']=='<=' else -1)>1e-9:continue
            if 'zero live-mode' in text:
                checks=[max((x for x in data.index('secondary_reports','delivery_id')[d['delivery_id']] if x['metric']=='live_mode_misrouting_rate' and x['reported_on']<=day),key=lambda x:x['reported_on'],default=None) for d in ds]
                if not all(x and x['numerator']==0 and x['denominator'] and (x['settles_on'] or '')<=day for x in checks):continue
            limit=max((z for z in data.index('ad_limits','scope_id').get(sid,[]) if z['ad_id']==aid and z['reported_on']<=day and (z['effective_on'] or z['reported_on'])<=day and not re.search('next-cycle|next allocation window|not approved for the current',z['reason'] or '',re.I)),key=lambda z:(z['effective_on'] or '',z['reported_on']),default=None)
            cap=min(scope_caps[sid],budget);reason=''
            if limit:
                reason=limit['reason'] or ''
                cap=min(cap,limit['max_spend_usd'])
                if limit['remaining_capacity']!=None:cap=min(cap,math.floor(100*limit['remaining_capacity']*cost/n+1e-7)/100)
                if 'indivisible' in reason.lower():
                    whole=True
                    if cap<limit['max_spend_usd']:continue
            unit=re.search(r'\$([\d.]+)(?: per qualifying unit)? for '+aid+r'\b',text) or re.search(r'Contribution is \$([\d.]+)',reason)
            price=float(unit[1].rstrip('.') if unit else q['outcome_value_usd'] or 0)-float(q['incentive_cost_usd'] or 0)
            rate=n/cost
            if 'project whole qualifying outcomes' in text.lower():
                if cap<scope_caps[sid] or not cap:continue
                rate=math.floor(n*cap/cost+1e-9)/cap
            if q['objective']=='net_value':rate=rate*price-1
            if rate>0 and cap>0:rates[k]=rate;caps[k]=cap
    if set(actual)-set(rates):return 'review funded eligibility'
    if not rates:return 'no feasible positive-return option'
    shared=[(day0,float(amt)) for day0,amt in re.findall(r'shared cap published and effective on ([0-9-]+) (?:was|is) \$([0-9.]+[0-9])',text,re.I) if day0<=day]
    total=min(budget,max(shared)[1]) if shared else budget
    if whole or re.search('at most one|project whole qualifying outcomes',text,re.I):
        def score(k,a):
            x=rates[k]*a
            return math.floor(x+1e-8) if q['objective']=='max_confirmed_outcomes' else x
        optimum=max(score(k,min(caps[k],total)) for k in rates)
        got=sum(score(k,a) for k,a in actual.items())
        method='reservation'
    else:
        sol=linprog([-r for r in rates.values()],A_ub=[[1]*len(rates)]+[[int(k[0]==sid) for k in rates] for sid in scope_caps],b_ub=[total]+list(scope_caps.values()),bounds=[(0,caps[k]) for k in rates],method='highs')
        if not sol.success:return 'review solver infeasible'
        optimum=-sol.fun;got=sum(a*rates[k] for k,a in actual.items());method='LP'
    return ('review ' if abs(got-optimum)>1e-6 else '')+f'{method} achieved {got:.7g}, optimum {optimum:.7g}'


