from pathlib import Path as P
from PIL import Image,ImageDraw
import sqlite3,json,io,subprocess,hashlib
db=sqlite3.connect('file:dataset/ads.sqlite?mode=ro',uri=True)
sheet=Image.new('RGB',(1080,4*225),'white')
for j,(aid,times) in enumerate([('ad_200',[580,1290,2110,2390,3020,4080]),('ad_201',[32040,32980,33490,34110,34720,35350]),('ad_50',[700,3400,6720,9450,12600,13890]),('ad_51',[300,7500,12100,20500,24500,28900])]):
 body,cta,path=db.execute('select ad_copy,cta,media_path from ads where ad_id=?',(aid,)).fetchone()
 print(aid,body,cta)
 for k,m in enumerate(times):
  raw=subprocess.check_output(['ffmpeg','-loglevel','error','-ss',str(m/1000),'-i','dataset/'+path,'-frames:v','1','-vf','scale=384:-1','-f','image2pipe','-vcodec','mjpeg','-'])
  im=Image.open(io.BytesIO(raw));im.thumbnail((179,195));sheet.paste(im,(180*k,225*j));ImageDraw.Draw(sheet).text((180*k,225*j+197),aid+' '+str(m)+'ms',fill='black')
sheet.save('additional.jpg')

