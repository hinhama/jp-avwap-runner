import unittest
from credit_macro_probe import audit,parse_csv,parse_boj,parse_boj_pdf

class ProbeTest(unittest.TestCase):
    def test_consecutive_window_does_not_forward_fill(self):
        data={"2026-12-08":10,"2026-12-10":12}
        r=audit(data,["2026-12-08","2026-12-09","2026-12-10"],"sp500")
        self.assertEqual(r["missing_recent"],["2026-12-09"])
        self.assertNotIn("sma200",r)
        self.assertEqual(r["last_observation_date"],"2026-12-10")
    def test_exact_window_averages_close(self):
        self.assertEqual(audit({"a":10,"b":12},["a","b"],"sp500")["sma200"],11)
    def test_csv_never_interprets_missing_as_zero(self):
        self.assertEqual(parse_csv("observation_date,SP500\n2026-12-09,.\n","SP500"),{"2026-12-09":None})
    def test_boj_keeps_17h_column(self):
        h='<table><tr><td>code</td><td>FXERD04</td><td>FXERD05</td></tr><tr><td>2026/12/08</td><td>160.53</td><td>160.35</td></tr></table>'
        self.assertEqual(parse_boj(h),{"2026-12-08":160.53})

    def test_boj_daily_uses_17h_bid_ask_and_same_date(self):
        report="Bank  of  Japan US dollar / yen December  9,  2026\nAt 9:00 JST 160.73-76 1.08\n  At 17:00 JST 161.21−23 1.08"
        self.assertEqual(parse_boj_pdf(report,"2026-12-09"),161.22)
        with self.assertRaises(ValueError):
            parse_boj_pdf(report,"2026-12-10")

    def test_boj_daily_bilingual_layout(self):
        report=("Bank of Japan US dollar/yen December 9, 2026\n"
                "  9:00時点     160.73-76  1.08\n   At 9:00 JST\n"
                " 17:00時点     161.21-23  1.08\n   At 17:00 JST\n")
        self.assertEqual(parse_boj_pdf(report,"2026-12-09"),161.22)
