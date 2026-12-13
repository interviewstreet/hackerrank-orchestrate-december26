from pathlib import Path as P
import hashlib,json,os,tesserocr
from PIL import Image
p,=P('dataset/media').rglob('soundgear-sisters-training*.mp4')
f=P('code/agent/scenes.json');d=json.loads(f.read_text('utf8'))
times=sorted(int(x.stem.split('_')[-1]) for x in P('frames').glob(p.stem+'*.jpg') if int(x.stem.split('_')[-1])>31700)
ocr={str(m):' '.join(tesserocr.image_to_text(Image.open(P('frames')/(p.stem+'_'+str(m)+'.jpg')),path=os.environ['TESSDATA_PREFIX'],psm=11).split())[:160] for m in times[1::3]}
d[hashlib.sha256(p.read_bytes()).hexdigest()]=[dict(start=31700,end=35800,frames=times,summary='Road race, side profile and blue ear clip. No on-screen training story in the reviewed cut.',not_visible_in_samples=['training caption'],ocr=ocr)]
f.write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf8')

