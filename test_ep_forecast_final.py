import unittest
from ep_forecast_final import parse_region
SAMPLE="""３．2027年３月期の連結業績予想（2026年４月１日～2027年３月31日）
                    (％表示は、対前期増減率)
                            親会社株主に帰属 １株当たり
       売上高      営業利益     経常利益
                            する当期純利益 当期純利益
          百万円 ％ 百万円 ％ 百万円 ％ 百万円 ％ 円銭
   通期          107,000 3.2 8,700 6.4 8,700 4.6 5,750 △11.2 315.45
(注) 直近に公表されている業績予想からの修正の有無 ：無"""
class TestForecastFinal(unittest.TestCase):
    def test_real_header(self):
        r=parse_region(SAMPLE,2027)
        self.assertEqual(r['operating_profit'],8.7e9)
        self.assertEqual(r['net_income'],5.75e9)
    def test_wrong_year(self):
        self.assertIsNone(parse_region(SAMPLE,2026))
    def test_wrong_unit(self):
        self.assertIsNone(parse_region(SAMPLE.replace('百万円','千円'),2027))
    def test_ambiguous(self):
        self.assertIsNone(parse_region(SAMPLE+'\n通期 107,000 3.2 8,800 6.4 8,700 4.6 5,750 △11.2 315.45',2027))
