from pathlib import Path as P
p=P('code/evaluation/verify.py')
s=p.read_text('utf8').replace('from agent.clearance import SCHEMA,CACHE','from provenance import inspect')
s=s.split("        z=v['verdict']")[0]+"""        inspect(v,q,ds,fields,review)
    for x in fields['creative_recommendations_json']:
        if x['element']=='visible cue':
            require(any(v['ad_id']==x['ad_variant_id'] and (v.get('verdict') or {}).get('passes') and x['reference']==v['verdict']['frame']+' '+v['verdict']['description'] for v in t['creative_review']),'invented creative cue')
        if x['proposed_change'].startswith('Test only. '):
            require(any(c['status']=='proposed' and c['arms'][1]==x['proposed_change'][11:] and c['varied']==[x['element']] for c in fields['comparisons_json']),'unsupported experiment edit')
"""
p.write_text(s,encoding='utf8')
p=P('code/evaluation/main.py');s=p.read_text().replace('except (KeyError,','except (OSError,OverflowError,KeyError,').replace('except (TypeError,','except (OSError,OverflowError,TypeError,')
s=s.replace('    assert list(rows[0])','    assert len(cases)==len(rows)==len(set(r["case_id"] for r in rows))==500\\n    assert list(rows[0])').replace('        traces = {t["case_id"]: t for t in map(json.loads, f)}','        raw=list(map(json.loads,f))\\n        assert [t["case_id"] for t in raw]==[r["case_id"] for r in rows]\\n        traces = {t["case_id"]: t for t in raw}')
p.write_text(s)

