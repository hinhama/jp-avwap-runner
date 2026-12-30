import math
import unittest
import pandas as pd
from ep_market_v8 import acquire_price_window,acquire_price_evidence,calculate,valid_price_window
import exchange_calendars as xc

class Ticker:
    def __init__(self,*frames):self.frames=iter(frames);self.calls=[]
    def history(self,**kwargs):
        self.calls.append(kwargs)
        return next(self.frames)

class EpPriceTests(unittest.TestCase):
    asof='2026-12-16'
    def setUp(self):
        self.h=pd.DataFrame({'Close':1000.,'Volume':200000.},
                            index=xc.get_calendar('XTKS').sessions_in_range('2026-10-01',self.asof)[-20:].tz_localize(None))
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
    def test_alternative_client_with_future_row_cannot_lookahead(self):
        stale=self.h.iloc[:-1]
        future=self.h.copy()
        future.loc['2026-12-17']=[9000.,200000.]
        calls=[]
        def download(**kwargs):
            calls.append(kwargs)
            return future
        source=Ticker(stale,stale)
        self.assertEqual(acquire_price_evidence(source,self.asof,download),(1000.,200000000.,'download_extended_end'))
        self.assertEqual(len(source.calls),2)
        self.assertEqual(len(calls),1)
        self.assertFalse(calls[0]['auto_adjust'])
        self.assertEqual(calls[0]['end'],'2026-12-18')
    def test_alternative_stale_and_missing_session_rejected(self):
        stale=self.h.iloc[:-1]
        with self.assertRaises(ValueError):
            acquire_price_evidence(Ticker(stale,stale),self.asof,lambda **kw:stale)
        missing=self.h.drop(self.h.index[5])
        missing.loc[pd.Timestamp('2026-11-02')]=[1000.,200000.]
        with self.assertRaises(ValueError):
            valid_price_window(missing,self.asof)
    def test_nonfinite_enterprise_value_rejected(self):
        with self.assertRaises(ValueError):
            calculate(500.,1000.,math.nan,.06)
