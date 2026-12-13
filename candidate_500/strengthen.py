from pathlib import Path as P
p=P('code/agent/clearance.py')
s=p.read_text('utf8').replace("return answer(label,text,True,text)\n        if 'opening shot'", "return answer(label,text,True,text+(' / '+body[:140] if 'screen' in sentence else ''))\n        if 'opening shot'")
p.write_text(s,encoding='utf8')
p=P('code/evaluation/provenance.py')
s=p.read_text('utf-8-sig').replace("    if 'exactly one image'", """    for model,label_text in re.findall(r'(\\w+\\d+) screen explicitly labeled ([^.]+)',condition,re.I):
        ensure(clean(model) in clean(ad['ad_copy']) and clean(label_text) in clean(z['description']) and clean(model) in clean(z['evidence']),'unverified screen label or model')
    for title in re.findall('“([^”]+)” introduction',condition):
        ensure(clean(title) in clean(z['description']),'introduction label missing')
    if 'exactly one image'""")
s=s.replace("    ensure(z['description'] in z['evidence'] or '76%' in condition or label=='copy','unsupported visual explanation')", """    if label!='copy' and '76%' not in condition:
        claim=z['evidence'].split(' / ',1)
        ensure(claim[0]==z['description'] and (len(claim)==1 or claim[1] in (ad['ad_copy'] or '')),'unsupported visual explanation')""")
p.write_text(s,encoding='utf8')
p=P('code/evaluation/main.py')
s=p.read_text('utf8').replace('        verdict = "FAIL"',"""        if not fails:
            from optimality import value_check
            try:
                result=value_check(case,traces[case["case_id"]])
                detail+=' '+result+'.'
                if result.startswith('review'):review.append('objective discrepancy')
            except (ValueError,TypeError,IndexError,KeyError,ArithmeticError,OSError,StopIteration):
                review.append('objective check unavailable')
        verdict = "FAIL" """)
p.write_text(s,encoding='utf8')

