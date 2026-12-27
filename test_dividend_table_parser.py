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

    def test_actual_annual_wide_layout(self):
        # Exact layout from TDnet source excerpt, run 51840178193, code 1383.
        head='2.配当の状況\n年間配当金 配当金総額 配当性向 純資産配当率\n第1四半期末 第2四半期末 第3四半期末 期末 合計 (合計) (連結) (連結)\n円 銭 円 銭 円 銭 円 銭 円 銭 百万円 % %\n'
        prior='2026年10月期 - 0.00 - 10.00 10.00 16 8.7 0.7\n'
        forecast='2027年10月期(予想) - 0.00 - 10.00 10.00 12.8'
        r=parse(head+prior+forecast+'\n3.2027年10月期の連結業績予想')
        self.assertEqual((r['prior_total_dps'],r['forecast_total_dps']),(10,10))
        self.assertFalse(r['verified'])
        for bad in ('2027年10月期(予想) - 0.00 - 10.00 12.8',
                    '2027年10月期(予想) - 0.00 - 10.00 12.00 12.8',
                    '2027年10月期(予想) - 0.00 - 10.00 - 12.8',
                    '2027年10月期(予想) - 0.00 - 10.00 10.00 12.8 99'):
            self.assertIsNone(parse(head+prior+bad)['forecast_total_dps'])
        self.assertIsNone(parse(head.replace('純資産配当率','未知の列')+prior+forecast)['forecast_total_dps'])
