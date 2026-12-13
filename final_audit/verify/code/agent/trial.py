"""Describe the actual experiment, with no winner inference from aggregate counts."""
from . import data
import re
from collections import defaultdict

def inspect(rows,case):
    notes=' '.join(t['assignment_method'] for t in rows).lower()
    bad=bool(re.search(r'overlap|legacy crm|replacement cohort|repeat shoppers|open countertop|opt-in reminder|refill|replenish|unlinked|already exposed|expansion|cross-list|contaminat|self.select',notes))
    random=all(re.search(r'\brandom(?:ized|ization)?\b',t['assignment_method'],re.I) for t in rows) and not bad and 'non-random' not in notes
    exclusive=not bad and bool(re.search('mutually exclusive|disjoint subjects|one eligible assignment per subject|passed deduplication',notes))
    deliveries=[];dims=set();elements=defaultdict(set);batches=defaultdict(set)
    for t in rows:
        did=t['delivery_id']
        d=data.index('delivery_report','delivery_id')[did][0]
        a=data.ad(d['ad_id'])
        scope=data.index('case_scopes','scope_id')[d['scope_id']][0]
        dims.add(tuple(scope[k] for k in ('country','region','audience','platform','channel','device','os','language','age_band')))
        for k in ('cta','media_path','ad_copy'):elements[k].add(a.get(k))
        windows=data.visible(data.index('video_segment_metrics','delivery_id').get(did,[]),case['as_of'])
        if windows:elements['playback'].add(tuple(sorted((v['segment_start_ms'],v['segment_end_ms']) for v in windows)))
        o,s=data.delivery_evidence(d,case['success_event'],case['secondary_metric'],case['as_of'])
        batches[t['arm_id']].add((d['scope_id'],d['ad_id'],s and s['window_days'],o and o['measurement_definition']))
        deliveries.append(dict(arm=t['arm_id'],delivery=did,ad=d['ad_id'],scope=d['scope_id'],
             outcome=o and o['report_id'],secondary=s and s['report_id'],mature=bool(o and s and s['denominator'])))
    risks=[]
    if bad:risks.append('roster overlap or noncomparable recruitment')
    if not exclusive:risks.append('exclusive assignment not established')
    if not random:risks.append('randomization not established')
    if len(dims)>1:risks.append('different audiences or placements')
    if any(len(x)>1 for x in batches.values()):risks.append('incompatible deliveries')
    if not all(x['mature'] for x in deliveries):risks.append('unsettled reports')
    changes=[k for k,v in elements.items() if len(v)>1]
    return dict(random_documented=random,exclusive_documented=exclusive,contamination_signal=bad,
        observed_changes=changes,interpretation='Package association only. A single causal change is not established by catalog fields.',
        inference='No primary significance test without independent assignment denominators or cost variance.',
        deliveries=deliveries),risks

def measure(arm,batch,case):
    from . import planner,interpret
    terms=interpret.interpret(case)
    cost=sum(d['spend_usd'] for d,o,s in batch)
    n=sum(o['count'] for d,o,s in batch) if all(o for d,o,s in batch) else None
    x=y=None
    if all(s and s['denominator'] for d,o,s in batch):
        x=sum(s['numerator'] for d,o,s in batch);y=sum(s['denominator'] for d,o,s in batch)
    p=n
    if case['objective']=='cost_per_outcome':p=cost/n if n else None
    if case['objective']=='net_value':
        d=batch[0][0]
        v=planner.unit_value(dict(ad_id=d['ad_id'],scope={'scope_id':d['scope_id']}),case,terms)
        p=n*(v-float(case['incentive_cost_usd'] or 0))-cost if n is not None and v else None
    return dict(arm=arm,deliveries=[d['delivery_id'] for d,o,s in batch],spend_usd=round(cost,2),
      objective=case['objective'],primary=round(p,4) if p is not None else None,events=n,
      numerator=x,denominator=y,secondary_pct=round(100*x/y,4) if y else None)

def finish(audit,metrics,risks):
    audit['batches']=metrics
    if risks or len(metrics)!=2:return
    if all(m['denominator'] and 0<=m['numerator']<=m['denominator'] for m in metrics):
        from scipy.stats import fisher_exact
        table=[[m['numerator'],m['denominator']-m['numerator']] for m in metrics]
        audit['secondary_sensitivity']=dict(method='Fisher two-sided, exploratory only if denominators are independent binary units. No causal interpretation or selection.',p=round(float(fisher_exact(table).pvalue),8))
