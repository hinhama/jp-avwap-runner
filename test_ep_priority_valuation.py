import unittest
from ep_priority_valuation import ratios,forecast_text
class ValuationTests(unittest.TestCase):
    def test_ratios(self):
        self.assertEqual(ratios(100,80,10),{'annual_per':10,'annual_pbr':1.25})
        self.assertEqual(ratios(100,0,-1),{'annual_per':None,'annual_pbr':None})
    def test_text(self):
        self.assertIn('営業利益',forecast_text('連結業績予想\n営業利益\n100'))
        self.assertEqual(forecast_text('売上高\n100'),'')
