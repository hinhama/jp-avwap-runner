import unittest
from datetime import date,timedelta
from dividend_entry_plan import assess
class EntryTests(unittest.TestCase):
    def series(self):
        end=date(2026,12,4)
        return [dict(date=(end-timedelta(days=i)).isoformat(),yield_=0) for i in []] + [
            {'date':(end-timedelta(days=i)).isoformat(),'yield':.04 if i%5 else .06,'comparable':True}
            for i in range(1100) if (end-timedelta(days=i)).weekday()<5]
    def test_plan(self):
        r=assess(60,self.series(),'2026-12-04',ordinary_verified=True,history_verified=True)
        self.assertEqual(r['decision'],'entry_plan_research_only')
        self.assertAlmostEqual(r['strong_price'],1000)
        self.assertAlmostEqual(sum(x['allocation'] for x in r['stages']),1)
        self.assertGreater(r['start_price'],r['strong_price'])
        self.assertEqual([x['allocation'] for x in r['stages']],[.10,.15,.20,.25,.30])
        self.assertIsNone(r['official_pass'])
    def test_missing(self):
        self.assertEqual(assess(60,self.series(),'2026-12-04')['decision'],'insufficient_evidence')
        self.assertEqual(assess(60,self.series()[:100],'2026-12-04',ordinary_verified=True,history_verified=True)['decision'],'insufficient_evidence')
    def test_future(self):
        s=self.series()+[{'date':'2026-12-05','yield':.05,'comparable':True}]
        self.assertEqual(assess(60,s,'2026-12-04',ordinary_verified=True,history_verified=True)['decision'],'insufficient_evidence')
