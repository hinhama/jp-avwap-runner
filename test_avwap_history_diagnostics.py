import unittest
import pandas as pd
from avwap_history_diagnostics import anchored_history
class AVWAPHistoryTests(unittest.TestCase):
    def frame(self):
        ix=pd.bdate_range(end='2026-12-01',periods=20)
        c=pd.Series(range(100,120),index=ix,dtype=float)
        return pd.DataFrame(dict(High=c+4,Low=c-1,Close=c,Volume=1000.0))
    def test_close_basis(self):
        h=self.frame()
        r=anchored_history(h,str(h.index[0].date()),'2026-12-01',109.5)
        self.assertEqual(r['method'],'close')
        self.assertGreater(r['slope5'],0)
    def test_mismatch(self):
        h=self.frame()
        with self.assertRaises(ValueError): anchored_history(h,str(h.index[0].date()),'2026-12-01',500)
    def test_stale(self):
        h=self.frame()
        with self.assertRaises(ValueError): anchored_history(h,str(h.index[0].date()),'2026-12-02',109.5)
if __name__=='__main__': unittest.main()
