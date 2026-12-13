from pathlib import Path as P
p=P('code/agent/vision.py')
s=p.read_text('utf8').replace("cache=data.ROOT/'code'/'.cache'","cache=data.ROOT/'code'/'.cache'/'v2'").replace("cache.mkdir(exist_ok=True)","cache.mkdir(parents=True,exist_ok=True)")
s=s.replace("target=cache/(hashlib.sha256(path.read_bytes()+str(ms).encode()).hexdigest()+'.ocr')",'''engine='tesserocr' if os.getenv('TESSDATA_PREFIX') else 'cli'
    target=cache/(hashlib.sha256(path.read_bytes()+str(ms).encode()+engine.encode()).hexdigest()+'.ocr')''').replace('if not shutil.which("tesseract"):','if engine=="tesserocr" or not shutil.which("tesseract"):')
s=s.replace("    log['samples']=samples",'''    # The original served package is immutable. Keep OCR evidence separate from model instructions.
    log['package']={'body':ad.get('ad_copy'),'button':ad.get('cta'),
                    'assets':[hashlib.sha256((data.DATA/p).read_bytes()).hexdigest() for p in (ad.get('media_path') or '').splitlines()]}
    log['samples']=samples''')
p.write_text(s,encoding='utf8')
p=P('code/agent/clearance.py')
s=p.read_text('utf8').replace('def resolve(log):',"""SCENES=json.loads(Path(__file__).with_name('scenes.json').read_text('utf8'))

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
                if cue.lower() not in sentence or re.search(r'\\b(without|exclude|forbidden|avoid|not|cannot)\\b',sentence):continue
                if not re.search('must|require|needs|cleared|only|visible|shows|keep',sentence):continue
                return scene,cue

def resolve(log):""")
s=s.replace('    # Verify literal message',"""    gap=reviewed_gap(log,cond) if cues and log.get('package') else None
    if gap:
        scene,cue=gap
        log['scene_review']=scene
        label=next(iter(cues))
        return answer(label,cues[label],False,'Withhold. Samples do not establish '+cue+'. '+scene['summary'])
    # Verify literal message""")
# Explicit source button requirements take precedence over condition aliases.
s=s.replace("    for clause,visual,copy,button in RULES:", """    actions={a['cta'].lower() for a in data.table('ads') if a['cta']}
    for action in actions:
        if re.search(r'\\b(?:uses|requires|with|keep the low-commitment) '+re.escape(action)+r'\\b',cond) and cta.lower()!=action:
            return conflict('Required action is '+action+'.')
    for clause,visual,copy,button in RULES:""",1)
s=s.replace("    if 'cost ownership' in cond and cta.lower()!='learn more':return conflict('Requires Learn More rather than a demo.')","").replace("    if 'direct-booking' in cond and cta.lower()!='book now':return conflict('Requires Book Now.')","")
p.write_text(s,encoding='utf8')
p=P('code/agent/run.py')
s=p.read_text('utf8').replace("        comps.append(test)", """        if any(x.get('design_audit',{}).get('contamination_signal') for x in comps):
            test['assignment_protocol']='Use one stable subject key, suppress prior exposures and disable expansion. Reconcile both rosters before readout. No refill.'
            test['release']='Require a signed two-arm quote within the reserve and both mature reports by review. Otherwise defer. Retain control if evidence is inconclusive.'
            test['spending_ceiling_usd']=left
        comps.append(test)""")
p.write_text(s,encoding='utf8')

