import unittest
from kabuoji_quality_diagnostics import assess, operational, long_term
class QualityTests(unittest.TestCase):
    def financial(self):
        return dict(status='ok',price_date='2026-12-01',nopat=20,capital=100,
                    interest_debt=10,cash=15,ep=14,ep_previous=12,ep_two_years_ago=10)
    def technical(self):
        return dict(fujiko_inputs=dict(stage2_proxy=True,research_phase='ACE_PROXY',
            freshness='FRESH',overheated=False),avwap=dict(grade_diagnostics=dict(research_grade='A')))
    def test_overlap(self):
        x=assess(self.financial(),self.technical(),'2026-12-01')
        self.assertTrue(x['research_overlap'])
        self.assertFalse(x['official_pass'])
        self.assertIsNone(x['official_score'])
    def test_stale(self):
        self.assertIsNone(assess(self.financial(),self.technical(),'2026-12-02')['financial_research'])
    def test_unknown_freshness(self):
        t=self.technical();t['fujiko_inputs']['freshness']='UNKNOWN'
        self.assertFalse(assess(self.financial(),t,'2026-12-01')['research_overlap'])
    def op_inputs(self):
        f=self.financial()
        f.update(sector='機械',equity=80,assets=120,operating_income=30,market_cap=200e9,ev=180,ep=14)
        t=self.technical()
        t.update(turnover20=1e9,kabuoji_weekly=dict(ma52=100,ma26=110,ma52_rising=True,
            close_to_ma52=1.1,log_slope=.01,trend_r2=.8,weekly_volatility=.02))
        return f,t
    def test_operational(self):
        f,t=self.op_inputs()
        x=operational(f,t,'2026-12-01',True,'C')
        self.assertEqual((x['status'],x['grade'],x['timing']),('PASS','S_PROXY','DEFER_MARKET'))
        self.assertIsNone(x['original_score'])
        self.assertFalse(x['buy_permission'])
        self.assertEqual(operational(f,t,'2026-12-01',False,'B')['status'],'NOT_EVALUABLE')
    def test_core_gate(self):
        f,t=self.op_inputs()
        f['market_cap']=99e9
        self.assertEqual(operational(f,t,'2026-12-01',True,'B')['status'],'FAIL')
        f['sector']='銀行業'
        self.assertEqual(operational(f,t,'2026-12-01',True,'B')['status'],'EXCLUDED')
    def test_missing_weekly(self):
        f,t=self.op_inputs()
        t.pop('kabuoji_weekly')
        self.assertEqual(operational(f,t,'2026-12-01',True,'B')['status'],'NOT_EVALUABLE')
    def test_weekly_causal(self):
        import pandas as pd
        ix=pd.bdate_range('2025-08-01','2026-12-02')
        h=pd.DataFrame({'Close':[100+i*.1 for i in range(len(ix))]},index=ix)
        a=long_term(h,'2026-12-01')
        h.loc['2026-12-02','Close']=10000
        self.assertEqual(a,long_term(h,'2026-12-01'))
if __name__=='__main__': unittest.main()
