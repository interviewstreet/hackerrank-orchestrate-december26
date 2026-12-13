from pathlib import Path as P
import csv,json,sqlite3,collections,re,hashlib,subprocess,io,zipfile,ast
from PIL import Image,ImageDraw
def read(p):
 with open(p,encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def write(p,rows):
 with open(p,'w',encoding='utf8',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def db(k):
 c=sqlite3.connect('file:dataset/'+k+'.sqlite?mode=ro',uri=True);c.row_factory=sqlite3.Row
 return list(map(dict,c.execute('select * from '+k)))
def idx(k,col):return {x[col]:x for x in db(k)}
for p in list(P('code').rglob('*.py'))+list(P('.').glob('*.py')):
 ast.parse(p.read_text('utf-8-sig'))
for p in ['AGENTS.md','README.md','SUBMISSION.md','problem_statement.md','agent_trace_instructions.md']:assert P(p).read_text('utf8')
cases=read('dataset/marketing_requests.csv');out=read('validation/output.csv');tr=list(map(json.loads,open('validation/code/traces.jsonl')))
assert len(out)==len(cases)==len(tr)==len(set(x['case_id'] for x in out))==500
assert list(out[0])==next(csv.reader(open('dataset/output.csv')))
flags=dict(re.findall(r'\| (case_\d+) \| NEEDS_REVIEW \| .*?allocated\. (.*?) \|',P('validation/code/evaluation/evaluation.md').read_text()))
assert len(flags)==35
sc=idx('case_scopes','scope_id');ads=idx('ads','ad_id');dl=idx('delivery_report','delivery_id')
tests=db('ab_tests');limits=db('ad_limits');obs=json.load(open('code/agent/observations.json'))
findings=[];changes=[];tiles=[];stats=collections.Counter()
for q,r,t,b in zip(cases,out,tr,read('baseline_465/output.csv')):
 i=q['case_id'];cut=q['as_of'];assert i==r['case_id']==t['case_id']==b['case_id'] and t['output']==r
 a=json.loads(r['allocations_json']);assert abs(sum(x['allocation_usd'] for x in a)+float(r['unallocated_budget_usd'])-float(q['budget_usd']))<.005
 assert len(r['rationale'].split())<70
 for x in a:
  s=x['scope']['scope_id'];ad=x['ad_variant_id'];assert sc[s]['case_id']==i and sc[s]['eligible'] and ads[ad]['campaign_id']==q['campaign_id']
  assert 0<x['allocation_usd']<=(sc[s]['max_spend_usd'] if sc[s]['max_spend_usd'] is not None else float('inf'))
 opt=t['terms']['optimizer'];stats['better']+=opt['exact']>opt['greedy'];stats['orders>1']+=opt['orders']>1
 changes.append(dict(case_id=i,baseline=b['allocations_json'],replay=r['allocations_json'],changed=a!=json.loads(b['allocations_json']),**opt))
 cs=[x for x in json.loads(r['comparisons_json']) if x['status']=='analyzed']
 for c in cs:
  src=[z for z in tests if z['comparison_id']==c['comparison_id'] and z['reported_on']<=cut and sc[dl[z['delivery_id']]['scope_id']]['case_id']==i]
  assert {z['delivery_id'] for z in src}=={z['delivery'] for z in c['design_audit']['deliveries']}
  stats['comparisons']+=1
 if i not in flags:continue
 reason=flags[i];ev=[];fix='Keep batches separate. Obtain deduplicated assignment records before causal use.' if 'roster' in reason else 'Wait for settled qualifying and secondary reports. Recompute each batch before comparing.'
 for v in t['creative_review']:
  if not v['condition'] or v['verdict']:continue
  fix='Hold this placement. Check the complete served cut, copy and CTA against signed terms and obtain explicit approval or a corrected asset.'
  ad=v['ad_id'];s=v['scope'];asset=ads[ad];assert not any(x['ad_variant_id']==ad and x['scope']['scope_id']==s for x in a)
  ids=[z['limit_id'] for z in limits if z['scope_id']==s and z['ad_id']==ad and max(z['reported_on'],z['effective_on'])<=cut]
  ev.append(dict(ad=ad,scope=s,limits=ids,requirement=v['condition'],caption=asset['ad_copy'],cta=asset['cta'],observations=v['observations'],media=asset['media_path']))
  for label in v['observations']:
   ms=round(float(label[:-1])*1000) if label.endswith('s') else None
   path=P('dataset')/asset['media_path'].splitlines()[0 if ms!=None else int(label.split()[-1])-1]
   assert obs[hashlib.sha256(path.read_bytes()+str(ms).encode()).hexdigest()]==v['observations'][label]
   raw=subprocess.check_output(['ffmpeg','-loglevel','error']+(['-ss',str(ms/1000)] if ms!=None else [])+['-i',str(path),'-frames:v','1','-f','image2pipe','-vcodec','mjpeg','-'])
   im=Image.open(io.BytesIO(raw));im.thumbnail((150,135));tile=Image.new('RGB',(160,155),'white');tile.paste(im,(0,18));ImageDraw.Draw(tile).text((0,1),i+' '+ad+' '+label,fill='black');tiles.append(tile)
 findings.append(dict(case_id=i,as_of=cut,root_cause=reason,evidence=json.dumps(ev or [dict(id=c['comparison_id'],assignment=c['assignment_evidence'],deliveries=c['design_audit']['deliveries']) for c in cs],ensure_ascii=False),uncertainty=json.dumps([c['risks'] for c in cs]) if not ev else 'No verified clearance for listed variant(s). Missing approval is not proof of rejection.',proposed_fix=fix,secondary=q['secondary_metric'],metrics=json.dumps([c['design_audit']['batches'] for c in cs]),allocations=r['allocations_json'],reserve=r['unallocated_budget_usd'],question=q['question'],brief=t['brief'],verdict='NEEDS_REVIEW'))
print(stats,len(tiles),len(findings),sum(x['changed'] for x in changes))
write('review_analysis.csv',findings);write('remaining_review_cases.csv',[{k:v for k,v in x.items() if k not in ('brief','question','metrics')} for x in findings]);write('allocation_changes.csv',changes)
sheet=Image.new('RGB',(800,155*((len(tiles)+4)//5)),'white')
for j,tile in enumerate(tiles):sheet.paste(tile,(160*(j%5),155*(j//5)))
sheet.save('validation/contact.jpg')

