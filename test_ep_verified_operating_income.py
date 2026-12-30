import unittest
from unittest.mock import patch
import pandas as pd
import exchange_calendars as xc
import ep_market_v8 as market
from ep_verified_operating_income import reviewed_operating_income

class ReviewedOperatingIncome(unittest.TestCase):
    def test_exact_code_and_period(self):
        self.assertEqual(reviewed_operating_income('3193','2026-07-31','2026-10-27'), (2797226000,'S100Z9DH'))
        self.assertEqual(reviewed_operating_income('3194','2026-07-31','2026-12-11'), (None,None))
        self.assertEqual(reviewed_operating_income('3193','2026-10-31','2026-12-11'), (None,None))

    def test_no_lookahead(self):
        self.assertEqual(reviewed_operating_income('3193','2026-07-31','2026-10-26'), (None,None))

    def test_inspect_recomputes_ep_with_filed_operating_profit(self):
        dates = pd.to_datetime(['2026-07-31','2025-07-31','2024-07-31','2023-07-31'])
        inc = pd.DataFrame([[34856216000,3121482000,3248880000,1400000000]],index=['Operating Income'],columns=dates)
        bs = pd.DataFrame([[9000000000]*4,[1000000000]*4,[5000000000]*4],index=['Stockholders Equity','Total Debt','Cash And Cash Equivalents'],columns=dates)
        cf = pd.DataFrame([[3000000000]*4],index=['Operating Cash Flow'],columns=dates)
        prices = pd.DataFrame({'Close':1240.0,'Volume':200000},index=xc.get_calendar('XTKS').sessions_in_range('2026-10-01','2026-12-11')[-21:].tz_localize(None))
        with patch.object(market,'financial_frames',return_value=(inc,bs,cf)), patch.object(market,'dated_shares',return_value=(23072568,'2026-12-11','dated_share_series')), patch.object(market.yf,'Ticker') as ticker, patch.object(market,'download_raw',side_effect=AssertionError('unexpected network call')):
            ticker.return_value.history.return_value=prices
            row=market.inspect('3193','2026-12-11',sector='小売業')
            control=market.inspect('3194','2026-12-11',sector='小売業')
        self.assertEqual(row['operating_income'],2797226000)
        self.assertAlmostEqual(row['ep'],2797226000*.7-5000000000*.06)
        self.assertEqual(row['edinet_fields'],'op:2026-07-31:S100Z9DH')
        self.assertFalse(row['base_pass'])
        self.assertEqual(control['operating_income'],34856216000)
