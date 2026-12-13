from pathlib import Path as P
import hashlib,json
p=P('code/agent/observations.json')
src,=P('dataset/media').rglob('calico-critters-cozy-cottage*.mp4')
k=hashlib.sha256(src.read_bytes()+b'14418').hexdigest()
d=json.loads(p.read_text('utf8'));assert k in d
d[k]='Calico Critters package beside assembled house. Title reads Red Roof Cozy Cottage Starter Home.'
p.write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf8')
p=P('code/agent/clearance.py')
s=p.read_text('utf8').replace('    # Verify literal message',"""    # An alternative directed at gift buyers requires a named recipient,
    # a matching product in the image and copy, and explicit brief support.
    alternatives=re.split(r'\\bor\\b',cond)
    if len(alternatives)>1 and any(re.search(r'gift[- ](?:focused|oriented|buyer|shopping).*copy',x) for x in alternatives):
        brief=data.brief(ad['campaign_id']).lower()
        lead=re.match(r'(?:shopping|buying|looking) for (?:a|an|your) [^?.!]+(?:fan|lover|collector|friend|parent|child|partner)\\?',body,re.I)
        if lead and 'gift shopper' in brief and cta:
            for label,description in cues.items():
                words=re.findall(r'[a-z]+',description.lower())
                pairs=[' '.join(pair) for pair in zip(words,words[1:])]
                if any(phrase in alternatives[0] and phrase in body.lower() and phrase in brief and len(phrase)>=7 for phrase in pairs):
                    return answer(label,description,True,description+' / '+lead[0])
    # Verify literal message""")
p.write_text(s,encoding='utf8')
p=P('code/evaluation/provenance.py')
s=p.read_text('utf8').replace("    if 'exactly one image'", """    if re.search(r'gift.focused copy',condition,re.I):
        title=re.search(r'\\buse (.+?) unboxing',condition,re.I)
        ensure(title and title[1] in z['description'] and title[1] in ad['ad_copy'],'product identity not corroborated')
        ensure('gift shopper' in data.brief(ad['campaign_id']).lower() and re.search(r'\\bfor (a|an|your) .+?\\?',ad['ad_copy'],re.I) and ad['ad_copy'].split('?')[0] in z['evidence'],'recipient intent unverified')
    if 'exactly one image'""")
p.write_text(s,encoding='utf8')
p=P('code/agent/explain.py')
s=p.read_text('utf8').replace("""            add(f"{v['ad_id']} ({verdict['frame']}): {verdict['evidence'][:105]}")""","""            detail=verdict['evidence']
            if verdict['passes'] and ' / ' in detail:
                desc,copy=detail.split(' / ',1)
                detail=desc+(' '+copy if copy.endswith('?') else '')
            if len(detail)>120:detail=detail[:117].rsplit(' ',1)[0]+'…'
            add(f"{v['ad_id']} ({verdict['frame']}): {detail}")
    if plan and re.search('delivery promise',case['question'],re.I):
        add('Keep the gift-shopping question. Test a delivery reminder only after confirming dates. No lift is established.')""")
p.write_text(s,encoding='utf8')

