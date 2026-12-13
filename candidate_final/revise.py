from pathlib import Path as P
import shutil,zipfile
root=P('revised')
root.mkdir(exist_ok=False)
shutil.copytree('dataset',root/'dataset')
with zipfile.ZipFile('../code.zip') as z:z.extractall(root/'code')
shutil.copytree('code/.cache',root/'code/.cache')
p=root/'code/agent/run.py'
s=p.read_text('utf8')
s=s.replace("            test['assignment_protocol']=",'''            from .retest import match_caption
            match_caption(test,comps,case)
            test['assignment_protocol']='Randomize once per eligible subject, at household level where required. Deduplicate before allocation, exclude prior exposure across devices and cohorts, freeze pacing, suppress post-assignment targeting and disable expansion. Analyze as assigned. No refills.'
            test['budget_gap']='Obtain delivery cost for each arm and setup. Additional approval = max(0, control cost + treatment cost + setup - reserve). No signed quote, so exact amount unknown.'
            test['analysis_plan']='Before launch set a minimum useful improvement and sample size. Require a mature intent-to-treat result supporting improvement and a compliant guardrail. Otherwise retain control.'
            # Keep the inherited launch gate.
            # previous protocol replaced
            _unused=''')
s='\n'.join(l for l in s.split('\n') if '_unused=' not in l and '# previous protocol' not in l)
p.write_text(s,encoding='utf8')
p=root/'code/agent/planner.py'
s=p.read_text('utf8').replace("                    pending.append(item)", """                    if source['settles_on']:
                        item['scheduled_by_decision']=source['settles_on']<=case['decision_deadline']
                    if field=='metric' and source['denominator'] and source['numerator'] is None and case['secondary_operator']=='<=':
                        from decimal import Decimal
                        size=source['denominator']
                        cap=int(Decimal(case['secondary_limit_pct'])*size/100)
                        item['max_adverse_at_reported_denominator']=cap
                        if not rule:
                            item['conditional_sensitivity']={'assumption':'Binary guardrail with reported denominator unchanged. Recompute the cutoff if the eligible denominator changes.',
                                'lower_pct':0,'upper_pct':100,'first_breach_count':cap+1 if cap<size else None}
                    pending.append(item)""")
p.write_text(s,encoding='utf8')

