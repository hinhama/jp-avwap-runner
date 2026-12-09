import unittest
from fujiko_momentum_diagnostics import rank_universe, operational
class FujikoTests(unittest.TestCase):
    def row(self,code,now,prior,**kw):
        f=dict(momentum_raw=now,momentum_prior=prior,stage2_proxy=True,
          ema20_gap=.03,ma50_gap=.08,high52_gap=-.05,range_contraction=True,
          prior_contraction=True,volume_ratio20=.8,volume_recent5=.7)
        f.update(kw)
        return dict(code=code,fujiko_inputs=f)
    def test_rank_and_pg(self):
        rows=[self.row('1001',.1,.4),self.row('1002',.2,.3),self.row('1003',.4,.1)]
        self.assertEqual(rank_universe(rows),3)
        f=rows[-1]['fujiko_inputs']
        self.assertEqual(f['rsr_proxy'],100)
        self.assertTrue(f['pg_a_proxy'])
        self.assertIsNone(f['official_rank'])
    def test_overheat(self):
        rows=[self.row('1001',.1,.4),self.row('1002',.4,.1,ema20_gap=.11)]
        rank_universe(rows)
        self.assertFalse(rows[-1]['fujiko_inputs']['pg_a_proxy'])
    def test_no_prior_contraction(self):
        rows=[self.row('1001',.1,.4),self.row('1002',.4,.1,prior_contraction=False)]
        rank_universe(rows)
        self.assertFalse(rows[-1]['fujiko_inputs']['pg_a_proxy'])
    def test_operational_tiers(self):
        rows=[self.row('1001',.1,.4),self.row('1002',.2,.3),self.row('1003',.4,.1)]
        for i,r in enumerate(rows):
            r.update(close=1000,turnover20=200_000_000,relative_strength={'20':.1})
            f=r['fujiko_inputs']
            f.update(operational_inputs=dict(momentum=f['momentum_raw'],prior=f['momentum_prior'],checks=[True]*7,stage2=True),
                     vcp_proxy=True,freshness='FRESH')
        operational(rows,True,'C')
        self.assertEqual(rows[-1]['fujiko_operational']['grade'],'ACE')
        self.assertEqual(rows[-1]['fujiko_operational']['timing'],'DEFER_MARKET')
        operational(rows,True,'B')
        self.assertEqual(rows[-1]['fujiko_operational']['timing'],'REVIEW_ENTRY')
        self.assertFalse(rows[-1]['fujiko_operational']['buy_permission'])
        rows[-1]['turnover20']=99_999_999
        operational(rows,True,'B')
        self.assertEqual(rows[-1]['fujiko_operational']['status'],'FAIL')
        operational(rows,False,'B')
        self.assertEqual(rows[-1]['fujiko_operational']['status'],'NOT_EVALUABLE')
    def test_operational_grade_a(self):
        r=self.row('1001',.4,.1)
        r.update(close=1000,turnover20=200_000_000)
        r['fujiko_inputs']['operational_inputs']=dict(momentum=.4,prior=.1,checks=[True]*6+[False],stage2=True)
        operational([r],True,'B')
        self.assertEqual(r['fujiko_operational']['grade'],'A')
        self.assertEqual(r['fujiko_operational']['timing'],'WATCH_A')
if __name__=='__main__': unittest.main()
