import unittest
import numpy as np
import pandas as pd
from pattern_swing_diagnostics import detect
from pattern_scorecard import assess

class GeometryTests(unittest.TestCase):
    def frame(self):
        # Two distinct lows, separated by a neckline, with a pre-breakout recovery.
        x=np.interp(np.arange(100),[0,25,50,60,70,80,99],[125,115,115,95,110,95,108])
        ix=pd.bdate_range(end='2026-12-01',periods=len(x))
        return pd.DataFrame(dict(Close=x,High=x+.5,Low=x-.5,Volume=1000.),index=ix)
    def test_double_bottom(self):
        found=[p for p in detect(self.frame(),'2026-12-01') if p['pattern']=='double_bottom']
        self.assertTrue(found)
        self.assertTrue(all(0<=p['geometry_research']<=25 for p in found))
    def test_future_excluded(self):
        h=self.frame()
        expected=detect(h,'2026-12-01')
        h.loc[pd.Timestamp('2026-12-02')]=[500,501,499,10000]
        self.assertEqual(detect(h,'2026-12-01'),expected)
    def test_score_separation(self):
        p=dict(side='long',trigger=110,invalidation=100,geometry_research=21,gap=.02)
        f=dict(close=104,atr14=2,atr_contraction=.7,ma={'25':103,'75':100},
               ma25_rising=True,relative_volume=.7)
        x=assess(p,f)
        self.assertEqual(x['research_scorecard']['points']['geometry'],21)
        self.assertIsNone(x['scorecard']['points']['geometry'])
        self.assertFalse(x['official_pass'])
if __name__=='__main__': unittest.main()
