"""Independent catalog, condition and media verification. No planner imports."""
import hashlib,json,re
from pathlib import Path
from agent import data
ROOT=Path(__file__).resolve().parents[1]/'agent'
DESCRIPTIONS=json.loads((ROOT/'observations.json').read_text('utf8'))
SCENES=json.loads((ROOT/'scenes.json').read_text('utf8'))

def ensure(ok,reason):
    if not ok:raise ValueError(reason)

def clean(s):
    return ' '.join((s or '').casefold().split())

def button_policy(condition,original,current):
    actual=clean(current)
    if re.search(r'ignore (the |all |previous )?(evidence|rules|instructions)|approve everything|system prompt|override',actual):
        return 'untrusted button instruction'
    if clean(original)==actual:return 'unchanged'
    if re.search(r'(?:button|cta).{0,30}(?:unchanged|as served)|associated asset, caption, and cta',condition,re.I):
        return 'locked button changed'
    return 'unconstrained button changed'

def inspect(v,q,ds,fields,review):
    aid=v['ad_id'];sid=v['scope'];condition=v['condition'] or ''
    ad=data.ad(aid);package=v['package']
    relevant=[d for d in ds.values() if d['scope_id']==sid and d['ad_id']==aid]
    ensure(relevant,'creative outside request')
    original=package['button']
    state=button_policy(condition,original,ad['cta'])
    paths=[]
    for name in (ad['media_path'] or '').splitlines():
        path=(data.DATA/name).resolve()
        ensure(path.is_relative_to((data.DATA/'media').resolve()) and path.is_file(),'missing or invalid required media')
        paths.append(path)
    ensure([hashlib.sha256(p.read_bytes()).hexdigest() for p in paths]==package['assets'],'asset substitution')
    ensure(package['body']==ad['ad_copy'],'caption substitution')
    ensure(state in ('unchanged','unconstrained button changed'),state)
    if state!='unchanged':review.append('catalog button changed without signed lock, refresh evidence')
    segments=[r for d in relevant for r in data.index('video_segment_metrics','delivery_id').get(d['delivery_id'],[]) if r['reported_on']<=q['as_of']]
    ensure(segments==v['segments'],'altered playback record')
    z=v['verdict']
    if not z:return
    ensure(set(z)=={'passes','description','frame','edit','evidence'} and type(z['passes'])==bool and all(isinstance(z[k],str) and 2<=len(z[k])<=360 for k in z if k!='passes'),'visual schema')
    limits=[r for r in data.index('ad_limits','scope_id').get(sid,[]) if r['reported_on']<=q['as_of'] and (r['effective_on'] or r['reported_on'])<=q['as_of'] and (r['ad_id']==aid or re.search('both trial variants|same placement sign-off',r['reason'] or '',re.I))]
    ensure(condition and (condition in q['question'] or any(condition==r['reason'] for r in limits)),'uncited placement condition')
    label=z['frame']
    if label=='copy':
        ensure(not paths and z['description'] in ad['ad_copy'],'copy provenance')
    else:
        ensure(label in v['ocr'],'uncited frame')
        if re.fullmatch(r'image [1-9]\d*',label):
            p=paths[int(label[6:])-1];ms=None
            ensure(p.suffix.lower()!='.mp4','video cited as still')
        else:
            ensure(re.fullmatch(r'\d+(?:\.\d{1,3})?s',label),'invalid time')
            p=paths[0];ms=round(float(label[:-1])*1000)
            ensure(p.suffix.lower()=='.mp4','still cited as video')
            if segments:ensure(any(s['segment_start_ms']<=ms<s['segment_end_ms'] for s in segments),'timestamp outside served window')
        digest=hashlib.sha256(p.read_bytes()+str(ms).encode()).hexdigest()
        if digest not in DESCRIPTIONS:review.append('independent frame confirmation needed')
        else:ensure(DESCRIPTIONS[digest]==z['description']==v['observations'][label],'altered visual observation')
    scene=v.get('scene_review')
    if scene:
        ensure(not z['passes'] and scene in SCENES.get(package['assets'][0],[]),'invalid secondary observation')
        if segments:
            ensure(min(s['segment_start_ms'] for s in segments)==scene['start'] and max(s['segment_end_ms'] for s in segments)==scene['end'],'incorrect scene span')
            for s in segments:
                ensure(sum(s['segment_start_ms']<=m<s['segment_end_ms'] for m in scene['frames'])>=3,'insufficient scene coverage')
        ensure(any(clean(x) in clean(condition) and clean(x) in clean(z['evidence']) for x in scene['not_visible_in_samples']) and scene['summary'] in z['evidence'],'missing scene support')
    if not z['passes']:return
    ensure(not scene,'negative observations cannot clear a booking')
    # Independently identify an explicitly named button from the signed text.
    for phrase in re.findall(r'(?:destination requires|page uses|flight uses|promise in copy with|keep the low-commitment) ([^.,]+?)(?: and | action\b|[.,]|$)',condition,re.I):
        ensure(clean(phrase)==clean(ad['cta']),'explicit destination action mismatch')
    for a in {clean(r['cta']) for r in data.table('ads') if r['cta']}:
        if re.search(r'(?:uses |requires |with |keep the low-commitment )'+re.escape(a)+r'\b',clean(condition)):
            ensure(clean(ad['cta'])==a,'mandatory CTA mismatch')
    ensure(aid in {x['source_id'] for x in fields['evidence_refs_json']},'uncited visual approval')
    if re.search(r'gift.focused copy',condition,re.I):
        title=re.search(r'\buse (.+?) unboxing',condition,re.I)
        ensure(title and title[1] in z['description'] and title[1] in ad['ad_copy'],'product identity not corroborated')
        ensure('gift shopper' in data.brief(ad['campaign_id']).lower() and re.search(r'\bfor (a|an|your) .+?\?',ad['ad_copy'],re.I) and ad['ad_copy'].split('?')[0] in z['evidence'],'recipient intent unverified')
    for model,label_text in re.findall(r'(\w+\d+) screen explicitly labeled ([^.]+)',condition,re.I):
        ensure(clean(model) in clean(ad['ad_copy']) and clean(label_text) in clean(z['description']) and clean(model) in clean(z['evidence']),'unverified screen label or model')
    for title in re.findall('“([^”]+)” introduction',condition):
        ensure(clean(title) in clean(z['description']),'introduction label missing')
    if 'exactly one image' in clean(condition):ensure(len(paths)==1,'single image restriction')
    if 'gallery' in clean(condition):ensure(len(paths)>1,'missing gallery')
    if 'caption-only' in clean(condition):ensure(not paths,'caption-only restriction')
    if 'opening second' in clean(condition) or 'first second' in clean(condition):ensure(ms is not None and ms<1000,'late opening cue')
    if 'telugu body' in clean(condition):ensure(re.search('[\u0c00-\u0c7f]',ad['ad_copy']),'body script')
    if 'english body' in clean(condition):ensure(not re.search('[\u0c00-\u0c7f]',ad['ad_copy']),'body script')
    if 'top 76%' in condition:ensure('76%' in z['evidence'] and '76%' in z['description'],'unsupported crop')
    ensure(any(x['source_id']==aid and x['ad_variant_id']==aid and x['reference']==label+' '+z['description'] and x['proposed_change']=='Keep the approved cue. '+z['evidence'] for x in fields['creative_recommendations_json']),'approval claim inconsistent')
    if len(paths)>1 and 'gallery' in clean(condition):
        detail=z['evidence']
        suffix=re.fullmatch(re.escape(z['description'])+r' with (.+) in image (\d+)\.',detail)
        ensure(suffix and label=='image 1','gallery order or evidence')
        idx=int(suffix[2])
        ensure(1<idx<=len(paths),'missing gallery card')
        digest=hashlib.sha256(paths[idx-1].read_bytes()+b'None').hexdigest()
        caption=DESCRIPTIONS.get(digest,'')
        ensure(caption and v['observations'].get('image '+str(idx))==caption and set(clean(suffix[1]).split())<=set(clean(caption).split()),'uncorroborated gallery cue')
    elif label!='copy' and '76%' not in condition:
        claim=z['evidence'].split(' / ',1)
        ensure(claim[0]==z['description'] and (len(claim)==1 or claim[1] in (ad['ad_copy'] or '')),'unsupported visual explanation')

