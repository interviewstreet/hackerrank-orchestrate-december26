import sys,csv,json,collections
sys.path.insert(0,'code')
sys.path.insert(0,'code/evaluation')
from optimality import value_check
rows={q['case_id']:value_check(q,t) for q,t in zip(csv.DictReader(open('dataset/marketing_requests.csv')),map(json.loads,open('code/traces.jsonl')))}
print(collections.Counter(v.split()[0] for v in rows.values()))
print([(k,v) for k,v in rows.items() if v.startswith('review')][:30])
json.dump(rows,open('solver.json','w'))
