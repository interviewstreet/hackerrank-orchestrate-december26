from pathlib import Path as P
import csv,json
def read(p):
 with open(p,encoding='utf-8-sig') as f:return {r['case_id']:r for r in csv.DictReader(f)}
def compare(rows,col,fields):
 return {(i,*(str(x.get(k)).casefold() for k in fields)) for i,r in rows.items() for x in json.loads(r[col+'_json'])}
a=read('sample_predictions.csv');b=read('dataset/sample_output.csv')
assert set(a)==set(b) and len(a)==37
def key(r):
 return sorted((x['scope']['scope_id'],x['ad_variant_id'],float(x['allocation_usd'])) for x in json.loads(r['allocations_json']))
print('Allocation + reserve',sum(key(a[i])==key(b[i]) and abs(float(a[i]['unallocated_budget_usd'])-float(b[i]['unallocated_budget_usd']))<.005 for i in b))
for col,fields in [('comparisons',['comparison_id','status']),('creative_recommendations',['ad_variant_id','element']),('evidence_refs',['source_id'])]:
 p,g=(compare(rows,col,fields) for rows in (a,b))
 print(col,len(p&g),len(p),len(g))
 if col=='evidence_refs':
  with open('sample_evidence_gaps.csv','w',encoding='utf8',newline='') as f:
   w=csv.writer(f);w.writerow(['case_id','source_id','side'])
   for key in sorted(g^p):w.writerow([*key,'sample only' if key in g else 'prediction only'])

