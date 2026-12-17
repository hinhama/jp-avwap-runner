import math
import unittest
import pandas as pd
from ep_market_v8 import acquire_price_window,calculate,valid_price_window

class Ticker:
    def __init__(self,*frames):self.frames=iter(frames);self.calls=[]
    def history(self,**kwargs):
        self.calls.append(kwargs)
        return next(self.frames)

class EpPriceTests(unittest.TestCase):
    asof='2026-12-16'
    def setUp(self):
        self.h=pd.DataFrame({'Close':1000.,'Volume':200000.},
                            index=pd.bdate_range(end=self.asof,periods=20))
    def test_finite_exact_date_raw_close(self):
        self.assertEqual(valid_price_window(self.h,self.asof),(1000.,200000000.))
    def test_retry_recovers_blank_same_date_without_adjustment(self):
        blank=self.h.copy()
        blank.loc[self.asof,'Close']=math.nan
        t=Ticker(blank,self.h)
        self.assertEqual(acquire_price_window(t,self.asof)[0],1000.)
        self.assertEqual(len(t.calls),2)
        self.assertTrue(all(c['auto_adjust'] is False for c in t.calls))
    def test_no_stale_backfill_or_compacted_turnover(self):
        missing=self.h.copy()
        missing.iloc[5,1]=math.nan
        with self.assertRaises(ValueError):
            acquire_price_window(Ticker(missing,self.h.iloc[:-1]),self.asof)
    def test_no_future_close_used_for_historical_replay(self):
        future=self.h.copy()
        future.loc['2026-12-17']=[9000.,200000.]
        self.assertEqual(valid_price_window(future,self.asof)[0],1000.)
    def test_nonfinite_enterprise_value_rejected(self):
        with self.assertRaises(ValueError):
            calculate(500.,1000.,math.nan,.06)
