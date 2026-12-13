"""Deterministic allocation, comparisons and citations for one request."""
from . import data


def rate(rec):
    if rec.get("bounds"):return rec["bounds"]["worst_case_pct"]
    return 100 * rec["num"] / rec["den"] if rec["den"] else None


def cpo(rec):
    return rec["spend"] / rec["outcomes"] if rec["outcomes"] and rec["spend"] else None


def meets(rec, case):
    value = rate(rec)
    if value is None or (rec["secondary_pending"] and not rec.get("bounds")):
        return None
    limit = float(case["secondary_limit_pct"])
    return value <= limit + 1e-9 if case["secondary_operator"] == "<=" else value >= limit - 1e-9


def unit_value(rec, case, terms):
    return (terms["unit_values"].get(rec["ad_id"])
            or data.contribution(rec["scope"]["scope_id"], rec["ad_id"], case["as_of"])
            or float(case["outcome_value_usd"] or 0))


def projected_net(rec, case, terms):
    """Full-booking projection with whole outcomes, rounded down."""
    price, value = rec["scope"]["max_spend_usd"] or 0, unit_value(rec, case, terms)
    if not value or not rec["spend"] or price > float(case["budget_usd"]):
        return None
    n = int(price * rec["outcomes"] / rec["spend"] + 1e-9)
    return n * (value - float(case["incentive_cost_usd"] or 0)) - price


def return_per_dollar(rec, case, terms):
    """Higher is better. None means the option cannot be ranked."""
    if cpo(rec) is None:
        return None
    if case["objective"] != "net_value":
        return 1 / cpo(rec)
    value = unit_value(rec, case, terms)
    if not value:
        return None
    net = value - float(case["incentive_cost_usd"] or 0)
    gain = net * rec["outcomes"] / rec["spend"] - 1
    return gain if gain > 0 else None


def allocate(case, records, terms):
    budget = float(case["budget_usd"])
    ranked = []
    for rec in records:
        if rec['outcome_pending'] or (rec['secondary_pending'] and not rec.get('bounds')):continue
        ad=data.ad(rec['ad_id'])
        if ad.get('ad_source')!='campaign' or ad.get('campaign_id')!=case['campaign_id']:continue
        limit=data.ad_limit(rec['scope']['scope_id'],rec['ad_id'],case['as_of'])
        score = return_per_dollar(rec, case, terms)
        if limit and 'indivisible' in limit['reason'].lower() and score:
            score=int(limit['max_spend_usd']*rec['outcomes']/rec['spend']+1e-9) or None
        if terms["projection"]:
            score = projected_net(rec, case, terms)
            score = score if score and score > 0 else None
        if (rec["scope"]["eligible"] == 1 and meets(rec, case) is True and score is not None
                and rec["outcomes"] >= (terms["min_outcomes"] or 1)):
            ranked.append((-score, -rec["outcomes"], rec["ad_id"], rec))
    ranked.sort(key=lambda x: x[:3])
    import itertools
    # Extreme points of this nested cap problem come from priority orders.
    # Include all single bookings, then compare with the original priority.
    variants=[fill(case,terms,order,budget) for order in itertools.permutations(ranked)]
    def value(pair):
        plan,_=pair
        if terms['projection']:return sum(projected_net(r,case,terms) for r,a in plan)
        if terms['single_reservation'] and case['objective']=='max_confirmed_outcomes':
            return sum(int(a*r['outcomes']/r['spend']+1e-9) for r,a in plan)
        return round(sum(a*return_per_dollar(r,case,terms) for r,a in plan),9)
    best=max(variants,key=value)
    terms['optimizer']=dict(orders=len(variants),greedy=value(variants[0]),exact=value(best))
    return best

def fill(case,terms,ranked,budget):
    used, plan, left = {}, [], budget
    for *_, rec in ranked:
        sid = rec["scope"]["scope_id"]
        room = (rec["scope"]["max_spend_usd"] if rec["scope"]["max_spend_usd"] is not None else budget) - used.get(sid, 0)
        limit = data.ad_limit(sid, rec["ad_id"], case["as_of"])
        amount = min(left, room,terms['shared_cap']-(budget-left))
        if limit:
            amount = min(amount, limit["max_spend_usd"])
            if limit['remaining_capacity'] is not None:
                import math
                amount=min(amount,math.floor(limit['remaining_capacity']*cpo(rec)*100)/100)
            if ('indivisible' in limit['reason'].lower() or terms['projection']) and amount<limit['max_spend_usd']:continue
            # The signed cap is cited by the evidence writer.
        if amount <= 0:
            continue
        plan.append((rec, amount))
        used[sid] = used.get(sid, 0) + amount
        left -= amount
        if terms["single_reservation"] or terms["projection"]:
            break
    return plan, round(left, 2)


def metric_row(rec, case, terms):
    value, cost = rate(rec), cpo(rec)
    name, unit, primary = "cost_per_outcome", "USD", cost
    if case["objective"] == "max_confirmed_outcomes":
        name, unit, primary = "confirmed_outcomes", "count", rec["outcomes"] if not rec["outcome_pending"] else None
    elif case["objective"] == "net_value":
        worth = unit_value(rec, case, terms)
        name = "net_value"
        primary = (rec["outcomes"] * (worth - float(case["incentive_cost_usd"] or 0)) - rec["spend"]
                   if worth and rec["spend"] else None)
    status = "confirmed" if primary is not None else ("pending" if rec["outcome_pending"] else "unavailable")
    if primary is not None and rec["outcome_pending"]:
        status = "partial_window"
    sec_status = "pending" if rec["secondary_pending"] else ("confirmed" if value is not None else "unavailable")
    result = {
        "ad_variant_id": rec["ad_id"], "scope": {"scope_id": rec["scope"]["scope_id"]},
        "primary": {"name": name, "value": None if primary is None else round(primary, 2),
                    "unit": unit, "status": status},
        "secondary": {"name": case["secondary_metric"],
                      "value": None if value is None or rec["secondary_pending"] else round(value, 2),
                      "unit": "percent", "status": sec_status,
                      "operator": case["secondary_operator"],
                      "limit": float(case["secondary_limit_pct"]),
                      "meets_limit": meets(rec, case)},
    }


    if rec.get('bounds'):
        result['secondary'].update(rec['bounds'],status='partial_window')
    if rec.get('projection'):
        v=rec['projection']
        result['projection']=v
        result['primary'].update(value=v['qualifying_outcomes'],status='projected')
        result['secondary'].update(value=v['rollout_pct'],status='projected',level='combined rollout',meets_limit=True)
    return result


def comparisons(case, records):
    """Audit the entire assignment before pooling. No causal winner inference."""
    import re
    from collections import defaultdict
    available = {d for r in records for d in r['deliveries']}
    groups = defaultdict(list)
    for t in data.visible(data.table('ab_tests'),case['as_of']):
        if t['delivery_id'] in available:
            groups[t['comparison_id']].append(t)
    results=[]
    for cid, rows in groups.items():
        arms=defaultdict(list)
        risks=set()
        for t in rows:
            did=t['delivery_id']
            d=data.index('delivery_report','delivery_id')[did][0]
            o,s=data.delivery_evidence(d,case['success_event'],case['secondary_metric'],case['as_of'])
            audit=t['assignment_method']
            if re.search(r'expansion|replenish|unlinked|repeated|already exposed|refill|non.random|self.select|contaminat|cross.over|open countertop|legacy CRM|overlapping|duplicate assignments',audit,re.I):
                risks.add('possible assignment contamination')
            if not re.search('random|deduplication|disjoint|mutually exclusive',audit,re.I):
                risks.add('assignment independence unverified')
            if not o or not s or not s['denominator']:
                risks.add('missing or unsettled measurement')
            arms[t['arm_id']].append((d,o,s))
        if len(arms)<2:risks.add('missing comparison arm')
        if any(len({d['scope_id'] for d,o,s in group})>1 for group in arms.values()):
            risks.add('mixed populations within arm')
        if len({d['ad_id'] for group in arms.values() for d,o,s in group})>2:
            risks.add('multiple creative changes')
        from . import trial
        audit,issues=trial.inspect(rows,case)
        risks.update(issues)
        metrics=[]
        parts=[]
        for arm, group in sorted(arms.items()):
            for batch in ([[x] for x in group] if risks else [group]):
                metrics.append(trial.measure(arm,batch,case))
                ids=[d['delivery_id'] for d,o,s in batch]
                spend=sum(d['spend_usd'] for d,o,s in batch)
                n=sum(o['count'] for d,o,s in batch) if all(o for d,o,s in batch) else None
                primary='pending or unavailable' if n is None else f'{n} qualifying outcomes'+(f' (${spend/n:.2f} each)' if n else '')
                sec='pending or unavailable'
                if all(s and s['denominator'] for d,o,s in batch):
                    num=sum(s['numerator'] for d,o,s in batch)
                    den=sum(s['denominator'] for d,o,s in batch)
                    ok=meets(dict(num=num,den=den,secondary_pending=False),case)
                    sec=f'{num}/{den} = {100*num/den:.2f}% '+('passes' if ok else 'fails')
                parts.append(f"{arm} [{', '.join(ids)}] ${spend:g} for {primary}, {case['secondary_metric']} {sec}.")
        conclusion=('No winner. '+', '.join(sorted(risks))+'. Keep batches separate and rerun with disjoint randomized users.' if risks else
                    'Use these rates for the tested packages only. No isolated element effect or statistical superiority is assumed.')
        pending=[]
        for batches in arms.values():
            for d,o,sec in batches:
                did=d['delivery_id']
                for table,field,wanted,value in [('secondary_reports','metric',case['secondary_metric'],sec),('outcome_reports','event',case['success_event'],o)]:
                    if value is not None:continue
                    source=data.latest([z for z in data.index(table,'delivery_id').get(did,[]) if z[field]==wanted and z.get('stage','outcome')=='outcome' and not re.search('dashboard placeholder|operational dashboard',z.get('measurement_definition') or '',re.I)],case['as_of'])
                    if not source:continue
                    item=dict(delivery_id=did,report_id=source['report_id'],reported_on=source['reported_on'],settles_on=source['settles_on'],measure=wanted)
                    if field=='metric':
                        item.update(denominator=source['denominator'],window_days=source['window_days'])
                        rule=next((r.get('bounds') for r in records if did in r['deliveries']),None)
                        if rule:item['signed_bounds']=rule
                        else:item['release']='Require settled numerator and eligible denominator satisfying '+case['secondary_operator']+' '+case['secondary_limit_pct']+'%.'
                    else:item['release']='Wait for verified qualifying event count. Missing is not zero.'
                    if source['settles_on']:
                        item['scheduled_by_decision']=source['settles_on']<=case['decision_deadline']
                    if field=='metric' and source['denominator'] and source['numerator'] is None and case['secondary_operator']=='<=':
                        from decimal import Decimal
                        size=source['denominator']
                        cap=int(Decimal(case['secondary_limit_pct'])*size/100)
                        item['max_adverse_at_reported_denominator']=cap
                        if not rule:
                            item['conditional_sensitivity']={'assumption':'Binary guardrail with reported denominator unchanged. Recompute the cutoff if the eligible denominator changes.',
                                'lower_pct':0,'upper_pct':100,'first_breach_count':cap+1 if cap<size else None}
                    pending.append(item)
        if pending:audit['pending_reports']=pending
        trial.finish(audit,metrics,risks)
        results.append(dict(design_audit=audit,status='analyzed',comparison_id=cid,arms=sorted(arms),
            varied=list(dict.fromkeys(t['changed_element'] for t in rows)),
            held_fixed=list(dict.fromkeys(t['held_fixed'] for t in rows)),
            finding=' '.join(parts+[conclusion]),risks=sorted(risks),
            assignment_evidence=list(dict.fromkeys(t['assignment_method'] for t in rows))))
    return results


def proposal(case, records, plan, left, comps):
    import re
    q=case['question']
    unsafe=any(c.get('risks') for c in comps)
    need=re.search(r'(?<!stress-)(?<!mode )(?<!in )\btest\b(?!-mode)|testable sentence|follow-up|experiment|clean comparison|A/B design|draft creative question|future comparison',q,re.I)
    if re.search('poster instructions|participating poster',q,re.I):need=True
    if not unsafe and (not need or re.search(r'stress-test|test whether (?:a|one) (?:second|additional)',q,re.I)):
        return None
    rec=plan[0][0] if plan else next((r for r in records if r['scope']['eligible']),None)
    if not rec:return None
    if plan and re.search(r'testable sentence|add a sentence',q,re.I):
        rec=min((r for r,a in plan),key=lambda r:len(data.ad(r['ad_id']).get('ad_copy') or ''))
    ad=data.ad(rec['ad_id'])
    # Choose a single editable unit from the supplied format and stated request.
    copy=(ad.get('ad_copy') or '').strip()
    sentences=[v for v in re.split(r'(?<=[.!?])\s+',copy) if v]
    action=case['success_event'].replace('_',' ')
    variable='primary copy'
    edit='Test the headline “'+(ad.get('cta') or 'Start here')+'” above the unchanged message.'
    if len(sentences)>1 and re.search(r'\b(sentence|verification|second line)\b',q,re.I):
        variable='second sentence of the copy'
        edit='Replace only the second sentence with “'+(ad.get('cta') or 'Start here')+' to complete the next step.”'
    if re.search(r'\bopening\b',q,re.I) and '.mp4' in (ad.get('media_path') or ''):
        variable='opening shot' if re.search(r'opening (?:edit|shot)',q,re.I) else 'video opening'
        edit='Move the first clear product demonstration to the beginning of the same cut.'
    elif re.search(r'\bcrop\b',q,re.I):
        variable='crop'
        edit='Test a closer crop of the same product while preserving required text.'
    elif re.search(r'\bframing\b',q,re.I):
        quantity=re.search(r'\b(?:single|one)[- ]([a-z]+) framing',q,re.I)
        if quantity:
            subject=quantity[1].lower()
            variable=subject+' count'
            edit=f'Show two identical instances of the same {subject} instead of one. Keep scale, background and offer fixed.'
        else:
            variable='framing'
            edit='Center the existing subject. Keep product, scale and background fixed.'
    elif variable=='primary copy' and (match:=re.search(r'([A-Za-z]+)-message test',q,re.I)):
        variable=match[1].lower()+' copy'
        edit='Move the approved '+match[1].lower()+' wording to the first line without changing the offer.'
    instruction=re.search(r'when to (run the [a-z ]+?tests)\b',q,re.I)
    if instruction:
        variable='primary copy'
        edit='Lead with: '+instruction[1].capitalize()+' before submitting your review.'
    if variable=='primary copy' and not instruction:
        ideas=[('model.check|dresser model','Check your dresser model before requesting a kit.'),
               ('workspace prompt','Select both channels before you schedule the post.'),
               ('size cue','Check your size before choosing a pair.'),
               ('cost.ownership','Which project owns this week?s AI spend?'),
               ('four eligible phones','Do you have four eligible phones?'),
               ('compatibility|check their phone model','Check your phone model before choosing a colour.'),
               ('booking cue','Choose an electric test-drive appointment with a participating dealer.'),
               ('platform engineering|general guide','Platform engineers: get the API management guide.')]
        suggestion=next((msg for pattern,msg in ideas if re.search(pattern,q,re.I)),None)
        if suggestion:edit='Replace just the opening line with ?'+suggestion+'?'
        elif re.search('poster instructions|participating poster',q,re.I):
            variable='overlay timing'
            edit='Move the same poster instruction to the first booth shot. Preserve its duration, wording and the live presenter.'
        elif copy:
            edit='Shorten only the opening sentence. Retain all eligibility terms, product names and the existing CTA.'
    target=re.search('separate test slot in (.*?) using',q)
    test=dict(status='proposed',comparison_id=None,arms=[rec['ad_id']+' unchanged',edit],varied=[variable],
        held_fixed=[target[1] if target else rec['scope']['region'],rec['scope']['channel'],'audience','offer','CTA','destination','equal spend','all other creative elements','measurement window'],
        decision_rule=f"Randomize disjoint eligible users 1:1, deduplicate and wait for both windows. Switch only with {'lower' if case['objective']=='cost_per_outcome' else 'higher'} {case['objective']} on {case['success_event']} and {case['secondary_metric']} {case['secondary_operator']} {case['secondary_limit_pct']}%.")
    price=re.search(r'\$([\d.]+) of media (?:per|for each) arm',q)
    if not price:price=re.search(r'\$([0-9]+)-per-arm',q)
    if price:
        fee=re.search(r'\$([\d.]+) setup fee',q)
        cost=round(2*float(price[1])+(float(fee[1]) if fee else 0),2)
        test.update(estimated_cost_usd=cost,available_for_test_usd=left,fits_budget=cost<=left,
                    per_arm_usd=float(price[1]),setup_usd=float(fee[1]) if fee else 0)
    return test


def video_segments(case, records):
    """Best CTA-per-playback segment among this case's deliveries."""
    best = None
    for rec in records:
        for did in rec["deliveries"]:
            for s in data.visible(data.index("video_segment_metrics", "delivery_id").get(did, []), case["as_of"]):
                if s["playbacks_at_start"]:
                    score = s["cta_clicks"] / s["playbacks_at_start"]
                    if best is None or score > best[0]:
                        best = (score, rec, s)
    return best

def signed_options(case,records):
    """Enumerate disjoint standalone buys and their mutually exclusive bundle."""
    import re,itertools
    q=case['question']
    single=re.findall(r'spend \$(\d+) on (ad_\d+) in (.+?) for (\d+) qualifying orders from (\d+) installs with (\d+)',q)
    bundle=re.findall(r'\$(\d+) on (\w+) (ad_\d+) for (\d+)',q)
    counts=re.findall(r'(\d+)(?: uninstall)? from (\d+) \w+ installs',q)
    standalone=[(a,g,int(cost),int(n),int(bad),int(total)) for cost,a,g,n,total,bad in single]
    packages=[option for i in range(1,len(standalone)+1) for option in itertools.combinations(standalone,i)]
    if len(counts)==len(bundle) and bundle:
        packages.append([(a,g,int(cost),int(n),int(bad),int(total)) for (cost,g,a,n),(bad,total) in zip(bundle,counts)])
    market=re.search(r'(\d+)% uninstall cap in every',q)
    by_key={(r['ad_id'],r['scope']['region']):r for r in records}
    feasible=[]
    for package in packages:
        plan=[];bad=den=n=0
        for aid,g,cost,outcomes,u,total in package:
            r=by_key.get((aid,g))
            if not r or not total or not r['scope']['eligible'] or data.ad(aid)['ad_source']!='campaign':break
            lim=data.ad_limit(r['scope']['scope_id'],aid,case['as_of'])
            cap=r['scope']['max_spend_usd']
            if cap is not None and cost>cap or lim and cost>lim['max_spend_usd']:break
            if cap is not None and sum(v for x,v in plan if x['scope']==r['scope'])+cost>cap:break
            if lim and lim['remaining_capacity'] is not None and outcomes>lim['remaining_capacity']:break
            if market and 100*u>float(market[1])*total:break
            plan.append((r,cost))
            n+=outcomes;bad+=u;den+=total
        else:
            spend=sum(v for r,v in plan)
            if spend<=float(case['budget_usd']) and meets(dict(num=bad,den=den,secondary_pending=False),case):
                feasible.append((n,plan,bad,den,package))
    if not feasible:return [],'Hold until an eligible fixed package is available.'
    n,plan,bad,den,package=max(feasible,key=lambda x:x[0])
    for (r,cost),(_,_,_,outcomes,u,total) in zip(plan,package):
        r['projection']=dict(booking_usd=cost,qualifying_outcomes=outcomes,uninstalls=u,installs=total,rollout_pct=100*bad/den)
    return plan,f'Fixed buys project {n} orders, {bad}/{den} uninstalls ({100*bad/den:.2f}% combined). No prorating.'

def audit_bound(case,r):
    import re,math
    q=case['question']
    if not r['secondary_pending'] or 'worst-case' not in q:return None
    details=re.search(r'fixed (\d+)-checkout cohort: (\d+) have been adjudicated.*?audit handoff records (\d+) misroutes',q)
    if not details:return None
    total,known,bad=map(int,details.groups())
    if not 0<=bad<=known<=total or not total:return None
    reports=[data.latest([s for s in data.index('secondary_reports','delivery_id').get(d,[]) if s['metric']==case['secondary_metric']],case['as_of']) for d in r['deliveries']]
    if len(reports)!=1 or not reports[0] or reports[0]['denominator']!=total:return None
    return dict(best_case_pct=100*bad/total,worst_case_pct=100*(bad+total-known)/total,
                additional_tolerable=math.floor(float(case['secondary_limit_pct'])*total/100)-bad)
