import unittest
from unittest.mock import patch
import pandas as pd
from dividend_history_diagnostics import metrics, merge_recent, recover_recent

class TestDividendDiagnostics(unittest.TestCase):
    def frame(self):
        ix=pd.bdate_range('2020-01-01','2026-12-01')
        h=pd.DataFrame({'Close':1000.0,'Dividends':0.0},index=ix)
        for yr in range(2020,2027):
            for month in (3,9):
                i=h.index.searchsorted(pd.Timestamp(yr,month,15))
                if i<len(h): h.iloc[i,1]=20.0
        return h
    def test_regular(self):
        m=metrics(self.frame(),'2026-12-01')
        self.assertAlmostEqual(m['trailing_yield'],.04)
        self.assertAlmostEqual(m['proxy_start_price'],1000,delta=10)
        self.assertEqual(m['decision'],'diagnostic_only')
    def test_future_cutoff(self):
        h=self.frame()
        h.loc[pd.Timestamp('2026-12-02')]=[1.0,1000.0]
        self.assertEqual(metrics(h,'2026-12-01'),metrics(self.frame(),'2026-12-01'))
    def test_stale(self):
        with self.assertRaises(ValueError): metrics(self.frame(),'2026-12-02')
    def test_no_dividend(self):
        h=self.frame(); h['Dividends']=0.0
        m=metrics(h,'2026-12-01')
        self.assertFalse(m['watch']); self.assertIsNone(m['proxy_start_price'])
    def test_recent_merge(self):
        h=self.frame()
        recent=h.iloc[-10:].copy()
        result=merge_recent(h.iloc[:-1],recent,'2026-12-01')
        self.assertEqual(metrics(result,'2026-12-01'),metrics(h,'2026-12-01'))
    def test_recent_merge_preserves_new_distribution(self):
        h=self.frame()
        h.loc[h.index[-1],'Dividends']=10.0
        recent=h.iloc[-10:].copy()
        result=merge_recent(h.iloc[:-1],recent,'2026-12-01')
        self.assertAlmostEqual(metrics(result,'2026-12-01')['trailing_yield'],.05)
    def test_recent_merge_rejects_conflict(self):
        h=self.frame()
        recent=h.iloc[-10:].copy()
        recent.iloc[0,0]*=2
        with self.assertRaises(ValueError):
            merge_recent(h.iloc[:-1],recent,'2026-12-01')
    def test_recent_merge_rejects_missing_actions(self):
        h=self.frame()
        with self.assertRaises(ValueError):
            merge_recent(h.iloc[:-1],h.iloc[-10:].drop(columns=['Dividends']),'2026-12-01')
    def test_recent_merge_rejects_gap(self):
        h=self.frame()
        with self.assertRaises(ValueError):
            merge_recent(h.iloc[:-2],h.iloc[-1:],'2026-12-01')
    def test_exact_recent_fetch_keeps_raw_distribution(self):
        h=self.frame()
        h.loc[h.index[-1],'Dividends']=10.0
        with patch('dividend_history_diagnostics.download_raw',return_value=h.iloc[-10:]) as fetch:
            result,errors,dates=recover_recent(h.iloc[:-1],['1234'],'2026-12-01',long_single=True)
        self.assertEqual(fetch.call_args.kwargs['end'],'2026-12-02')
        self.assertEqual(fetch.call_count,1)
        self.assertFalse(errors)
        self.assertEqual(result['1234'][1],'raw_recent_exact_session')
        self.assertAlmostEqual(metrics(result['1234'][0],'2026-12-01')['trailing_yield'],.05)
        self.assertEqual(dates[('raw_recent_exact_session','2026-12-01')],1)

    def test_recent_uses_second_window_after_stale_response(self):
        h=self.frame()
        with patch('dividend_history_diagnostics.download_raw',side_effect=[h.iloc[-10:-1],h.iloc[-10:]]) as fetch:
            result,errors,dates=recover_recent(h.iloc[:-1],['1234'],'2026-12-01',long_single=True)
        self.assertFalse(errors)
        self.assertEqual(fetch.call_args.kwargs,{'period':'1mo'})
        self.assertEqual(result['1234'][1],'raw_recent_relative_range')
        self.assertEqual(dates[('raw_recent_exact_session','2026-11-30')],1)

    def test_both_windows_stale_never_fills_with_previous_close(self):
        h=self.frame()
        with patch('dividend_history_diagnostics.download_raw',return_value=h.iloc[-10:-1]):
            result,errors,_=recover_recent(h.iloc[:-1],['1234'],'2026-12-01',long_single=True)
        self.assertFalse(result)
        self.assertEqual(errors,{'1234':'stale close'})

    def test_missing(self):
        with self.assertRaises(ValueError): metrics(self.frame().drop(columns=['Dividends']),'2026-12-01')

if __name__=='__main__': unittest.main()
