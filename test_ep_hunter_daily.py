import unittest
from ep_hunter_daily import annual,build
class DailyTests(unittest.TestCase):
    def row(self):
        return dict(code='1301',status='ok',price_date='2026-12-07',financial_date='2026-03-31',shares_source='dated_share_series',cf_complete=True,base_pass=True,ep=20,ep_previous=15,ep_two_years_ago=10,ep_growth=.33,ep_ev=.06,ev=333,capital=100,spread=.1,ep_wacc8=18,close=500,turnover20=1e9)
    def test_annual(self):
        self.assertEqual(annual(self.row(),'2026-12-07'),('PASS','S_ANNUAL'))
        self.assertEqual(annual(dict(self.row(),base_pass=False),'2026-12-07'),('FAIL',None))
        self.assertEqual(annual(dict(self.row(),cf_complete=False),'2026-12-07'),('NOT_EVALUABLE',None))
    def test_stale(self):
        r=self.row();s=dict(issues=[],shards=20,asof=['2026-12-07'],attempted=1,status={'ok':1})
        g=dict(asof='2026-12-07',fresh=True,grade='C')
        f=dict(asof=g['asof'],rule_version='EP_HUNTER_V1',quality='FORMAL_RULE_PARTIAL_COVERAGE',selected=1,rows=[dict(code='1301',formal_status='PASS',official_pass=True,official_grade='S')])
        a,b=build([r],s,g,f,{},'2026-12-08')
        self.assertFalse(a['fresh']);self.assertIsNone(a['operational_confirmed_pass_count']);self.assertIsNone(b[0]['operational_grade']);self.assertIsNone(a['official_pass_count']);self.assertEqual(b[0]['formal_status'],'NOT_EVALUABLE')
        a,b=build([r],s,g,f,{},'2026-12-07')
        self.assertEqual(a['confirmed_pass_count'],1);self.assertEqual(a['operational_confirmed_pass_count'],1);self.assertEqual(b[0]['operational_grade'],'S');self.assertFalse(b[0]['official_buy_permission'])
