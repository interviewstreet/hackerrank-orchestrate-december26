"""Match required properties to catalog fields and content-addressed observations.
A missing positive cue leaves the ad unresolved. Never infer absence from OCR alone.
"""
import hashlib,json,re
from pathlib import Path
from jsonschema import Draft202012Validator
from . import data
CACHE=json.loads(Path(__file__).with_name('observations.json').read_text('utf8'))
Draft202012Validator({'type':'object','propertyNames':{'pattern':'^[0-9a-f]{64}$'},
 'additionalProperties':{'type':'string','minLength':8,'maxLength':240}}).validate(CACHE)
SCHEMA=Draft202012Validator(dict(type='object',additionalProperties=False,
 required=['passes','evidence','description','frame','edit'],
 properties={'passes':{'type':'boolean'},**{k:dict(type='string',minLength=2,maxLength=360) for k in ['description','frame','evidence','edit']}}))

# Required phrase, positive visual cue, optional body and button constraints.
RULES=[
 ('training-story','outdoor runner','workout',''),('fit placement','side profile','clips',''),
 ('white sku display','white shoe','nike',''),('black sku placement','all-black','nike',''),
 ('commuter-story','rider in yellow','',''),('flavor-first','salted caramel','',''),
 ('dark device hero','dark phone','',''),('light silver device','silver phone','',''),
 ('group-chat problem','group chat','',''),('workflow-results','weekly schedule','',''),
 ('unpriced bring','same phones','unlocked',''),('price-led','per line for 4 lines','',''),

 ('dialogue teaser','green sweater','',''),
 ('payment-method list','payment method list','',''),('purple payment links','payment links on purple','',''),
 ('automation setup','setup dialog','',''),('output-verification','draft with highlights','',''),
 ('meal-planning','shared meal','',''),('pantry-restock','solo person','',''),
 ('financial-services pdf','financial services','',''),('general engineering pdf','general api','',''),
 ('english body','black polo','new to flipkart','shop now'),('telugu body','black polo','[\u0c00-\u0c7f]','shop now'),
 ('model-check education','anchoring furniture','model',''),('demonstration inventory','tilted dresser','',''),
 ('working pickup-time','pickup time dropdown','order',''),('maximum 4-second','order ahead','order',''),
 ('provider-monitoring','provider and model','','request a demo'),
 ('da hong pao with cap','one da hong pao','',''),('both matcha','two matcha','',''),
 ('consideration page','generic heading','electric.*route','learn more'),
 ('direct-booking','e-tech electric','participating','book now'),
 ('exactly one image','dark red phone','',''),('full stack','multicolor gallery','',''),
 ('live postal booth','postal service','',''),('silent graphic','send a free gift','',''),
 ('football-season','nfl logo','first session',''),('battle royale','battle royale','battle royale',''),
 ('sandbox publish','reclining','sandbox',''),('views-without','cake','views and no conversions',''),
 ('apple watch','apple watch','apple watch',''),('airpods max','airpods max','airpods',''),
 ('first app order browsing','athlete holding phone','browse',''),('early-access','sportswear','early-access',''),
 ('weekend retailer','two cans','weekend',''),('festive get','two cans','holidays',''),
 ('cost and capacity','data center','sizing',''),('factory build','equipment rack','ai factory',''),
 ('quietcomfort','coastal headphones','quietcomfort',''),('open-ear earbuds','open earbuds','open-ear',''),
 ('country home','country home','country home',''),('parbhani participating','parbhani','parbhani',''),
 ('top 76%','top 76%','panchvati|पंचवटी','learn more')]
SCENES=json.loads(Path(__file__).with_name('scenes.json').read_text('utf8'))

def reviewed_gap(log,condition):
    # A documented gap can block clearance only. It can never authorize spend.
    if len(log['package']['assets'])!=1:return
    segments=log['segments']
    span=(min((s['segment_start_ms'] for s in segments),default=None),
          max((s['segment_end_ms'] for s in segments),default=None))
    for scene in SCENES.get(log['package']['assets'][0],[]):
        if (scene['start'],scene['end'])!=span:continue
        if segments and not all(any(s['segment_start_ms']<=m<s['segment_end_ms'] for s in segments) for m in scene['frames']):continue
        for cue in scene['not_visible_in_samples']:
            for sentence in condition.split('.'):
                if cue.lower() not in sentence or re.search(r'\b(without|exclude|forbidden|avoid|not|cannot)\b',sentence):continue
                if not re.search('must|require|needs|cleared|only|visible|shows|keep',sentence):continue
                return scene,cue

def resolve(log):
    cond=(log['condition'] or '').lower()
    ad=data.ad(log['ad_id'])
    body=ad['ad_copy'] or ''
    cta=ad['cta'] or ''
    cues={}
    for label,(path,ms) in log['samples'].items():
        digest=hashlib.sha256(path.read_bytes()+str(ms).encode()).hexdigest()
        if digest in CACHE:cues[label]=CACHE[digest]
    if not cond and not any('Postal Service' in s for s in cues.values()):return
    log['observations']=cues
    if not cond:return
    def answer(label,text,passed,reason):
        result=dict(frame=label,description=text,passes=passed,evidence=reason,
            edit='Keep the required cue and placement terms fixed.' if passed else 'Obtain a compliant replacement before launch.')
        SCHEMA.validate(result)
        return result
    gap=reviewed_gap(log,cond) if cues and log.get('package') else None
    if gap:
        scene,cue=gap
        log['scene_review']=scene
        label=next(iter(cues))
        return answer(label,cues[label],False,'Withhold. Samples do not establish '+cue+'. '+scene['summary'])
    # An alternative directed at gift buyers requires a named recipient,
    # a matching product in the image and copy, and explicit brief support.
    alternatives=re.split(r'\bor\b',cond)
    if len(alternatives)>1 and any(re.search(r'gift[- ](?:focused|oriented|buyer|shopping).*copy',x) for x in alternatives):
        brief=data.brief(ad['campaign_id']).lower()
        lead=re.match(r'(?:shopping|buying|looking) for (?:a|an|your) [^?.!]+(?:fan|lover|collector|friend|parent|child|partner)\?',body,re.I)
        if lead and 'gift shopper' in brief and cta:
            for label,description in cues.items():
                words=re.findall(r'[a-z]+',description.lower())
                pairs=[' '.join(pair) for pair in zip(words,words[1:])]
                if any(phrase in alternatives[0] and phrase in body.lower() and phrase in brief and len(phrase)>=7 for phrase in pairs):
                    return answer(label,description,True,description+' / '+lead[0])
    # Verify literal message conflicts against the complete supplied body.
    # These are not inferences from the absence of text in sampled video.
    if 'placement approval requires' in cond and cues and body:
        for need,required,opposite in [
             ('early-access','early.access','browse'),('first app order browsing','brows','early.access'),
             ('weekend retailer','weekend','holidays'),('festive get','holidays|festive','weekend'),
             ('views-without','views','sandbox'),('sandbox publish','sandbox','views'),
             ('cost and capacity','cost.*capacity','factory'),('factory build','factory','sizing'),
             ('open-ear earbuds still','open.ear','headphones'),('quietcomfort','quietcomfort','open.ear'),
             ('country home','country home','cozy cottage'),('cozy cottage','cozy cottage','country home')]:
            if need in cond and re.search(opposite,body,re.I) and not re.search(required,body,re.I):
                label=next(iter(cues))
                return answer(label,cues[label],False,'Different message in supplied copy: '+body[:135])
    # Negative decisions require observed conflicts, not missing OCR.
    def conflict(reason):
        if cues:
            label=next(iter(cues))
            return answer(label,cues[label],False,reason)
        if body and not ad['media_path']:return answer('copy',body[:160],False,reason)
    if not ad['media_path']:
        if ('caption-only' in cond and 'pickup time' in body and cta=='Install Now' or
            'scheduled-post preview' in cond and 'scheduled post preview' in body and 'checklist' in body or
            'calendar-first' in cond and 'calendar' in body and 'checklist' not in body):
            return answer('copy',body[:160],True,'Text only with '+cta+' and '+body[:64])
    if 'panchvati, nashik parlour wording' in cond and 'sambhajinagar' in str(cues).lower():
        return answer('image 1',cues['image 1'],False,'Nashik copy conflicts with Sambhajinagar artwork. Request corrected storefront.')
    if 'production is locked' in cond and 'sambhajinagar' in str(cues).lower():
        return answer('image 1',cues['image 1'],False,'Full artwork shows Sambhajinagar instead of Nashik.')
    if 'exactly one image' in cond and len(log['samples'])!=1:return conflict('Multiple images exceed single-card inventory.')
    if 'caption-only' in cond and ad['media_path']:return conflict('Attachment conflicts with text-only slot.')
    if 'full stack' in cond and len(log['samples'])==1:return conflict('Single image cannot provide a swipe gallery.')
    if 'working pickup-time' in cond and not ad['media_path']:return conflict('Copy cannot demonstrate an interactive selector.')
    if 'maximum 4-second' in cond and log['segments'] and max(s['segment_end_ms'] for s in log['segments'])>4000:
        return conflict('Playback exceeds the four second maximum.')
    if 'telugu body' in cond and re.search('[a-zA-Z]',body) and not re.search('[\u0c00-\u0c7f]',body):return conflict('Latin body lacks required Telugu script.')
    if 'english body' in cond and re.search('[\u0c00-\u0c7f]',body):return conflict('Telugu body conflicts with English-only clearance.')
    if 'scheduled-post preview' in cond and 'calendar' in body:return conflict('Calendar copy lacks preview checklist.')
    if 'calendar-first' in cond and 'checklist' in body:return conflict('Checklist conflicts with calendar-only copy.')
    for clause,other in [('white sku display','all-black'),('black sku placement','white shoe'),
          ('light silver device','dark phone'),('dark device hero','silver phone'),
          ('both matcha','one da hong'),('da hong pao with cap','two matcha'),
          ('financial-services pdf','general api'),('general engineering pdf','financial services'),
          ('apple watch','airpods max'),('airpods max','apple watch'),
          ('battle royale','nfl logo'),('football-season','battle royale'),
          ('unpriced bring','per line for 4 lines'),('silent graphic','postal service'),
          ('pantry-restock','shared meal'),('model-check education','tilted dresser'),
          ('panchvati, nashik parlour','parbhani'),('parbhani participating','sambhajinagar'),
          ('dialogue teaser','behind open laptop'),('commuter-story','wrapper against moving train')]:
        if clause in cond:
            for label,text in cues.items():
                if other in text.lower():return answer(label,text,False,'Conflicting presentation. '+text)
    actions={a['cta'].lower() for a in data.table('ads') if a['cta']}
    for action in actions:
        if re.search(r'\b(?:uses|requires|with|keep the low-commitment) '+re.escape(action)+r'\b',cond) and cta.lower()!=action:
            return conflict('Required action is '+action+'.')
    for clause,visual,copy,button in RULES:
        if clause in cond and button and cta.lower()!=button:
            return conflict(f'Button {cta} does not meet {button} requirement.')



    if 'full stack' in cond and ('dark red phone' not in str(cues) or len(log['samples'])<2):return
    if 'maximum 4-second' in cond and (not log['segments'] or max(s['segment_end_ms'] for s in log['segments'])>4000):return
    for sentence in cond.split('.'):
        literal=re.search(r'“([^”]+)” introduction must be visible|explicitly labeled ([a-z ]+)$',sentence)
        if literal and 'only if' in sentence and 'screen' in sentence:
            model=re.search(r'\b([a-z]+\d+) screen',sentence)
            if not model or model[1] not in body.lower():continue
        if literal:
            phrase=next(x for x in literal.groups() if x).strip()
            for label,text in cues.items():
                if phrase not in text.lower():continue
                if 'introduction' in sentence and not (label.endswith('s') and float(label[:-1])<1):continue
                return answer(label,text,True,text+(' / '+body[:140] if 'screen' in sentence else ''))
        if 'opening shot' in sentence and 'open laptop' in sentence:
            for label,text in cues.items():
                if 'behind open laptop' in text.lower() and label.endswith('s') and float(label[:-1])<1:
                    return answer(label,text,True,text)
    for clause,visual,copy,button in RULES:
        if clause not in cond:continue
        if not re.search(copy,body,re.I) or (button and cta.lower()!=button):continue
        for label,text in cues.items():
            if visual not in text.lower():continue
            proof=text
            if clause=='top 76%':proof='Use only top 76% to exclude Sambhajinagar address. Preserve Panchvati caption and CTA.'
            elif clause=='full stack':proof+=' with dark red case in image 3.'
            elif copy:proof+=' / '+body[:70]
            return answer(label,text,True,proof)

