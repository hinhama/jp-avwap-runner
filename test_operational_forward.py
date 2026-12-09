import unittest
from operational_forward import trial,group_report
class ForwardTests(unittest.TestCase):
    def s(self):
        return dict(signal_date="2026-12-09",methods=["EP","Fujiko4","Kabu-oji"],regime="C",code="1234")
    def test_next_open(self):
        self.assertEqual(trial(self.s(),[])["status"],"pending")
        b=[dict(date="2026-12-10",open=100,high=104,low=96,close=101),
           dict(date="2026-12-11",open=100,high=111,low=99,close=110)]
        r=trial(self.s(),b)
        self.assertEqual(r["status"],"closed")
        self.assertAlmostEqual(r["net_return"],.098)
        x=group_report([dict(self.s(),**r)])
        self.assertEqual(x["independent_count:2"]["closed"],1)
        self.assertIn("combination:EP+Fujiko4",x)
        self.assertEqual(x["ALL"]["quality"],"INSUFFICIENT_SAMPLE")
        self.assertNotIn("realized_equal_notional_drawdown",x["ALL"])
    def test_no_returns_yet(self):
        x=group_report([dict(self.s(),status="pending")])
        self.assertEqual(x["ALL"]["closed"],0)
        self.assertIsNone(x["ALL"]["win_rate"])
if __name__=="__main__": unittest.main()
