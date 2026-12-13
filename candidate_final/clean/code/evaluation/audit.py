"""Rebuild an evidence checklist independently from dated database rows."""
from agent import data
import json,re,math
from collections import Counter,defaultdict

def audit(case,row,trace,fail,review):
    cutoff=case['as_of']
    refs={x['source_id'] for x in json.loads(row['evidence_refs_json'])}
    required={case['case_id']}
    allowed=set(required)
    metrics={(m['scope']['scope_id'],m['ad_variant_id']):m for m in json.loads(row['decision_metrics_json'])}
    allocations=json.loads(row['allocations_json'])
    spent=Counter()
    for a in allocations:
        k=(a['scope']['scope_id'],a['ad_variant_id'])
        amount=a['allocation_usd']
        if not math.isfinite(amount) or amount<=0:fail.append('invalid allocation')
        spent[k]+=amount
        if k not in metrics:fail.append('missing funded metric')
    versions=[(d,float(n)) for d,n in re.findall(r'shared cap published and effective on ([0-9-]+) (?:was|is) \$([0-9.]+[0-9])',case['question'],re.I) if d<=cutoff]
    if versions and sum(spent.values())>max(versions)[1]+.001:fail.append('shared cap')
    if float(row['unallocated_budget_usd'])<0:fail.append('negative reserve')
    if trace['output']!=row or trace['as_of']!=cutoff or not trace.get('brief'):fail.append('trace mismatch')
    groups=defaultdict(list)
    arms=defaultdict(set)
    risky=set()
    for s in data.scopes(case['case_id']):
        sid=s['scope_id']
        allowed.add(sid)
        for d in data.index('delivery_report','scope_id').get(sid,[]):
            if d['delivery_date']>cutoff:continue
            did=d['delivery_id'];aid=d['ad_id'];key=(sid,aid)
            allowed.update([did,aid])
            for v in data.index('video_segment_metrics','delivery_id').get(did,[]):
                if v['reported_on']<=cutoff:allowed.add(v['segment_report_id'])
            for a in data.index('ab_tests','delivery_id').get(did,[]):
                if a['reported_on']<=cutoff:
                    cid=a['comparison_id'];arms[cid].add(a['arm_id'])
                    required.add(cid);allowed.add(cid)
                    if re.search('refill|unlinked|expansion|replenish|already exposed',a['assignment_method'],re.I):risky.add(cid)
            lim=data.ad_limit(sid,aid,cutoff)
            if lim:allowed.add(lim['limit_id'])
            if s['eligible']!=1 and not data.visible(data.index('ab_tests','delivery_id').get(did,[]),cutoff):continue
            required.update([sid,did])
            if lim:required.add(lim['limit_id'])
            if 'zero live-mode' in case['question'] and s['eligible']:
                live=max((z for z in data.index('secondary_reports','delivery_id').get(did,[]) if z['metric']=='live_mode_misrouting_rate' and z['reported_on']<=cutoff),key=lambda z:z['reported_on'],default=None)
                if live:
                    allowed.add(live['report_id']);required.add(live['report_id'])
                if key in spent and (not live or not live['denominator'] or live['numerator']!=0 or (live['settles_on'] or '')>cutoff):fail.append('live routing not cleared')
            reports=[]
            for table,field,want in [('outcome_reports','event',case['success_event']),('secondary_reports','metric',case['secondary_metric'])]:
                pool=[v for v in data.index(table,'delivery_id').get(did,[]) if v['reported_on']<=cutoff and v[field]==want and v.get('stage','outcome')=='outcome' and not re.search('dashboard placeholder|operational dashboard',v.get('measurement_definition') or '',re.I)]
                last=max(pool,key=lambda v:v['reported_on'],default=None)
                if last:
                    required.add(last['report_id']);allowed.add(last['report_id'])
                    if (last.get('settles_on') or '')>cutoff and table=='outcome_reports':last=None
                reports.append(last)
            if s['eligible']==1:groups[key].append((d,*reports))
    from agent.context import reference
    external=reference(case)
    if external:
        d,s,a=external
        allowed.update([d['delivery_id'],s['scope_id'],a['ad_id']])
        allowed.update(r['report_id'] for r in data.visible(data.index('outcome_reports','delivery_id').get(d['delivery_id'],[]),cutoff))
    if refs-allowed:fail.append('unsupported citation '+','.join(sorted(refs-allowed)[:3]))
    if not set(spent)<=groups.keys():fail.append('unobserved funded pair')
    for key,items in groups.items():
        sid,aid=key
        lim=data.ad_limit(sid,aid,cutoff)
        if key in spent:
            if data.ad(aid)['ad_source']!='campaign' or data.ad(aid)['campaign_id']!=case['campaign_id']:fail.append('wrong client')
            if lim and spent[key]>lim['max_spend_usd']+.001:fail.append('ad cap')
            if lim and 'indivisible' in lim['reason'].lower() and abs(spent[key]-lim['max_spend_usd'])>.001:fail.append('partial block')
        if any(not o or o['count'] is None or not b or (b.get('settles_on') or '')>cutoff or b['numerator'] is None or not b['denominator'] for d,o,b in items):
            if key in spent:
                bound=metrics[key]['secondary']
                if not (bound['status']=='partial_window' and bound.get('worst_case_pct',101)<=float(case['secondary_limit_pct']) and all(o and b and b['denominator'] for d,o,b in items)):fail.append('unsettled funding')
            continue
        cost=sum(d['spend_usd'] for d,o,b in items)
        n=sum(o['count'] for d,o,b in items)
        if key in spent and lim and lim['remaining_capacity'] is not None and spent[key]*n>lim['remaining_capacity']*cost+.001:fail.append('capacity')
        m=metrics.get(key)
        if not m:fail.append('missing measured option');continue
        pct=100*sum(b['numerator'] for d,o,b in items)/sum(b['denominator'] for d,o,b in items)
        if m.get('projection'):
            v=m['projection']
            if v['booking_usd']!=spent[key] or v['rollout_pct']>float(case['secondary_limit_pct']):fail.append('booking projection')
            continue
        if m['secondary']['value'] is None or abs(pct-m['secondary']['value'])>.00501:fail.append('unsupported secondary')
        if n and case['objective']=='cost_per_outcome' and abs(cost/n-m['primary']['value'])>.00501:fail.append('unsupported cost')
    if len(row['rationale'].split())>=70 or re.search(r'delivery_\d+',row['rationale'],re.I):
        fail.append('rationale length or ID')
    for log in trace['creative_review']:
        verdict=log['verdict']
        if log['condition'] and (log['scope'],log['ad_id']) in spent:
            if not verdict or verdict['passes'] is not True or verdict['frame'] not in (list(log['ocr']) or ['copy']):
                fail.append('approval evidence invalid')
            elif not verdict['description'].strip() or not verdict['evidence'].strip():
                fail.append('missing media observation')
        if verdict and not log.get('observations') and verdict['frame']!='copy':review.append('check model interpretation')
        if log['condition'] and not log['verdict']:
            if (log['scope'],log['ad_id']) in spent:fail.append('unverified placement funded')
            if 'pending visual approval' not in review:review.append('pending visual approval')
    comps=json.loads(row['comparisons_json'])
    if set(arms)!={c['comparison_id'] for c in comps if c['status']=='analyzed'}:fail.append('comparison coverage')
    for c in comps:
        if c['status']=='analyzed':
            caution=c.get('assignment_caution')
            if caution and not any(caution['quote'] in text for text in c['assignment_evidence']):fail.append('unsupported assignment statement')
            if set(c['arms'])!=arms[c['comparison_id']]:fail.append('wrong arms')
            if c['comparison_id'] in risky or c.get('risks'):
                if 'No winner' not in c['finding'] or re.search(r'\bwins\b|proved|caused|is the winner',c['finding'],re.I):fail.append('unsupported winner')
                if not any(p['status']=='proposed' for p in comps):fail.append('missing retest')
        else:
            if len(c['varied'])!=1 or case['secondary_metric'] not in c['decision_rule'] or case['objective'] not in c['decision_rule']:fail.append('test design')
            if 'estimated_cost_usd' in c and c['fits_budget']!=(c['estimated_cost_usd']<=float(row['unallocated_budget_usd'])):fail.append('test affordability')
    for x in json.loads(row['creative_recommendations_json']):
        if x['source_id'] not in refs:fail.append('unsupported edit')
    for aid,amount in re.findall(r'Fund (ad_\d+) in .*? with \$([0-9.]+)',row['rationale']):
        if not any(k[1]==aid and abs(v-float(amount))<.001 for k,v in spent.items()):fail.append('unsupported spend claim')
    if required-refs:review.append('incomplete reference coverage')
    return f"Evidence {len(required&refs)}/{len(required)}. Checked {len(groups)} eligible pairs, {len(arms)} comparisons and ${sum(spent.values()):g} allocated."
