import unittest
from dividend_component_candidates import extract

class ComponentsTests(unittest.TestCase):
    def test_annual(self):
        r=extract('当事業年度の配当につきましては、普通配当(1株当たり2円)に加え、記念配当(2円50銭)をあわせた、1株当たり4円50銭の配当を実施することを決定いたしました。')[0]
        self.assertEqual((r['ordinary_dps_candidate'],r['special_dps_candidate'],r['total_dps_candidate']),(2,2.5,4.5))
        self.assertEqual(r['scope'],'annual_candidate')
        self.assertFalse(r['verified'])
    def test_installment(self):
        r=extract('2026年2月期の剰余金の期末配当は、1株当たり10円(普通配当5円+記念配当5円)とさせていただきます。')[0]
        self.assertEqual(r['scope'],'installment_candidate')
        self.assertFalse(r['forecast_verified'])
    def test_reject(self):
        for s in ('普通配当5円、記念配当5円、合計11円。','普通配当5円。記念配当5円。合計10円。','株式分割前の普通配当5円、記念配当5円、合計10円。','普通配当5円、合計5円。'):
            self.assertEqual(extract(s),[])
