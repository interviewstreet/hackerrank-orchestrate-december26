import csv
from pathlib import Path
p=Path('new_evidence_frames.csv')
rows=list(csv.DictReader(p.open(encoding='utf-8-sig',newline='')))
for r in rows:
 r['source']=r['source'].replace('dataset/dataset','dataset').replace(chr(92),'/')
 r['file']=r['file'].replace(chr(92),'/')
with p.open('w',encoding='utf-8',newline='') as f:
 w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
print('fixed',len(rows),'rows')
