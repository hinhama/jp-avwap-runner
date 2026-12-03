import unittest
from dividend_table_parser import parse
class Tests(unittest.TestCase):
    def test_layouts(self):
        head='2.配当の状況\n年間配当金\n期末 合計\n'
        for prior,forecast,a,b in [
            ('2026年3月期 ― ― ― 150.00 150.00','2027年3月期(予想) ― 160.00 160.00',150,160),
            ('2026年3月期 - 10.00 - 45.00 55.00','2027年3月期(予\n- 52.00 62.00\n想)',55,62),
            ('2025年12月期 - 0.00 - 35.00 35.00','2026年12月期(予想) 35.00 35.00',35,35)]:
            r=parse(head+prior+'\n'+forecast)
            self.assertEqual((r['prior_total_dps'],r['forecast_total_dps']),(a,b))
            self.assertFalse(r['verified'])
        self.assertIsNone(parse(head+'2026年9月期 - 20.00 - 20.00 40.00\n2027年9月期(予想) - - - - -')['forecast_total_dps'])
