import unittest
import pandas as pd
from ep_ttm import calculate_ttm

class TestTTM(unittest.TestCase):
    def frames(self):
        dates=pd.to_datetime(['2026-09-30','2026-06-30','2026-03-31','2025-12-31','2025-09-30'])
        inc=pd.DataFrame([[25,25,25,25,25]],index=['Operating Income'],columns=dates)
        bs=pd.DataFrame([[100]*5,[20]*5,[20]*5],index=['Stockholders Equity','Total Debt','Cash And Cash Equivalents'],columns=dates)
        cf=pd.DataFrame([[10]*5],index=['Operating Cash Flow'],columns=dates)
        return inc,bs,cf
    def test_calculation(self):
        r=calculate_ttm(*self.frames())
        self.assertAlmostEqual(r['ttm_ep'],64)
        self.assertAlmostEqual(r['ttm_ep_wacc8'],62)
        self.assertAlmostEqual(r['ttm_operating_cf'],40)
        self.assertEqual(r['ttm_status'],'experimental')
    def test_missing_quarter(self):
        inc,bs,cf=self.frames()
        with self.assertRaises(ValueError): calculate_ttm(inc.iloc[:,:4],bs,cf)
    def test_missing_debt(self):
        inc,bs,cf=self.frames()
        with self.assertRaises(ValueError): calculate_ttm(inc,bs.drop('Total Debt'),cf)
    def test_missing_cf(self):
        inc,bs,cf=self.frames()
        self.assertIsNone(calculate_ttm(inc,bs,cf.iloc[:0])['ttm_operating_cf'])
if __name__=='__main__': unittest.main()
