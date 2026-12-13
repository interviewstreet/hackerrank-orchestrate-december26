"""One-time review transcription. Media names locate originals only. No decisions."""
from pathlib import Path as P
import hashlib,json,subprocess,sys,io
from PIL import Image
import tesserocr,os
sys.path.insert(0,"code")
from agent import data
# Source scene, observed interval and alternate visual features explicitly checked.
records=[
('ai-cost-ownership',None,'Dollar chart is grouped by model. Team, project and key are named in the subtitle only.',['ownership breakdown']),
('tools-that-fit-15s',6300,'Weekly schedule grid and team schedule title throughout sampled frames.',['group-chat problem']),
('fold8-quick-share',7800,'Folded phone, sharing interface and close-up of a speaker.',['Samsung presents']),
('tools-that-fit-15s',0,'Chat bubbles switch to a typed request. The grid is not yet displayed.',['populated weekly shift schedule']),
('automate-release-notes',8700,'Editor and generated release notes with section headings.',['automation setup dialog']),
('get-paid-without-code',20700,'Purple title card with white payment links lettering.',['example checkout','payment-method list']),
('review-agent-work-faster',0,'Green sweater, discussion at an empty wooden table in the opening shot.',['open laptop']),
('grocery-fiber-staples',4900,'Individual kitchen shots with a mug, then another adult, then mug again.',['shared meal table']),
('scheduled-pickup',0,'Person in car, then order-ahead title over a phone, without a time menu.',['pickup-time selector']),
('creme-bars-15s',0,'Lifestyle shot. Brand is legible but small flavor lettering is indistinct in the opening second.',['legible salted caramel creme wrapper']),
('free-kit-family-context',None,'Safety headline with adult and child. No visible furniture demonstration.',['tilted dresser','open drawers']),
('fold8-quick-share',0,'Cast introduction, title and conversation shots.',['quick share']),
('share-a-payment-link',21000,'White checkout interface with payment types and black text bubbles.',['purple payment links title card']),
('bring-your-phone-video',1700,'Same phones title followed by a hand holding phones.',['starting monthly price','four-line qualifier']),
('secret-santa-shushing',0,'Animated Santa and gift lettering on purple.',['physical postal service sign','purple gift message board']),
('automate-release-notes',2700,'Automation dialog with trigger fields, followed by editor transition.',['generated draft']),
]
out={}
for prefix,start,note,features in records:
 p,=P('dataset/media').rglob(prefix+'*')
 if start is None:times=[None];end=None
 else:
  segs={tuple((s['segment_start_ms'],s['segment_end_ms']) for s in v['segments']) for t in map(json.loads,open('code/traces.jsonl')) for v in t['creative_review'] if data.ad(v['ad_id'])['media_path']==p.relative_to('dataset').as_posix() and v['segments'] and v['segments'][0]['segment_start_ms']==start and all((P('frames')/(p.stem+'_'+str(int(a['segment_start_ms']+.5*(a['segment_end_ms']-a['segment_start_ms'])))+'.jpg')).exists() for a in v['segments'])}
  print(prefix,segs);seg=min(segs,key=lambda s:s[-1][1]);end=seg[-1][1]
  times=[int(a+(b-a)*f) for a,b in seg for f in (.07,.5,.94)]
 ocr={}
 for ms in times:
  im=P('frames')/(p.stem+'_'+str(ms)+'.jpg')
  assert im.exists(),im
  if ms is None or ms in times[1::3]:
   ocr[str(ms)]=' '.join(tesserocr.image_to_text(Image.open(im),path=os.environ['TESSDATA_PREFIX'],psm=11).split())[:160]
 key=hashlib.sha256(p.read_bytes()).hexdigest()
 out.setdefault(key,[]).append(dict(start=start,end=end,frames=times,summary=note,not_visible_in_samples=features,ocr=ocr))
P('code/agent/scenes.json').write_text(json.dumps(out,indent=2,ensure_ascii=False),encoding='utf8')



