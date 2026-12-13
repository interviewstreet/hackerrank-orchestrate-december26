"""Worked-case micro scores. Matching an ID does not validate an explanation."""
from pathlib import Path
import csv,json
ROOT=Path(__file__).resolve().parents[2]
def read(p):
    with p.open(encoding='utf8') as f:return {r['case_id']:r for r in csv.DictReader(f)}
def scores():
    gold=read(ROOT/'dataset/sample_output.csv')
    pred=read(ROOT/'sample_predictions.csv')
    assert pred.keys()==gold.keys()
    for field,fn in [('comparisons',lambda x:(x['status'],x.get('comparison_id'))),
                     ('creative_recommendations',lambda x:(x.get('ad_variant_id'),x['element'].lower())),
                     ('creative_recommendations',lambda x:x.get('ad_variant_id')),
                     ('evidence_refs',lambda x:x['source_id'])]:
        def keys(rows):
            return {(i,fn(x)) for i,r in rows.items() for x in json.loads(r[field+'_json'])}
        g,p=keys(gold),keys(pred)
        hit=len(g&p)
        print(f'{field} ({"strict" if field.startswith("creative") and isinstance(next(iter(g))[1], tuple) else "ID"}): {hit}/{len(p)} precision {hit/max(1,len(p)):.1%}, {hit}/{len(g)} recall {hit/max(1,len(g)):.1%}')
if __name__=='__main__':scores()
