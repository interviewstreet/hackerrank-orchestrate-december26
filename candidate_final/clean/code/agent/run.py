import json
import re

from . import context, data, interpret, llm, planner, vision

COLUMNS = ["case_id", "allocations_json", "unallocated_budget_usd", "decision_metrics_json",
           "creative_recommendations_json", "comparisons_json", "evidence_refs_json", "rationale"]

def dumps(value):
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False)


def plan_case(case):
    terms = interpret.interpret(case)
    records = data.evidence(case)
    allowed,review=vision.screen(records,case,terms)
    if 'zero live-mode' in case['question']:
        for rec in records:
            checks=[data.latest([s for s in data.index('secondary_reports','delivery_id').get(did,[]) if s['metric']=='live_mode_misrouting_rate'],case['as_of']) for did in rec['deliveries']]
            rec['routing_ok']=all(s and s['denominator'] and s['numerator']==0 and (s['settles_on'] or '')<=case['as_of'] for s in checks)
            for s in checks:
                if s:rec['sources'].append((s['report_id'],f"Separate live routing audit {s['numerator']}/{s['denominator']}"))
        allowed=[r for r in allowed if r['routing_ok']]
    for r in records:r['bounds']=planner.audit_bound(case,r)
    plan,left=planner.allocate(case,allowed,terms)
    note=''
    if 'fixed booking options' in case['question']:
        plan,note=planner.signed_options(case,allowed)
        left=float(case['budget_usd'])-sum(a for r,a in plan)
    trace = {"case_id": case["case_id"], "as_of": case["as_of"], "terms": terms,
             "creative_review": review,
             "records": [{k: v for k, v in r.items() if k != "scope"} |
                         {"scope_id": r["scope"]["scope_id"], "eligible": r["scope"]["eligible"]}
                         for r in records]}
    # An unverifiable condition means we hold the money rather than guess.
    if terms["extra_conditions"]:
        plan, left = [], float(case["budget_usd"])

    chosen = [rec for rec, _ in plan]
    terms['model_reviewed']=any(v['verdict'] for v in review)
    relevant=[r for r in records if r['scope']['eligible']==1]
    comps = planner.comparisons(case, records)
    for comparison in comps:context.audit_assignment(comparison)
    creative, sources = [], [(case["case_id"], f"${float(case['budget_usd']):g} budget and "
                              f"{case['secondary_metric']} {case['secondary_operator']} {case['secondary_limit_pct']}%")]
    for rec in relevant:
        sources += rec["sources"]
    sources += [(c["comparison_id"], "completed comparison") for c in comps]

    q = case["question"]
    candidates=context.rank_copy(q,chosen) if len(chosen)>1 else chosen
    trace['copy_rank']=[r['ad_id'] for r in candidates]
    test=planner.proposal(case,records,[(r,a) for r in candidates for z,a in plan if z is r],left,comps)
    if test:
        for r in relevant:
            lim=data.ad_limit(r['scope']['scope_id'],r['ad_id'],case['as_of'])
            if lim:context.inventory(lim['reason'],case,left,test)
    if test:
        test['funding']='Separate proposal. No test spend included in rollout.'
        if 'result_date' not in test:
            test['timing']='Unverified. Confirm inventory, delivery rate and settlement before launch.'
        if 'estimated_cost_usd' not in test:
            test['pricing']='Obtain a two-arm quote including setup before authorizing.'
        elif not test['fits_budget']:
            test['shortfall_usd']=round(test['estimated_cost_usd']-left,2)
        if any(x.get('design_audit',{}).get('contamination_signal') for x in comps):
            from .retest import match_caption
            match_caption(test,comps,case)
            test['assignment_protocol']='Randomize once per eligible subject, at household level where required. Deduplicate before allocation, exclude prior exposure across devices and cohorts, freeze pacing, suppress post-assignment targeting and disable expansion. Analyze as assigned. No refills.'
            test['budget_gap']='Obtain delivery cost for each arm and setup. Additional approval = max(0, control cost + treatment cost + setup - reserve). No signed quote, so exact amount unknown.'
            test['analysis_plan']='Before launch set a minimum useful improvement and sample size. Require a mature intent-to-treat result supporting improvement and a compliant guardrail. Otherwise retain control.'
            # Keep the inherited launch gate.
            test['release']='Require a signed two-arm quote within the reserve and both mature reports by review. Otherwise defer. Retain control if evidence is inconclusive.'
            test['spending_ceiling_usd']=left
            test['decision_deadline']=case['decision_deadline']
            test['launch_authorized']=False
            if not left:test['pricing']='No funds after rollout. Require a separate two-arm quote with setup and incremental approval.'
            test['timing']='Defer. Require both arms to complete delivery and full outcome and guardrail windows before a new decision date.'
        comps.append(test)
        base=next(r for r in records if r['ad_id']==test['arms'][0].split()[0] and r['scope']['eligible'])
        copy=data.ad(base['ad_id']).get('ad_copy') or ''
        reference=copy[:180]
        if test['varied'][0]=='overlay timing':
            for item in review:
                if item['ad_id']==base['ad_id']:
                    for label,desc in item.get('observations',{}).items():
                        if 'Postal Service' in desc:
                            reference=label+' '+desc
                            test['arms'][1]='Show the poster instruction at '+label+' beside the booth presenter. Vary timing only.'
        if test['varied'][0]=='second sentence of the copy':
            sentences=re.split(r'(?<=[.!?]) +',copy)
            reference=sentences[min(1,len(sentences)-1)]
        if test['varied'][0] in ('opening shot','video opening'):
            segments=sorted(vision.windows(base,case),key=lambda v:v['segment_start_ms'])
            if segments:
                best=max(segments,key=lambda v:v['cta_clicks']/max(1,v['playbacks_at_start']))
                reference=f"{best['segment_start_ms']/1000:g}–{best['segment_end_ms']/1000:g}s"
                for v in segments:
                    rate=100*v['cta_clicks']/max(1,v['playbacks_at_start'])
                    sources.append((v['segment_report_id'],f"{v['segment_start_ms']}–{v['segment_end_ms']} ms, {v['cta_clicks']}/{v['playbacks_at_start']} = {rate:.2f} CTA clicks per 100 starts"))
                test['arms'][1]='Open with the existing '+reference+' segment. Keep the balance of the edit fixed.'
        clearance=next((l for l in review if l['ad_id']==base['ad_id'] and l['condition']),None)
        if clearance:
            verdict=clearance['verdict']
            if verdict and verdict['passes']:
                test['held_fixed'].append('Approved cue at '+verdict['frame']+': '+verdict['description'])
                # A proposed test cannot replace the approved opening.
                if test['varied'][0] in ('opening shot','video opening'):
                    test['varied']=['headline']
                    test['arms'][1]='Shorten the headline while keeping the required opening and eligibility terms intact.'
                    reference=copy[:180]
            else:
                test['decision_rule']='Obtain placement clearance for both arms first. '+test['decision_rule']
        creative.append(dict(ad_variant_id=base['ad_id'],element=test['varied'][0],reference=reference,
            proposed_change='Test only. '+test['arms'][1],source_id=base['ad_id'],reason=test['decision_rule']))
    for log in review:
        v=log['verdict']
        if v and v.get('passes') and isinstance(v.get('edit'),str):
            creative.append(dict(ad_variant_id=log['ad_id'],element='visible cue',reference=v['frame']+' '+v['description'],proposed_change='Keep the approved cue. '+v['evidence'],source_id=log['ad_id'],reason='The approved condition applies to this placement only.'))
    for rec in records:
        scope=rec['scope']
        active=any(t['delivery_id'] in rec['deliveries'] for t in data.visible(data.table('ab_tests'),case['as_of']))
        if not scope['eligible'] and not active:continue
        sources.append((scope['scope_id'],f"{scope['region']} {scope['channel']} eligible={scope['eligible']} cap={scope['max_spend_usd']}"))
        if test or active or terms['creative_requirement'] or any(v['ad_id']==rec['ad_id'] and v['condition'] for v in review):sources.append((rec['ad_id'],(data.ad(rec['ad_id']).get('ad_copy') or 'No body copy')[:200]))
        sources.extend(rec['sources'])
        lim=data.ad_limit(scope['scope_id'],rec['ad_id'],case['as_of'])
        if lim:sources.append((lim['limit_id'],lim['reason']))
    for log in review:
        v=log['verdict']
        if v:
            sources.append((log['ad_id'],v['frame']+' '+v['description']+' '+v['evidence']))
            for segment in log['segments']:
                sources.append((segment['segment_report_id'],f"Playback range {segment['segment_start_ms']} to {segment['segment_end_ms']} ms"))
        if log.get('observations'):
            ad=data.ad(log['ad_id'])
            sources.append((log['ad_id'],str(log['observations'])+' | CTA '+str(ad['cta'])+' | '+(ad['ad_copy'] or '')[:230]+(' | '+v['evidence'] if v else '')))
    trace['brief']=data.brief(case['campaign_id']).splitlines()[0]
    allocations = [{"ad_variant_id": r["ad_id"], "scope": {"scope_id": r["scope"]["scope_id"]},
                    "allocation_usd": int(a) if a == int(a) else a} for r, a in plan]
    for r in relevant:
        for did in r['deliveries']:
            sources.append((did,r['ad_id']+' in '+r['scope']['scope_id']+' delivery record'))
    peer=''
    if chosen:
        evidence,peer=context.benchmark(case,chosen[0])
        sources+=evidence
    from .explain import explain
    rationale=explain(case,terms,relevant,plan,left,review,test,comps,note,peer)
    assert len(rationale.split())<70 and not re.search(r'delivery_\d+',rationale)
    unique = dict(sources)
    row = {"case_id": case["case_id"], "allocations_json": dumps(allocations),
           "unallocated_budget_usd": f"{left:g}",
           "decision_metrics_json": dumps([planner.metric_row(r, case, terms) for r in relevant]),
           "creative_recommendations_json": dumps(creative), "comparisons_json": dumps(comps),
           "evidence_refs_json": dumps([{"source_id": k, "detail": v} for k, v in unique.items()]),
           "rationale": rationale}
    trace["output"] = row
    return row, trace
