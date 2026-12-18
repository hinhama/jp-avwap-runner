import unittest
from credit_macro_probe import audit,parse_csv,parse_boj,parse_boj_pdf, add_confirmed_sp_close, dated_sp_evidence, SPDJI
from datetime import datetime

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

    def test_sp500_only_final_observation_can_be_reconciled(self):
        now=datetime.fromisoformat("2026-12-10T08:00:00-05:00")
        days=["2026-12-08","2026-12-09"]
        ev=dict(session=days[-1],source=SPDJI,instrument="S&P 500 USD Price Return",
                review="INDEX_PROVIDER_PAGE_RECONCILED",
                source_timestamp="2026-12-09T17:40:00-05:00",close=7258.07)
        r,p=add_confirmed_sp_close({days[0]:7257.08},days,ev,now)
        self.assertEqual(r[days[1]],7258.07)
        self.assertEqual(p["status"],"FINAL_SESSION_FROM_INDEX_PROVIDER")
        self.assertEqual(add_confirmed_sp_close({},days,ev,now)[1]["status"],"MULTIPLE_SESSIONS_MISSING")
        self.assertEqual(add_confirmed_sp_close({},["2026-12-10"],ev,now)[0],{})
        with self.assertRaisesRegex(ValueError,"disagreement"):
            add_confirmed_sp_close(r|{days[1]:7200},days,ev,now)
        with self.assertRaisesRegex(ValueError,"timestamp"):
            add_confirmed_sp_close({days[0]:7257.08},days,ev|{"source_timestamp":"2026-12-09T13:05:00-05:00"},now)

    def test_sp500_lookup_does_not_reuse_prior_day(self):
        import json
        from pathlib import Path
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as root:
            p=Path(root)
            (p/"2026-12-09-sp500.json").write_text(json.dumps({"session":"2026-12-09"}))
            self.assertIsNone(dated_sp_evidence(p,"2026-12-10"))
            self.assertEqual(dated_sp_evidence(p,"2026-12-09")["session"],"2026-12-09")
            (p/"2026-12-10-sp500.json").write_text(json.dumps({"session":"2026-12-09"}))
            with self.assertRaisesRegex(ValueError,"session_mismatch"):
                dated_sp_evidence(p,"2026-12-10")

    def test_fred_table_backup_preserves_missing_and_rejects_disagreement(self):
        from unittest.mock import patch
        from credit_macro_probe import retrieve_fred_sp500
        h=("<table><tr><th>Series ID</th><td>SP500</td></tr>"
           "<tr><th>Source</th><td>S&amp;P Dow Jones Indices LLC</td></tr>"
           "<tr><th>Frequency</th><td>Daily, Close</td></tr></table>"
           '<div id="extra-rows">\n#2026-12-08|7257.08\n#2026-12-09|.\n</div>')
        dates=["2026-12-08","2026-12-09"]
        with patch("credit_macro_probe.fetch",side_effect=[TimeoutError(),h]):
            rows,proof=retrieve_fred_sp500("csv",dates)
        self.assertEqual(rows,{"2026-12-08":7257.08})
        self.assertEqual(proof["history_endpoint"],"FRED_TABLE")
        self.assertEqual(audit(rows,dates,"sp500")["missing_sessions"],1)
        bad="observation_date,SP500\n2026-12-08,7500\n"
        with patch("credit_macro_probe.fetch",side_effect=[bad,h]):
            with self.assertRaisesRegex(ValueError,"disagreement"):
                retrieve_fred_sp500("csv",dates)

    def test_post_close_crosscheck_is_not_official_and_requires_matching_day_and_price(self):
        from credit_macro_probe import CBOE_SPX
        now=datetime.fromisoformat("2026-12-11T08:00:00-05:00")
        days=["2026-12-09","2026-12-10"]
        ev=dict(session=days[-1],source=CBOE_SPX,instrument="S&P 500 USD Price Return",
                review="CBOE_POST_CLOSE_AP_MATCH_RESEARCH_ONLY",
                source_timestamp="2026-12-10T16:14:59-05:00",close=7046.57,
                corroboration=dict(source="https://apnews.com/article/sample",session=days[-1],close=7046.57))
        rows,proof=add_confirmed_sp_close({days[0]:7258.07},days,ev,now)
        self.assertEqual(rows[days[-1]],7046.57)
        self.assertTrue(proof["needs_official_close_for_production"])
        with self.assertRaisesRegex(ValueError,"corroboration"):
            add_confirmed_sp_close({},days,ev|{"corroboration":ev["corroboration"]|{"close":7046.56}},now)
        with self.assertRaisesRegex(ValueError,"timestamp"):
            add_confirmed_sp_close({},days,ev|{"source_timestamp":"2026-12-10T15:55:00-05:00"},now)

    def test_fred_table_accepts_grouped_records_but_rejects_bad_text(self):
        from credit_macro_probe import parse_fred_sp500_table
        prefix=("<table><tr><th>Series ID</th><td>SP500</td></tr>"
                "<tr><th>Source</th><td>S&amp;P Dow Jones Indices LLC</td></tr>"
                "<tr><th>Frequency</th><td>Daily, Close</td></tr></table>")
        def page(rows):
            return prefix+'<div id="extra-rows">'+rows+'</div>'
        data="#2026-12-15|6893.46 #2026-12-16|6974.08"
        self.assertEqual(parse_fred_sp500_table(page(data)),{"2026-12-15":6893.46,"2026-12-16":6974.08})
        with self.assertRaisesRegex(ValueError,"row_invalid"):
            parse_fred_sp500_table(page(data+" unexpected"))
        with self.assertRaisesRegex(ValueError,"duplicate"):
            parse_fred_sp500_table(page(data+" #2026-12-16|6974.08"))

    def test_forced_c_diagnostic_one_confirmed_trigger_is_sufficient(self):
        from credit_macro_probe import forced_c_diagnostic
        exact="EXACT_WINDOW_AVAILABLE"
        inputs={"us10y_treasury":{"status":exact,"last_published_value":4.9},
                "sp500":{"status":exact,"close":6900,"sma200":7300,"observations":200},
                "boj_usdjpy":{"status":exact,"return_5_sessions":0.0068}}
        r=forced_c_diagnostic(inputs)
        self.assertTrue(r["forced_c"])
        self.assertFalse(r["credit_authorization"])
        self.assertIsNone(r["formal_grade"])
        self.assertIsNone(r["flags"]["brent"])
        inputs["sp500"]["status"]="RESEARCH_WINDOW_AVAILABLE_OFFICIAL_CLOSE_UNCONFIRMED"
        self.assertIsNone(forced_c_diagnostic(inputs)["forced_c"])
        inputs["boj_usdjpy"]["return_5_sessions"]=-.05
        self.assertTrue(forced_c_diagnostic(inputs)["forced_c"])
        inputs["boj_usdjpy"]["return_5_sessions"]=-.0499
        inputs["us10y_treasury"]["last_published_value"]=5.50
        self.assertIsNone(forced_c_diagnostic(inputs)["forced_c"])
        inputs["us10y_treasury"]["last_published_value"]=5.51
        self.assertTrue(forced_c_diagnostic(inputs)["forced_c"])

    def test_v1_exact_sp_window_and_boj_comparisons(self):
        from datetime import date,timedelta
        days=[str(date(2025,1,1)+timedelta(days=i)) for i in range(200)]
        rows={d:100+i for i,d in enumerate(days)}
        a=audit(rows,days,"sp500")
        self.assertEqual(a["v1_sessions"],days)
        self.assertEqual(a["v1_closes"],list(range(100,300)))
        self.assertEqual(a["high60"],299)
        self.assertEqual(a["sma50"],274.5)
        j=days[-21:]
        b=audit(rows,j,"boj_usdjpy")
        self.assertEqual(b["comparison_date"],j[-6])
        self.assertEqual(b["comparison_20_date"],j[0])
        self.assertAlmostEqual(b["return_5_sessions"],299/294-1)
        self.assertAlmostEqual(b["return_20_sessions"],299/279-1)
        missing=rows.copy();missing.pop(j[0])
        self.assertEqual(audit(missing,j,"boj_usdjpy")["status"],"EXPECTED_WINDOW_UNAVAILABLE")
        self.assertEqual(audit(missing,j[-6:],"boj_usdjpy")["status"],"EXACT_WINDOW_AVAILABLE")

    def test_independent_treasury_session_calendar(self):
        from datetime import date
        from credit_macro_probe import treasury_sessions
        self.assertEqual(treasury_sessions(date(2026,12,17)),
                         ["2026-12-10","2026-12-11","2026-12-14","2026-12-15","2026-12-16","2026-12-17"])
        self.assertNotIn("2026-11-11",treasury_sessions(date(2026,11,12)))
        self.assertEqual(treasury_sessions(date(2026,11,11))[-1],"2026-11-10")

    def test_treasury_six_sessions_and_calendar_mismatch(self):
        from credit_macro_probe import treasury_window
        days=["2026-12-10","2026-12-11","2026-12-14","2026-12-15","2026-12-16","2026-12-17"]
        rows=dict(zip(days,[4.93,4.88,4.86,4.84,4.90,4.99]))
        a=treasury_window(rows,days)
        self.assertEqual(a["status"],"EXACT_WINDOW_AVAILABLE")
        self.assertEqual(a["v1_observation_candidate"]["status"],"SIFMA_CALENDAR_MATCH")
        self.assertEqual(a["v1_observation_candidate"]["change_5_bp"],6.0)
        for bad in (rows|{days[2]:None},rows|{"2026-12-13":4.99}):
            a=treasury_window(bad,days)
            self.assertEqual(a["status"],"EXPECTED_WINDOW_UNAVAILABLE")
            self.assertNotIn("change_5_bp",a["v1_observation_candidate"])
