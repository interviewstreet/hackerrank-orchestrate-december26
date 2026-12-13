"""Reconstruct a one-line intervention from the eligible historical arms."""
from . import data

def match_caption(test,comparisons,case):
    clean_scopes={s['scope_id'] for s in data.scopes(case['case_id']) if s['eligible']}
    control=test['arms'][0].split()[0]
    candidates=set()
    for comparison in comparisons:
        design=comparison.get('design_audit',{})
        if not design.get('contamination_signal') or design.get('observed_changes')!=['ad_copy']:
            continue
        allowed=[x for x in design['deliveries'] if x['scope'] in clean_scopes]
        if len(allowed)!=2 or len({x['arm'] for x in allowed})!=2:continue
        if control not in {x['ad'] for x in allowed}:continue
        for rec in allowed:
            if rec['ad']==control:continue
            a,b=data.ad(control),data.ad(rec['ad'])
            if any(a.get(k)!=b.get(k) for k in ('campaign_id','cta','media_path','ad_source')):continue
            lead,separator,rest=(b.get('ad_copy') or '').partition('\n')
            if not (separator and lead.strip() and rest==a.get('ad_copy')):continue
            if not any(lead in phrase for phrase in comparison['varied']):continue
            candidates.add((rec['ad'],lead,comparison['comparison_id']))
    if len(candidates)!=1:return
    ad,lead,source=candidates.pop()
    test['varied']=['opening line of caption']
    test['arms'][1]=f'Prepend only “{lead}” to the control caption. Leave the existing text intact.'
    test['held_fixed']+=['original caption after the added line','media and playback window','eligibility and pacing']
    test['source_comparison']=source
    test['treatment_copy_source']=ad
    if 'household' in case['question'].lower():
        test['decision_rule']=test['decision_rule'].replace('eligible users','eligible households')

