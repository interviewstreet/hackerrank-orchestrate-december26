from pathlib import Path as P
p=P('code/evaluation/provenance.py')
s=p.read_text('utf8').replace("    if label!='copy' and '76%' not in condition:", """    if len(paths)>1 and 'gallery' in clean(condition):
        detail=z['evidence']
        suffix=re.fullmatch(re.escape(z['description'])+r' with (.+) in image (\\d+)\\.',detail)
        ensure(suffix and label=='image 1','gallery order or evidence')
        idx=int(suffix[2])
        ensure(1<idx<=len(paths),'missing gallery card')
        digest=hashlib.sha256(paths[idx-1].read_bytes()+b'None').hexdigest()
        caption=DESCRIPTIONS.get(digest,'')
        ensure(caption and v['observations'].get('image '+str(idx))==caption and set(clean(suffix[1]).split())<=set(clean(caption).split()),'uncorroborated gallery cue')
    elif label!='copy' and '76%' not in condition:""")
p.write_text(s,encoding='utf8')

