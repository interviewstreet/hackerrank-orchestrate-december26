"""Inspect only the played part of a video. OCR is evidence, never authorization."""
import hashlib,base64,json,subprocess,re,os
from functools import lru_cache
from . import data,llm

SYSTEM="""Inspect the actual ordered images for the supplied reservation. Each candidate has labels for its images in order. Read body copy and CTA separately. Check every stated requirement, including language, placement, cut, text and exclusions. A supplied allowed crop is applicable only if it removes the conflict. Do not infer facts from filenames or marketing claims. If a cue is missing or uncertain return passes=false. For each candidate return a concrete frame description, exact frame label, observed reason in at most 20 words and a single next creative edit keeping mandatory cues. For text-only adverts use label copy. Avoid currency and performance predictions."""
@lru_cache(512)
def duration_seconds(path):
    return float(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',str(path)]))

def windows(rec,case):
    return [v for d in rec['deliveries'] for v in data.visible(data.index('video_segment_metrics','delivery_id').get(d,[]),case['as_of'])]

@lru_cache(2048)
def frame(path,ms):
    args=['ffmpeg','-nostdin','-v','error']
    if ms is not None:args+=['-ss',str(ms/1000)]
    return subprocess.check_output(args+['-i',str(path),'-frames:v','1','-vf','scale=512:-1','-threads','1','-f','image2pipe','-vcodec','mjpeg','-'],timeout=15)

@lru_cache(2048)
def observe(path,ms):
    import hashlib
    cache=data.ROOT/'code'/'.cache'/'v2'
    cache.mkdir(parents=True,exist_ok=True)
    engine='tesserocr' if os.getenv('TESSDATA_PREFIX') else 'cli'
    target=cache/(hashlib.sha256(path.read_bytes()+str(ms).encode()+engine.encode()).hexdigest()+'.ocr')
    if target.exists():return target.read_text(encoding='utf8')
    raw=frame(path,ms)
    if not raw:return ""
    import shutil
    if engine=="tesserocr" or not shutil.which("tesseract"):
        from PIL import Image
        import tesserocr,io
        text=' '.join(tesserocr.image_to_text(Image.open(io.BytesIO(raw)),path=os.environ['TESSDATA_PREFIX'],psm=11).split())[:180]
        target.write_text(text,encoding='utf8')
        return text
    result=subprocess.run(['tesseract','stdin','stdout','--psm','11'],input=raw,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=15,check=True,env=dict(os.environ,OMP_THREAD_LIMIT='1'))
    text=' '.join(result.stdout.decode().split())[:180]
    target.write_text(text,encoding="utf8")
    return text

def condition(rec,case,terms):
    lim=data.ad_limit(rec['scope']['scope_id'],rec['ad_id'],case['as_of'])
    reason=lim['reason'] if lim else ''
    if re.search(r'trafficking handoff|placement sign-off|artwork|caption-only|only cleared render|placement requires|video clearance|temporary text placement|frame|\bvisible\b|presentation|gallery|inventory is signed|requires the offer',reason,re.I):
        return reason
    return terms.get('creative_requirement')

def inspect(rec,case,requirement):
    ad=data.ad(rec['ad_id'])
    samples={}
    vs=windows(rec,case)
    for i,p in enumerate((ad.get('media_path') or '').splitlines()):
        path=(data.DATA/p).resolve()
        if not path.is_relative_to((data.DATA/'media').resolve()):raise ValueError('outside media')
        if path.suffix=='.mp4':
            times=sorted({int(v['segment_start_ms']+f*(v['segment_end_ms']-v['segment_start_ms'])) for v in vs for f in (.2,.75)}) if vs else [0,1500,3000]
            if not vs and requirement:
                duration=duration_seconds(path)
                times.extend(int(duration*(n+.8)*200) for n in range(5))
            for t in times:samples[f'{t/1000:g}s']=(path,t)
        else:samples[f'image {i+1}']=(path,None)
    cues={k:observe(*v) for k,v in samples.items()}
    log=dict(ad_id=rec['ad_id'],scope=rec['scope']['scope_id'],condition=requirement,ocr=cues,verdict=None)
    # The original served package is immutable. Keep OCR evidence separate from model instructions.
    log['package']={'body':ad.get('ad_copy'),'button':ad.get('cta'),
                    'assets':[hashlib.sha256((data.DATA/p).read_bytes()).hexdigest() for p in (ad.get('media_path') or '').splitlines()]}
    log['samples']=samples
    return log

def judge(reviews,case):
    batch=[r for r in reviews if r['condition']]
    if not batch or not llm.enabled():return
    assets=[];images=[];contracts={};keys=[]
    for i,r in enumerate(batch):
        ad=data.ad(r['ad_id'])
        labels=list(r['samples']) or ['copy']
        hashes=[]
        for label,(path,ms) in r['samples'].items():
            raw=frame(path,ms)
            if not raw:return
            hashes.append(hashlib.sha256(path.read_bytes()).hexdigest())
            images.append('data:image/jpeg;base64,'+base64.b64encode(raw).decode())
        key='candidate'+str(i+1)
        keys.append((key,r,hashes))
        assets.append(dict(key=key,condition=r['condition'],body=ad['ad_copy'],cta=ad['cta'],labels=labels,
                           played_ms=[[z['segment_start_ms'],z['segment_end_ms']] for z in r['segments']]))
        contracts[key]=llm.schema(passes='bool',frame={'enum':labels},description='str',evidence='str',edit='str')
    answer=llm.ask(SYSTEM,assets,images,llm.schema(**contracts),'placement')
    if not answer:return
    for key,r,hashes in keys:
        v=answer[key]
        if re.search(r'\$|delivery_\d+',v['edit']+v['evidence']):continue
        if len(v['evidence'].split())<3 or len(v['description'].strip())<6:continue
        r['verdict']=v
        if hashes:
            label=v['frame']
            digest=hashes[list(r['samples']).index(label)]
            directory=llm.CACHE/'descriptions'/digest
            directory.mkdir(parents=True,exist_ok=True)
            doc=dict(model=os.environ['LLM_MODEL'],frame=label,description=v['description'])
            content=json.dumps(doc,ensure_ascii=False)
            (directory/(hashlib.sha256(content.encode()).hexdigest()+'.json')).write_text(content)

def screen(records,case,terms):
    allowed=[];reviews=[]
    shared={}
    for r in records:
        clause=condition(r,case,terms)
        if clause and re.search('same placement sign-off|both trial variants',clause,re.I):
            shared[r['scope']['scope_id']]=clause
    for r in records:
        if not r['scope']['eligible']:continue
        rule=condition(r,case,terms) or shared.get(r["scope"]["scope_id"])
        if rule or re.search('booth cut|poster instructions|image|video|artwork|opening|creative|placement|shot|still|framing',case['question'],re.I):
            log=inspect(r,case,rule)
            log["segments"]=windows(r,case)
            reviews.append(log)
            if rule:continue
        allowed.append(r)
    from .clearance import resolve
    for log in reviews:log['verdict']=resolve(log)
    judge([r for r in reviews if not r['verdict']],case)
    for log in reviews:
        log.pop('samples')
        if log['condition'] and (log['verdict'] or {}).get('passes') is True:
            allowed.extend(r for r in records if r['ad_id']==log['ad_id'] and r['scope']['scope_id']==log['scope'])
    return allowed,reviews
