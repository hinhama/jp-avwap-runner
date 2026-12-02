import unittest
from dividend_forecast_gate import assess
class ForecastTests(unittest.TestCase):
    def test_missing(self):
        self.assertIsNone(assess({},None,'2026-12-02')['official_pass'])
    def test_verified(self):
        h=dict(close=1000,historical_mean_yields={'1':.04},historical_yield_p90=.05)
        e=dict(disclosed_on='2026-11-01',fiscal_end='2027-03-31',source_url='https://example.com',verified=True,forecast_ordinary_dps=50,prior_ordinary_dps=40,special_dividend_excluded=True,operating_cf=100,free_cf=80,annual_cash_dividends=60,cashflow_verified=True,policy_verified=True)
        r=assess(h,e,'2026-12-02')
        self.assertEqual(r['forecast_start_price'],1250)
        self.assertEqual(r['forecast_strong_price'],1000)
        self.assertTrue(r['checks']['fcf_covers_dividend'])
        self.assertIsNone(r['official_pass'])
        self.assertNotIn('forecast_ordinary_yield',assess(h,dict(e,special_dividend_excluded=False),'2026-12-02'))
        self.assertNotIn('forecast_ordinary_yield',assess(h,dict(e,disclosed_on='2026-12-03'),'2026-12-02'))
if __name__=='__main__': unittest.main()
