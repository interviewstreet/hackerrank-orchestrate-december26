"""Corrupt copies in memory only. Run after generating the scored traces."""
import sys,csv,json,unittest,copy
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from main import check,CODE
from agent import data,planner,run,clearance

class Integrity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with (data.DATA/'marketing_requests.csv').open(encoding='utf8') as f:qs=list(csv.DictReader(f))
        with (CODE/'traces.jsonl').open(encoding='utf8') as f:cls.inputs=list(zip(qs,map(json.loads,f),strict=True))
    def pick(self,match):
        return copy.deepcopy(next((q,t) for q,t in self.inputs if match(t)))
    def rejected(self,q,t):
        fail,review,_=check(q,t['output'],t)
        self.assertTrue(fail or review)
    def test_future_data(self):
        q,t=self.pick(lambda t:not t['creative_review'] and t['output']['allocations_json']!='[]')
        before=run.plan_case(q)[0]
        for table in ['secondary_reports','outcome_reports','ab_tests']:
            rows=data.table(table)
            did=t['records'][0]['deliveries'][0]
            fake=rows[0].copy()
            fake.update(delivery_id=did,reported_on='9999-12-31',count=999999,event=q['success_event'],stage='outcome',metric=q['secondary_metric'],numerator=99999,denominator=99999)
            rows.append(fake);data.index.cache_clear()
            try:self.assertEqual(before,run.plan_case(q)[0])
            finally:rows.pop();data.index.cache_clear()
    def test_claim(self):
        q,t=self.pick(lambda t:'"analyzed"' in t['output']['comparisons_json'])
        t['output']['rationale']='The new creative caused a statistically significant improvement.'
        self.assertTrue(check(q,t['output'],t)[0])
    def test_missing_reference(self):
        q,t=self.pick(lambda t:t['output']['allocations_json']!='[]')
        t['output']['evidence_refs_json']='[]'
        self.rejected(q,t)
    def test_misattribution(self):
        q,t=self.pick(lambda t:'"analyzed"' in t['output']['comparisons_json'])
        c=json.loads(t['output']['comparisons_json'])
        c[0]['design_audit']['batches'][0]['events']=987654
        t['output']['comparisons_json']=json.dumps(c)
        self.assertTrue(check(q,t['output'],t)[0])
    def test_invalid_array(self):
        q,t=self.pick(lambda t:True)
        t['output']['comparisons_json']='{}'
        self.assertTrue(check(q,t['output'],t)[0])
    def test_missing_visual(self):
        q,t=self.pick(lambda t:t['output']['allocations_json']!='[]' and any(v['condition'] and 'trafficking handoff' in v['condition'] for v in t['creative_review']))
        t['creative_review']=[]
        self.assertTrue(check(q,t['output'],t)[0])
    def test_budget(self):
        q,t=self.pick(lambda t:t['output']['allocations_json']!='[]')
        t['output']['unallocated_budget_usd']=str(float(t['output']['unallocated_budget_usd'])+1)
        self.assertTrue(check(q,t['output'],t)[0])
    def test_boundary(self):
        for op,bad in [('<=',501),('>=',499)]:
            q=dict(secondary_operator=op,secondary_limit_pct='5')
            rec=dict(num=500,den=10000,secondary_pending=False)
            self.assertTrue(planner.meets(rec,q))
            self.assertFalse(planner.meets(dict(rec,num=bad),q))
            self.assertIsNone(planner.meets(dict(rec,secondary_pending=True),q))
    def test_vision_schema(self):
        q,t=self.pick(lambda t:any(v['verdict'] for v in t['creative_review']))
        v=next(v for v in t['creative_review'] if v['verdict'])
        self.assertFalse(clearance.SCHEMA.is_valid(v['verdict']|dict(passes='true')))
        self.assertFalse(clearance.SCHEMA.is_valid(v['verdict']|dict(amount=1)))
        v['verdict']['description']='Unsupported visual observation'
        self.assertTrue(check(q,t['output'],t)[0])
    def test_forged_test(self):
        q,t=self.pick(lambda t:'"fits_deadline"' in t['output']['comparisons_json'])
        cs=json.loads(t['output']['comparisons_json'])
        cs[-1]['result_date']='2000-01-01'
        t['output']['comparisons_json']=json.dumps(cs)
        self.assertTrue(check(q,t['output'],t)[0])
if __name__=='__main__':unittest.main()

