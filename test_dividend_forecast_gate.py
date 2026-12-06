import unittest
from dividend_forecast_gate import assess
class ForecastTests(unittest.TestCase):
    def test_missing(self):
        self.assertIsNone(assess({},None,'2026-12-02')['official_pass'])
    def test_verified(self):
        h=dict(close=1000,historical_mean_yields={'1':.04},historical_yield_p90=.05)
        e=dict(disclosed_on='2026-11-01',fiscal_end='2027-03-31',source_url='https://example.com',verified=True,forecast_ordinary_dps=50,prior_ordinary_dps=40,special_dividend_excluded=True,operating_cf=100,free_cf=80,annual_cash_dividends=60,cashflow_verified=True,policy_verified=True)
        r=assess(h,e,'2026-12-02')
        self.assertNotIn('forecast_start_price',r)
        self.assertNotIn('forecast_strong_price',r)
        self.assertNotIn('above_historical_mean',r['checks'])
        self.assertIn('verified_ordinary_dividend_and_yield_history',r['missing'])
        self.assertEqual(r['forecast_ordinary_yield'],.05)
        self.assertTrue(r['checks']['fcf_covers_dividend'])
        self.assertIsNone(r['official_pass'])
        self.assertNotIn('forecast_ordinary_yield',assess(h,dict(e,special_dividend_excluded=False),'2026-12-02'))
        self.assertNotIn('forecast_ordinary_yield',assess(h,dict(e,disclosed_on='2026-12-03'),'2026-12-02'))
    def test_verified_history_not_vendor_proxy(self):
        from datetime import date,timedelta
        end=date(2026,12,2)
        obs=[dict(date=str(end-timedelta(days=i)),yield_=0) for i in range(1100) if (end-timedelta(days=i)).weekday()<5]
        obs=[{'date':r['date'],'yield':.03 if i%4 else .06,'comparable':True} for i,r in enumerate(obs)]
        e=dict(disclosed_on='2026-11-01',fiscal_end='2027-03-31',source_url='https://example.com',verified=True,forecast_ordinary_dps=50,prior_ordinary_dps=40,special_dividend_excluded=True,ordinary_yield_history_verified=True,ordinary_yield_observations=obs)
        r=assess(dict(close=1000,historical_mean_yields={'1':.20},historical_yield_p90=.30),e,str(end))
        self.assertAlmostEqual(r['forecast_start_price'],r['entry_plan']['start_price'])
        self.assertAlmostEqual(r['forecast_strong_price'],50/.06)
        self.assertTrue(r['checks']['above_historical_mean'])
        self.assertIsNone(r['official_pass'])
if __name__=='__main__': unittest.main()
