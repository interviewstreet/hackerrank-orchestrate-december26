import csv,sqlite3,json
q=next(r for r in csv.DictReader(open('dataset/marketing_requests.csv',encoding='utf-8-sig')) if r['case_id']=='case_192')
print('REQUEST',json.dumps(q,ensure_ascii=False))
for db,sql in [('case_scopes','select * from case_scopes where case_id=?'),('ads','select * from ads where ad_id in (?,?)'),('ad_limits','select * from ad_limits where ad_id in (?,?)'),('video_segment_metrics','select v.* from video_segment_metrics v join delivery_report d using(delivery_id) join ads a on a.ad_id=d.ad_id where d.ad_id in (?,?)')]:
 c=sqlite3.connect('dataset/'+db+'.sqlite');c.row_factory=sqlite3.Row
 params=('case_192',) if db=='case_scopes' else ('ad_200','ad_201')
 rows=[dict(x) for x in c.execute(sql,params)]
 print(db,json.dumps(rows,ensure_ascii=False))
 c.close()
