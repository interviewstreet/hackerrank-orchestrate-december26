from pathlib import Path as P
import csv,json,collections,hashlib,re,shutil
def read(p):
 with P(p).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def write(name,rows):
 with P(name).open('w',encoding='utf8',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def verdict(p):
 return dict(re.findall(r'\| (case_\d+) \| (\w+) \|',P(p).read_text('utf8')))
old=verdict('../baseline_465/code/evaluation/evaluation.md');legacy=verdict('original_eval/code/evaluation/evaluation.md')
new=verdict('code/evaluation/evaluation.md');print(*map(collections.Counter,[old.values(),legacy.values(),new.values()]))
assert len(new)==len(old)==len(legacy)==500
timeline=read('timeline.csv')
audit=[];changes=[];remaining=[]
for b,r,z,q in zip(read('../baseline_465/output.csv'),read('output.csv'),read('assessment_500.csv'),read('dataset/marketing_requests.csv'),strict=True):
 i=q['case_id'];assert b['case_id']==r['case_id']==z['case_id']==i and z['verdict']==new[i]
 diff=b['allocations_json']!=r['allocations_json']
 changes.append(dict(case_id=i,changed=diff,before=b['allocations_json'],after=r['allocations_json'],reason=r['rationale'] if diff else '',baseline=old[i],legacy_candidate=legacy[i],independent=new[i]))
 if old[i]=='PASS' and new[i]=='PASS':continue
 lines=[x for x in timeline if x['case_id']==i]
 issues=json.loads(z['uncertainty_evidence']) if z['uncertainty']=='REVIEW' else []
 missing=[x for x in lines if x['mature']=='False']
 action=' '.join(dict.fromkeys(x['uncertainty'] for x in lines if x['uncertainty']))
 if z['creative']=='REVIEW':action='Request buyer sign-off on whether the three-quarter angle satisfies side-on framing. Keep the clearly qualifying lower-cost option.'
 proof=[x for x in json.loads(z['creative_evidence']) if 'verdict' in x]
 if not action:action='Retain the documented booking or abstention. Recheck if media, body, CTA or signed terms change.'
 note=dict(case_id=i,as_of=q['as_of'],verdict=new[i],legacy_verdict=legacy[i],uncertainty=' | '.join(issues),action=action,allocation=r['allocations_json'],rationale=r['rationale'],measurement=json.dumps(missing,ensure_ascii=False),visual=json.dumps(proof,ensure_ascii=False),comparison=z['comparison_evidence'],retest=z['experiment_evidence'])
 audit.append(note)
 if new[i]!='PASS':remaining.append(note)
write('allocation_changes.csv',changes);write('remaining_review_cases.csv',remaining);write('review_analysis.csv',audit)
print(len(audit),len(remaining),[(r['case_id'],r['reason']) for r in changes if r['changed']])
for p in P('../dataset').rglob('*'):
 if p.is_file():assert p.read_bytes()==p.relative_to('..').read_bytes()
for name in ['output.csv','code/traces.jsonl','code/evaluation/evaluation.md','code/evaluation/usage_report.md']:
 assert P(name).read_bytes()==(P('clean_final')/name).read_bytes()
for f in ['evaluation.md','usage_report.md']:
 P('evaluation').mkdir(exist_ok=True)
 shutil.copyfile(P('code/evaluation')/f,P('evaluation')/f)

