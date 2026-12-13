from pathlib import Path
p=Path('scan_new_evidence.py')
lines=p.read_text(encoding='utf-8-sig').splitlines()
ix=next(i for i,x in enumerate(lines) if "w=csv.DictWriter(f,fieldnames=['ad'" in x)
lines[ix:ix+1]=[" for r in selected:","  r['source']=r['source'].replace(chr(92),'/')","  r['file']='../candidate_final/'+r['file'].replace(chr(92),'/')"," w=csv.DictWriter(f,fieldnames=['ad','delivery','source','sha256','segment','best_effort_timestamp_time','file','png_sha256','copy','cta','width','height','source_index']);w.writeheader();w.writerows(selected)"]
p.write_text('\n'.join(lines)+'\n',encoding='utf8')
