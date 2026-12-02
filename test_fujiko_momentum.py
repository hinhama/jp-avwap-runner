import unittest
from fujiko_momentum_diagnostics import rank_universe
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
if __name__=='__main__': unittest.main()
