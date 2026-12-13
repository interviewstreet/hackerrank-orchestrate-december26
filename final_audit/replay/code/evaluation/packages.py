"""Fixed-option independent audit, enumerate all mutually exclusive buy sets."""
import itertools,re,json
from agent import data

def check_packages(q,t):
    text=q['question']
    markets={s['region']:s for s in data.scopes(q['case_id']) if s['eligible']}
    regular=re.findall(r'spend \$(\d+) on (ad_\d+) in ([^:]+?) for (\d+) qualifying orders from (\d+) installs with (\d+)',text)
    bundled=re.findall(r'\$(\d+) on (\w+) (ad_\d+) for (\d+)',text)
    counts={city:(int(n),int(b)) for b,n,city in re.findall(r'(\d+)(?: uninstall)? from (\d+) (\w+) installs',text)}
    units=[[(city,aid,int(cost),int(n),int(total),int(b))] for cost,aid,city,n,total,b in regular]
    if bundled:units.append([(city,aid,int(cost),int(n),*counts[city]) for cost,city,aid,n in bundled])
    cap=re.search(r'(\d+)% uninstall cap in every',text)
    choices=[]
    for flags in itertools.product((False,True),repeat=len(units)):
        buys=[b for take,unit in zip(flags,units) if take for b in unit]
        if not buys or len({b[0] for b in buys})!=len(buys):continue
        if sum(b[2] for b in buys)>float(q['budget_usd']):continue
        if 100*sum(b[5] for b in buys)>float(q['secondary_limit_pct'])*sum(b[4] for b in buys):continue
        for city,aid,cost,n,total,bad in buys:
            s=markets.get(city)
            if not s or (cap and 100*bad>int(cap[1])*total):break
            if s['max_spend_usd']!=None and cost>s['max_spend_usd']:break
            lim=data.ad_limit(s['scope_id'],aid,q['as_of'])
            if lim and (cost>lim['max_spend_usd'] or (lim['remaining_capacity']!=None and n>lim['remaining_capacity'])):break
        else:choices.append((sum(b[3] for b in buys),buys))
    best=max(n for n,b in choices)
    actual={(x['scope']['scope_id'],x['ad_variant_id']):x['allocation_usd'] for x in json.loads(t['output']['allocations_json'])}
    for n,buys in choices:
        if n!=best or actual!={(markets[city]['scope_id'],aid):cost for city,aid,cost,*rest in buys}:continue
        for city,aid,cost,count,total,bad in buys:
            projected=next(m['projection'] for m in json.loads(t['output']['decision_metrics_json']) if m['ad_variant_id']==aid and m['scope']['scope_id']==markets[city]['scope_id'])
            if (projected['qualifying_outcomes'],projected['installs'],projected['uninstalls'])!=(count,total,bad):break
        else:return f'package optimum {best} qualifying orders'
    return 'review fixed package'

