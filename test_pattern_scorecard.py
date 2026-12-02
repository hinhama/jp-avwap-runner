import unittest
from pattern_scorecard import scorecard,levels,assess,WEIGHTS
class PatternScoreTests(unittest.TestCase):
    def test_missing(self):
        s=scorecard({'rr':5})
        self.assertIsNone(s['grade'])
        self.assertEqual(s['upper_bound'],100)
    def test_full(self):
        self.assertEqual(scorecard(WEIGHTS)['grade'],'A')
    def test_bounds(self):
        with self.assertRaises(ValueError): scorecard({'rr':6})
    def test_long(self):
        p=dict(side='long',trigger=110,invalidation=100)
        l=levels(p,104,2)
        self.assertGreater(l['rr_proxy'],2)
        self.assertLess(l['sl_proxy'],100)
        self.assertFalse(assess(p,dict(close=104,atr14=2,atr_contraction=.7))['official_pass'])
    def test_short(self):
        l=levels(dict(side='short',trigger=100,invalidation=110),106,2)
        self.assertLess(l['tp1_proxy'],100)
        self.assertGreater(l['sl_proxy'],110)
    def test_invalid(self):
        self.assertIsNone(levels(dict(side='long',trigger=110,invalidation=100),111,2))
        self.assertIsNone(levels(dict(side='long'),104,2))
if __name__=='__main__': unittest.main()
