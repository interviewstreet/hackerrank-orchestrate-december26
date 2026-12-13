"""Concise client answers assembled from computed quantities and vetted cues."""
import re
from . import data,planner

def explain(case,terms,records,plan,left,review,test,comps,booking,peer):
    statements=[]
    def add(text):
        text=re.sub(r'\bdelivery_\d+\b','the reference cohort',text,flags=re.I)
        text=' '.join(text.split())
        if text and len((' '.join(statements)+' '+text).split())<70:
            statements.append(text)
    metric=case['secondary_metric'].replace('_',' ')
    limit=f"{case['secondary_operator']} {case['secondary_limit_pct']}%"
    if booking:
        add(booking)
        for r,c in plan:add(f"Book {r['ad_id']} in {r['scope']['region']} for ${c:g}.")
    elif plan:
        for r,c in plan:
            region=r['scope']['region']
            primary=f"${planner.cpo(r):.2f} per qualifying outcome"
            if case['objective']=='net_value':
                if terms['projection']:
                    net=int(c*r['outcomes']/r['spend']+1e-9)*(planner.unit_value(r,case,terms)-float(case['incentive_cost_usd'] or 0))-c
                    primary=f"${net:.2f} projected net"
                else:primary=f"${planner.return_per_dollar(r,case,terms):.2f} net per dollar"
            elif case['objective']=='max_confirmed_outcomes':
                primary=f"{int(c*r['outcomes']/r['spend']+1e-9)} projected outcomes"
            sec='worst case ' if r.get('bounds') else ''
            add(f"Fund {r['ad_id']} in {region} with ${c:g} at {primary} and {sec}{planner.rate(r):.2f}% {metric}.")
    else:
        add(f"Hold the full ${left:g}.")
        approved=next((v for v in review if (v['verdict'] or {}).get('passes')),None)
        if approved:
            r=next(r for r in records if r['ad_id']==approved['ad_id'] and r['scope']['scope_id']==approved['scope'])
            if planner.rate(r) is not None and planner.meets(r,case) is False:
                add(f"Keep {approved['ad_id']} for a later review. {metric} at {planner.rate(r):.2f}% misses {limit}.")
        elif any(v['condition'] and not v['verdict'] for v in review):
            clause=next(v['condition'] for v in review if v['condition'] and not v['verdict'])
            sentences=re.split(r'(?<=[.!?])\s+',clause)
            relevant=[x for x in sentences if not re.search(r'handoff for both|same placement sign.off|renewal is still pending|approved package uses',x,re.I)]
            cue=next((x for x in relevant if re.search(r'must|only|requires?|needs?|cleared|approved|show|visible|placement|locked',x,re.I)),relevant[0] if relevant else '')
            add('Creative approval is unverified. Confirm the required cue before booking.')
            if cue and len(cue.split())<=32:add('Placement condition — “'+cue+'”')
        elif any(v['condition'] and v['verdict'] and not v['verdict']['passes'] for v in review):
            add('No option clears both creative and performance checks.')
        elif case['objective']=='net_value':add('Rebook only if net contribution turns positive after incentives and the booking cost.')
        else:add(f'Wait for a settled option meeting {metric} {limit}.')
    if test and 'result_date' in test:
        add(f"Test ${test['estimated_cost_usd']:g}. Readout {test['result_date']} "+('meets' if test['fits_review'] else 'misses')+f" review {test['review_deadline']}.")
    if left and plan:add(f"Hold ${left:g} pending additional approved capacity or qualifying results.")
    if terms['shared_cap']<float(case['budget_usd']):add(f"Combined cap ${terms['shared_cap']:g}.")
    for r in records:
        b=r.get('bounds')
        if b:add(f"{r['ad_id']} ranges from {b['best_case_pct']:g}% to {b['worst_case_pct']:g}%. At most {b['additional_tolerable']} further errors are tolerable.")
    for v in review:
        verdict=v['verdict']
        if verdict and (not plan or any(r['ad_id']==v['ad_id'] for r,c in plan)):
            detail=verdict['evidence']
            if verdict['passes'] and ' / ' in detail:
                desc,copy=detail.split(' / ',1)
                detail=(copy+' '+desc if copy.endswith('?') else desc)
            if len(detail)>170:detail=detail[:167].rsplit(' ',1)[0]+'…'
            add(f"{v['ad_id']} ({verdict['frame']}): {detail}")
    if plan and re.search('delivery promise',case['question'],re.I):
        add('Test a delivery reminder only after confirming dates. No lift is established.')
    if test and 'estimated_cost_usd' in test:
        cost=test['estimated_cost_usd']
        if 'result_date' not in test:add(f"The ${cost:g} test "+('fits the balance.' if cost<=left else f"needs ${cost-left:g} more."))
        elif cost>left:add(f"Needs ${cost-left:g} more.")
        if 'fits_deadline' in test:
            if test.get('slot'):add('Use the feasible slot after rollout approval.')
            else:add('Do not launch until budget, roster and review timing fit.')
    if 'zero live-mode' in case['question']:
        for r in records:
            if r.get('routing_ok') is not None:add(r['ad_id']+(' clears' if r['routing_ok'] else ' lacks clearance for')+' the separate zero live misroute check.')
    if peer:add(peer)
    if plan and re.search(r'stress-test|second substitution|additional return',case['question'],re.I):
        for r,c in plan:
            if r['den']:
                hypothetical=dict(r,num=r['num']+1)
                status='passes' if planner.meets(hypothetical,case) else 'fails'
                add(f"One more adverse event puts {r['ad_id']} at {planner.rate(hypothetical):.2f}%, which {status} the limit.")
    if any(c.get('risks') for c in comps):add('No causal winner. Rerun on disjoint randomized users and wait for both reports.')
    elif any(c['status']=='analyzed' for c in comps):add('Compare whole packages. Isolate one change before giving it credit.')
    elif plan and len(plan)==1:
        other=next((r for r in records if r['ad_id']!=plan[0][0]['ad_id'] and r['scope']['eligible']),None)
        if other:
            if other['outcome_pending'] or other['secondary_pending']:add(f"{other['ad_id']} still needs settled reports.")
            elif planner.meets(other,case) is False:add(f"{other['ad_id']} misses the {limit} requirement at {planner.rate(other):.2f}%.")
            elif planner.cpo(other) and case['objective']=='cost_per_outcome':add(f"{other['ad_id']} cost ${planner.cpo(other):.2f} per qualifying outcome.")
    return ' '.join(statements)
