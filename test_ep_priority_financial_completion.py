import unittest
from ep_priority_financial_completion import forecast_row,assess_growth
class FinancialCompletionTests(unittest.TestCase):
    def test_forecast(self):
        r=forecast_row('通期 300,000 5.0 20,000 10.0 21,000 8.0 14,000 12.0 200.10')
        self.assertEqual(r['operating_profit'],20e9);self.assertEqual(r['net_income'],14e9)
    def test_ambiguous(self):
        self.assertIsNone(forecast_row('通期 300,000 20,000 14,000'))
        self.assertIsNone(forecast_row('通期 300,000 5.0 20,000 10.0 21,000 8.0 14,000 12.0 200.10 5'))
    def test_yoy(self):
        self.assertAlmostEqual(assess_growth(110,100),.1)
        self.assertIsNone(assess_growth(110,0))
