"""Local negative tests. Synthetic fixtures never enter production or its usage counts."""
import json,os,sys,tempfile,unittest,urllib.error
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from agent import llm,planner,context
class TestBoundaries(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        for p in (patch.dict(os.environ,dict(CAMPAIGN_MODEL='1',CAMPAIGN_REPLAY='0',LLM_BASE_URL='https://example.invalid',LLM_MODEL='test',LLM_API_KEY='test-only')),
                  patch.object(llm,'CACHE',Path(self.tmp.name)),patch.object(llm,'blocked',False),
                  patch.object(llm,'USAGE',dict(llm.USAGE)),patch.object(llm.time,'sleep')):
            p.start()
            self.addCleanup(p.stop)
    def test_unknown_field_cannot_set_spending(self):
        contract=llm.schema(passes='bool',frame={'enum':['image 1']})
        with patch.object(llm.urllib.request,'urlopen'),patch.object(llm.json,'load') as response:
            for invalid in [{'passes':True,'frame':'image 1','budget':1},{'passes':'yes','frame':'image 1'},{'passes':True,'frame':'absent'}]:
                response.return_value={'choices':[{'message':{'content':json.dumps(invalid)}}]}
                self.assertIsNone(llm.ask('test',{},[],contract,'unit'))
            self.assertFalse(list(llm.CACHE.rglob('*.json')))
    def test_rate_limit_stops_calls(self):
        with patch.object(llm.urllib.request,'urlopen',side_effect=urllib.error.HTTPError('https://example.invalid',429,'test',{},None)) as remote:
            for _ in range(2):
                self.assertIsNone(llm.ask('test',{},[],llm.schema(passes='bool'),'unit'))
            self.assertEqual(remote.call_count,3)
    def test_invalid_assignment_quote(self):
        comparison=dict(risks=['assignment independence unverified'],assignment_evidence=['One cohort was never assigned randomly.'])
        with patch.object(llm,'ask',return_value=dict(quote='Invented evidence without any source in the text',concern='repeat exposure')):
            context.audit_assignment(comparison)
        self.assertNotIn('assignment_caution',comparison)
    def test_guardrails(self):
        record=dict(num=1,den=10,secondary_pending=False)
        for op in ('<=','>='):
            self.assertTrue(planner.meets(record,dict(secondary_operator=op,secondary_limit_pct=10)))
        self.assertIsNone(planner.meets(dict(record,secondary_pending=True),dict(secondary_operator='<=',secondary_limit_pct=10)))
if __name__=='__main__':unittest.main()
