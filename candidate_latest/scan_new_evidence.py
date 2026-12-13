import csv,hashlib,pathlib
from collections import defaultdict
root=pathlib.Path('.')
# Reconfirm the attached requests match the participant dataset semantically.
with open(r'C:\Users\nanda\Downloads\marketing_requests.csv',encoding='utf-8-sig',newline='') as f: attached=list(csv.DictReader(f))
with open(root/'dataset/marketing_requests.csv',encoding='utf-8-sig',newline='') as f: local=list(csv.DictReader(f))
assert attached==local and len(local)==500
# Compare source bytes with the preserved completed audit input set.
source=list((root/'dataset').rglob('*'))
source=[p for p in source if p.is_file()]
ref=pathlib.Path(r'C:\Users\nanda\hackerrank-orchestrate-december26\candidate_final\revised\dataset')
diffs=[str(p.relative_to(root/'dataset')) for p in source if not (ref/p.relative_to(root/'dataset')).is_file() or hashlib.sha256(p.read_bytes()).digest()!=hashlib.sha256((ref/p.relative_to(root/'dataset')).read_bytes()).digest()]
assert not diffs
with open('evidence_checklist.csv',encoding='utf-8-sig',newline='') as f: cases=list(csv.DictReader(f))
with open('sensitivity.csv',encoding='utf-8-sig',newline='') as f: sens=list(csv.DictReader(f))
with open('assignment_retests.csv',encoding='utf-8-sig',newline='') as f: assign=list(csv.DictReader(f))
with open(r'C:\Users\nanda\hackerrank-orchestrate-december26\candidate_final\frame_manifest.csv',encoding='utf-8-sig',newline='') as f: frames=list(csv.DictReader(f))
with open('new_evidence_scan.csv','w',encoding='utf-8',newline='') as f:
 w=csv.DictWriter(f,fieldnames=['case_id','as_of','open_issue','source_records_rechecked','additional_evidence_found','result','decision_changed','remaining_requirement']);w.writeheader()
 for c in cases:
  i=c['case_id']; u=c['uncertainty']
  if 'Oblique view' in u:
   src='signed placement ad-limit; delivered video and copy/CTA; sampled full-resolution frames'
   extra='Reviewed four consecutive frames at 3.033333–3.133333s. Clip visible while running; camera is three-quarter toward wearer, not an unambiguous side profile.'
   rem='Client or trafficking confirmation that this served angle satisfies “side-on” requirement.'
  elif any(a['case_id']==i for a in assign):
   src='raw assignment rows; eligible scope roster; delivery/outcome/guardrail records'
   extra='Assignment schema contains aggregate arm/delivery fields only, no subject or household IDs; no reconciled roster found.'
   rem='Signed user/household-level roster reconciliation and funded randomized retest.'
  else:
   rows=[x for x in sens if x['case_id']==i]
   src='eligible delivery reports; outcome and secondary report rows; report and settlement dates; signed limits'
   extra=f'Rechecked {len(rows)} pending row(s). Reports that settle after as_of remain unknown. Bounds and pass thresholds are in sensitivity.csv.'
   rem=c['release']
  w.writerow({'case_id':i,'as_of':c['as_of'],'open_issue':c['root_cause'],'source_records_rechecked':src,'additional_evidence_found':extra,'result':c['decision_validity'],'decision_changed':'no','remaining_requirement':rem})
# Copy metadata for extra actual frames reviewed this turn. Preserve asset and frame hashes.
selected=[r for r in frames if (r['ad']=='ad_200' and r['delivery']=='delivery_2072' and 3.03<=float(r['best_effort_timestamp_time'])<=3.14) or (r['ad']=='ad_201' and r['delivery']=='delivery_2073' and abs(float(r['best_effort_timestamp_time'])-33.566667)<0.02)]
assert len([r for r in selected if r['ad']=='ad_200'])>=4 and any(r['ad']=='ad_201' for r in selected)
with open('new_evidence_frames.csv','w',encoding='utf-8',newline='') as f:
 for r in selected:
  r['source']=r['source'].replace(chr(92),'/')
  r['file']='../candidate_final/'+r['file'].replace(chr(92),'/')
 w=csv.DictWriter(f,fieldnames=['ad','delivery','source','sha256','segment','best_effort_timestamp_time','file','png_sha256','copy','cta','width','height','source_index']);w.writeheader();w.writerows(selected)
print('Requests match:',len(attached),'Source files hash-identical:',len(source),'differences:',len(diffs),'cases scanned:',len(cases),'pending measurement rows:',len(sens),'assignment cases:',len(assign),'frames reviewed:',len(selected))


