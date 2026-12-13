from pathlib import Path as P
p=P('code/agent/planner.py')
s=p.read_text('utf8').replace('        trial.finish(audit,metrics,risks)',"""        pending=[]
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
                    pending.append(item)
        if pending:audit['pending_reports']=pending
        trial.finish(audit,metrics,risks)""")
p.write_text(s,encoding='utf8')
p=P('code/evaluation/verify.py')
s=p.read_text('utf8').replace("    if 'secondary_sensitivity' in audit:", """    for item in audit.get('pending_reports',[]):
        did=item['delivery_id']
        ensure_pending=next((r for table in ('outcome_reports','secondary_reports') for r in data.index(table,'delivery_id').get(did,[]) if r['report_id']==item['report_id'] and r['reported_on']<=q['as_of']),None)
        require(did in source and ensure_pending and all(ensure_pending[k]==item[k] for k in ('reported_on','settles_on')),'pending report timeline')
        if 'denominator' in item:
            require(item['denominator']==ensure_pending['denominator'] and item['window_days']==ensure_pending['window_days'],'pending denominator')
    if 'secondary_sensitivity' in audit:""")
p.write_text(s,encoding='utf8')

