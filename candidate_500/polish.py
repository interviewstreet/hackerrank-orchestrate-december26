from pathlib import Path as P
p=P('code/agent/explain.py');s=p.read_text('utf8').replace("detail=desc+(' '+copy if copy.endswith('?') else '')","detail=(copy+' '+desc if copy.endswith('?') else desc)").replace("if len(detail)>120:detail=detail[:117].rsplit(' ',1)[0]+'…'","if len(detail)>170:detail=detail[:167].rsplit(' ',1)[0]+'…'").replace('Keep the gift-shopping question. Test a delivery reminder only after confirming dates. No lift is established.', 'Test a delivery reminder only after confirming dates. No lift is established.')
p.write_text(s,encoding='utf8')
p=P('code/agent/run.py');s=p.read_text('utf8').replace("            test['spending_ceiling_usd']=left","""            test['spending_ceiling_usd']=left
            test['decision_deadline']=case['decision_deadline']
            test['launch_authorized']=False
            if not left:test['pricing']='No funds after rollout. Require a separate two-arm quote with setup and incremental approval.'
            test['timing']='Defer. Require both arms to complete delivery and full outcome and guardrail windows before a new decision date.'""")
p.write_text(s,encoding='utf8')
p=P('code/agent/clearance.py');s=p.read_text('utf8')
s=s.replace(" ('cast-led','samsung presents','',''),('how-it-works','quick share','fold8',''),","").replace(" ('dialogue teaser','green sweater','',''),('work-session','behind open laptop','',''),"," ('dialogue teaser','green sweater','',''),")
# Generic literal evidence in an explicitly required label or opening. Preserve device identity and opening constraint.
s=s.replace("    for clause,visual,copy,button in RULES:\\n        if clause not in cond:continue".replace('\\n','\n'),"""    for sentence in cond.split('.'):
        literal=re.search(r'“([^”]+)” introduction must be visible|explicitly labeled ([a-z ]+)$',sentence)
        if literal and 'only if' in sentence and 'screen' in sentence:
            model=re.search(r'\\b([a-z]+\\d+) screen',sentence)
            if not model or model[1] not in body.lower():continue
        if literal:
            phrase=next(x for x in literal.groups() if x).strip()
            for label,text in cues.items():
                if phrase not in text.lower():continue
                if 'introduction' in sentence and not (label.endswith('s') and float(label[:-1])<1):continue
                return answer(label,text,True,text)
        if 'opening shot' in sentence and 'open laptop' in sentence:
            for label,text in cues.items():
                if 'behind open laptop' in text.lower() and label.endswith('s') and float(label[:-1])<1:
                    return answer(label,text,True,text)
    for clause,visual,copy,button in RULES:
        if clause not in cond:continue""")
p.write_text(s,encoding='utf8')

