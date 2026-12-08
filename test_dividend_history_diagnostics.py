import unittest
import pandas as pd
from dividend_history_diagnostics import metrics, merge_recent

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
    def test_missing(self):
        with self.assertRaises(ValueError): metrics(self.frame().drop(columns=['Dividends']),'2026-12-01')

if __name__=='__main__': unittest.main()
