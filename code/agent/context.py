"""Match evidence to questions and evaluate time-limited trial slots."""
import re, math
from datetime import datetime,timedelta
from sklearn.feature_extraction.text import TfidfVectorizer
from . import data

def rank_copy(q,records):
    """Select the relevant source for a copy test, with no effect on budgets."""
    if len(records)<2:return records
    texts=[data.ad(r['ad_id']).get('ad_copy') or '' for r in records]
    mat=TfidfVectorizer(analyzer='char_wb',ngram_range=(3,5)).fit_transform([q]+texts)
    scores=(mat[1:]@mat[0].T).toarray().ravel()
    return [records[i] for i in sorted(range(len(records)),key=lambda i:-scores[i])]

def inventory(rule,case,left,test):
    overlay=re.search(r'overlay begins (\d{4}-\d\d-\d\d).*?Media is \$(\d+) per arm with no setup charge.*?takes (\d+) unique.*?with (\d+) available.*?assign (\d+) per arm each day',rule)
    if 'per arm per day' not in rule and not overlay:return
    start=re.search(r'(?:Start|slot is) ([A-Za-z]+ \d+)',rule)
    lag=re.search(r'allow (\d+|one|two|three)(?: more)? days after delivery',rule,re.I)
    if not (start or overlay) or not lag:return
    day=datetime.fromisoformat(overlay[1]).date() if overlay else datetime.strptime(start[1]+' '+case['as_of'][:4],'%B %d %Y').date()
    days=int({'one':'1','two':'2','three':'3'}.get(lag[1],lag[1]))
    options=[]
    review=re.search(r'(?:by |review is on |the )([A-Z][a-z]+ \d{1,2})(?= result deadline| readout|[.?])',case['question'])
    deadline=case['decision_deadline']
    if review:
        deadline=str(datetime.strptime(review[1]+' '+case['as_of'][:4],'%B %d %Y').date())
    def add(name,price,n,cap,speed):
        duration=math.ceil(n/speed)
        end=str(day+timedelta(days=duration+days))
        options.append(dict(slot=name,estimated_cost_usd=price,available_for_test_usd=left,
            required_per_arm=n,available_per_arm=cap,delivery_days=duration,review_days=days,
            daily_per_arm=speed,start_date=str(day),delivery_complete=str(day+timedelta(days=duration)),
            result_date=end,fits_budget=price<=left,fits_inventory=n<=cap,fits_deadline=end<=case['decision_deadline'],
            review_deadline=deadline,fits_review=end<=deadline))
    if overlay:
        price,n,cap,speed=map(int,overlay.groups()[1:])
        add('overlay',2*price,n,cap,speed)
        options[-1].update(per_arm_usd=price,setup_usd=0)
    for name,desc in re.findall(r'(\w+) costs ([^.]+)',rule):
        add(name,int(re.search(r'\$(\d+)',desc)[1]),int(re.search(r'needs (\d+)',desc)[1]),
            int(re.search(r'has (\d+)',desc)[1]),int(re.search(r'(\d+) per arm per day',desc)[1]))
    single=re.search(r'\$(\d+) for each arm.*?\$(\d+) once.*?book (\d+).*?with (\d+) available.*?and (\d+) assigned',rule)
    if single:
        price,fee,n,cap,speed=map(int,single.groups())
        add('reserved',2*price+fee,n,cap,speed)
        options[-1].update(per_arm_usd=price,setup_usd=fee)
    if not options:return
    feasible=[o for o in options if o['fits_inventory'] and o['fits_budget'] and o['fits_review']]
    test.update(max(feasible or options,key=lambda o:o['required_per_arm']),options=options)
    if not feasible:
        def gaps(o):
            return dict(extra_budget_usd=max(0,o['estimated_cost_usd']-left),
               extra_users_per_arm=max(0,o['required_per_arm']-o['available_per_arm']),
               earliest_readout=o['result_date'])
        test.update(slot=None,remedy='Do not launch. Renegotiate deficient inputs or postpone the decision.',
                    alternatives={o['slot']:gaps(o) for o in options})

def reference(case):
    """External extract explicitly requested by delivery ID. Never join it to rollout spend."""
    m=re.search(r'Use (delivery_\d+) as the reference extract',case['question'],re.I)
    if not m:return None
    ds=data.index('delivery_report','delivery_id').get(m[1],[])
    if not ds or ds[0]['delivery_date']>case['as_of']:return None
    d=ds[0];s=data.index('case_scopes','scope_id')[d['scope_id']][0];a=data.ad(d['ad_id'])
    if s['case_id'] not in (None,case['case_id']) or a['campaign_id']!=case['campaign_id']:return None
    return d,s,a

def benchmark(case,base):
    ref=reference(case)
    if not ref:return [],''
    d,s,a=ref
    def reports(did):return data.visible(data.index('outcome_reports','delivery_id').get(did,[]),case['as_of'])
    def window(did):
        return next((r['measurement_definition'].split('Reporting window ')[-1] for r in reports(did) if 'Reporting window ' in (r['measurement_definition'] or '')),None)
    did=d['delivery_id']
    aligned=all(s[k]==base['scope'][k] for k in ['region','audience','channel','language'])
    matching=bool(window(did) and window(did)==window(base['deliveries'][0]))
    qual=any(r['event']==case['success_event'] and r['count'] is not None and (r['settles_on'] or '')<=case['as_of'] for r in reports(did))
    refs=[(did,f"{d['interactions']} interactions on {d['impressions']} impressions"),(d['ad_id'],a['ad_copy'] or a['brand']),(s['scope_id'],s['audience'])]
    refs.extend((r['report_id'],r['measurement_definition'] or r['event']) for r in reports(did))
    missing=[label for ok,label in [(aligned,'audience or placement'),(matching,'reporting window'),(qual,'qualifying event')] if not ok]
    note=f"{a['brand']} recorded {100*d['interactions']/d['impressions']:.2f}% interactions per impression."
    if missing:note+=" Do not use this target until you can match the "+' and '.join(missing)+'.'
    else:note+=' Use it as a descriptive benchmark only.'
    return refs,note

def audit_assignment(comparison):
    """Retrieve an exact supporting excerpt, never authorize pooling or a winner."""
    from . import llm
    import os
    if os.getenv("CAMPAIGN_PILOT")=="1":return
    if 'assignment independence unverified' not in comparison.get('risks',[]):return
    evidence=comparison['assignment_evidence']
    contract=llm.schema(quote='str',concern={'enum':['different eligibility','repeat exposure','uncertain assignment','unsettled outcome','uncertain']})
    result=llm.ask('Identify why these batches may not be comparable. Give a contiguous verbatim quote of 6 to 24 words from the assignment notes. Classify the specific concern. Do not infer causality.',evidence,[],contract,'assignment')
    if result and 6<=len(result['quote'].split())<=24 and any(result['quote'] in line for line in evidence) and result['concern']!='uncertain':
        comparison['assignment_caution']=result
