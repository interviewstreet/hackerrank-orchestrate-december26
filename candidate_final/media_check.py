from source import *
import subprocess,io
from PIL import Image,ImageDraw
frames=P('native');frames.mkdir(exist_ok=True)
log=[]
for did,d in ds.items():
 if 'visual' not in prior[cid(d)]['uncertainty'] or not scopes[d['scope_id']]['eligible']:continue
 ad=ads[d['ad_id']];path=P('dataset')/ad['media_path'];digest=hashlib.sha256(path.read_bytes()).hexdigest()
 assert digest==hashlib.sha256((P('..')/path).read_bytes()).hexdigest()
 intervals=sorted([x for x in segments if x['delivery_id']==did],key=lambda x:x['segment_start_ms'])
 start=intervals[0]['segment_start_ms'];end=intervals[-1]['segment_end_ms']
 tags=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0','-show_entries','frame=best_effort_timestamp_time,width,height','-of','json',str(path)]))['frames']
 use=[(j,t) for j,t in enumerate(tags) if start<=float(t['best_effort_timestamp_time'])*1000<end]
 assert all(b[0]==a[0]+1 for a,b in zip(use,use[1:]))
 folder=frames/did;folder.mkdir(exist_ok=True)
 subprocess.run(['ffmpeg','-loglevel','error','-y','-i',str(path),'-vf',f'trim=start_frame={use[0][0]}:end_frame={use[-1][0]+1}','-fps_mode','passthrough','-compression_level','1','-threads','3',str(folder/'%04d.png')],check=True)
 sheet=Image.new('RGB',(10*102,200*((len(use)+9)//10)),'white')
 for pos,(j,t) in enumerate(use):
  png=folder/f'{pos+1:04d}.png'
  ms=float(t['best_effort_timestamp_time'])*1000
  seg,=[s for s in intervals if s['segment_start_ms']<=ms<s['segment_end_ms']]
  im=Image.open(png);assert im.size==(t['width'],t['height'])
  log.append(dict(ad=ad['ad_id'],delivery=did,source=path,sha256=digest,segment=seg['segment_report_id'],**t,source_index=j,file=png,png_sha256=hashlib.sha256(png.read_bytes()).hexdigest(),copy=ad['ad_copy'],cta=ad['cta']))
  im.thumbnail((100,180));x=102*(pos%10);y=200*(pos//10);sheet.paste(im,(x,y));ImageDraw.Draw(sheet).text((x,y+180),str(pos+1)+' '+str(round(ms)),fill='black')
 sheet.save(did+'.jpg',quality=90)
 print(did,len(use),use[0],use[-1],digest,ad['ad_copy'],ad['cta'])
save('frame_manifest.csv',log)

