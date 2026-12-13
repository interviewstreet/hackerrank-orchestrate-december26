import sys,csv,json,io,subprocess
sys.path.insert(0,'code')
from agent import data
from PIL import Image,ImageDraw
from concurrent.futures import ThreadPoolExecutor
ids={r['case_id'] for r in csv.DictReader(open('../remaining_review_cases.csv')) if 'visual' in r['root_cause']}
rows=[]
for t in map(json.loads,open('code/traces.jsonl')):
 if t['case_id'] not in ids:continue
 for v in t['creative_review']:
  ad=data.ad(v['ad_id']);samples=[]
  for name in (ad['media_path'] or '').splitlines():
   p=data.DATA/name
   if p.suffix=='.mp4':
    intervals=[(s['segment_start_ms'],s['segment_end_ms']) for s in v['segments']] or [(0,int(1000*float(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',str(p)]))))]
    samples.extend((p,int(a+(b-a)*f)) for a,b in intervals for f in ([.07,.5,.94] if len(intervals)>1 else [.03,.18,.33,.5,.67,.82,.96]))
   else:samples.append((p,None))
  rows.append((t['case_id'],v,ad,samples))
def read(pair):
 p,m=pair
 raw=subprocess.check_output(['ffmpeg','-v','error','-threads','1']+(['-ss',str(m/1000)] if m!=None else [])+['-i',str(p),'-frames:v','1','-vf','scale=240:-1','-f','image2pipe','-vcodec','mjpeg','-'])
 if raw:open('frames/'+p.stem+'_'+str(m)+'.jpg','wb').write(raw)
 im=Image.open(io.BytesIO(raw)) if raw else Image.new('RGB',(2,2));im.thumbnail((128,128));return im
import pathlib
pathlib.Path('frames').mkdir(exist_ok=True)
with ThreadPoolExecutor(5) as pool:
 for start in range(0,len(rows),8):
  sheet=Image.new('RGB',(129*max(len(r[3]) for r in rows[start:start+8])+84,150*len(rows[start:start+8])),'white');draw=ImageDraw.Draw(sheet)
  for j,(i,v,ad,ps) in enumerate(rows[start:start+8]):
   draw.text((0,150*j),i+'\n'+v['ad_id']+'\n'+str(bool(v['verdict'])),fill='black')
   for k,im in enumerate(pool.map(read,ps)):
    x=84+129*k;sheet.paste(im,(x,j*150));draw.text((x,150*j+129),str(ps[k][1]),fill='black')
  sheet.save('sheet%d.jpg'%start)

