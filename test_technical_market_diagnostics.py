import unittest
import pandas as pd
from price_volume_diagnostics import features
from technical_market_diagnostics import classify

class TechnicalTests(unittest.TestCase):
    def frame(self):
        ix=pd.bdate_range(end='2026-12-01',periods=260)
        c=pd.Series([100+i*.1 for i in range(len(ix))],index=ix)
        return pd.DataFrame(dict(Open=c,High=c+.5,Low=c-.5,Close=c,Volume=1000.0))
    def test_features(self):
        f=features(self.frame(),'2026-12-01')
        self.assertAlmostEqual(f['atr14'],1.0)
        self.assertTrue(f['ma25_rising'])
        self.assertTrue(classify(f)['trend_watch'])
        self.assertEqual(classify(f)['decision'],'diagnostic_only')
    def test_future(self):
        h=self.frame()
        expected=features(h,'2026-12-01')
        h.loc[pd.Timestamp('2026-12-02')]=[1000,1100,900,1000,99999]
        self.assertEqual(features(h,'2026-12-01'),expected)
    def test_stale(self):
        with self.assertRaises(ValueError): features(self.frame(),'2026-12-02')
    def test_bad_bar(self):
        h=self.frame(); h.iloc[-1,h.columns.get_loc('Low')]=999
        with self.assertRaises(ValueError): features(h,'2026-12-01')
    def test_breakout(self):
        h=self.frame();h.iloc[-1]=[130,132,129,131,2000]
        self.assertTrue(classify(features(h,'2026-12-01'))['breakout_watch'])
if __name__=='__main__': unittest.main()
