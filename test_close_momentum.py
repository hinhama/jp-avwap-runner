import unittest
import pandas as pd
from momentum_diagnostics import momentum,close_momentum
class CloseMomentumTests(unittest.TestCase):
    def test_close_only(self):
        dates=pd.bdate_range('2026-01-01',periods=100)
        c=pd.Series([100+i/2+(i%7) for i in range(100)],index=dates)
        frame=pd.DataFrame({'Close':c,'High':c+1,'Low':c-1})
        asof=str(dates[-1].date())
        full=momentum(frame,asof)
        partial=close_momentum(frame[['Close']],asof)
        for k in ('rsi14','macd','macd_signal','macd_hist'):
            self.assertAlmostEqual(partial[k],full[k])
        self.assertEqual(partial['quality'],'CLOSE_ONLY')
        self.assertTrue(all(v is None for side in partial['divergence'].values() for v in side.values()))
    def test_invalid(self):
        dates=pd.bdate_range('2026-01-01',periods=100)
        frame=pd.DataFrame({'Close':[100]*99+[0]},index=dates)
        with self.assertRaises(ValueError):close_momentum(frame,str(dates[-1].date()))
