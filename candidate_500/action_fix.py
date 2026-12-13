from pathlib import Path as P
p=P('code/evaluation/provenance.py')
s=p.read_text('utf8').replace("    for a in {clean(r['cta'])", """    for phrase in re.findall(r'(?:destination requires|page uses|flight uses|promise in copy with|keep the low-commitment) ([^.,]+?)(?: and | action\\b|[.,]|$)',condition,re.I):
        ensure(clean(phrase)==clean(ad['cta']),'explicit destination action mismatch')
    for a in {clean(r['cta'])""")
p.write_text(s,encoding='utf8')
p=P('code/evaluation/test_buttons.py')
s=p.read_text('utf-8-sig').replace("r'unchanged|stay as served", "r'CTA unchanged|button stay as served")
p.write_text(s,encoding='utf8')

