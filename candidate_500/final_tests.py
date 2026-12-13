import sys,subprocess,shutil
from pathlib import Path as P
p=P('code/evaluation/stress.py');s=p.read_text('utf-8-sig')
if 'forged rationale' not in s:
 s=s.replace('            if alloc:',"""            if 'Fund ad_' in r['rationale']:
                alt=copy.deepcopy(t)
                import re
                alt['output']['rationale']=re.sub(r' at \\$?[0-9.]+ ', ' at $999999 ',r['rationale'],count=1)
                rejected('forged rationale',q,alt)
            if alloc:""")
 p.write_text(s,encoding='utf8')
for n in ['mutations.py','swaps.py']:
 p=P(n);s=p.read_text('utf-8-sig').replace("sys.path.insert(0,'code/evaluation')","from pathlib import Path\nsys.path.insert(0,str(Path(__file__).resolve().parent))")
 s+="\nassert not any(state not in ('fail','review') for name,state in results)\n"
 (P('code/evaluation')/n).write_text(s,encoding='utf8')
p=P('code/evaluation/assessment.py')
s=p.read_text('utf-8-sig').replace('length, ad references, spend, region and causal language only','length, ad references, funding amounts, primary figures, guardrail rates, region and causal language')
p.write_text(s,encoding='utf8')
for name in ['test_safety','test_evidence','assessment','test_buttons','stress','mutations','swaps','probes']:
 args=[sys.executable,'-B','code/evaluation/'+name+'.py']
 if name=='assessment':args.append('clean_final')
 print(name,flush=True)
 subprocess.run(args,check=True)

