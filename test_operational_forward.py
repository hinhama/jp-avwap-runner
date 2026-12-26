import unittest
from operational_forward import trial,group_report,run_cycle,CaptureDeferred,capture
from unittest.mock import patch
from datetime import datetime
from zoneinfo import ZoneInfo
from tempfile import TemporaryDirectory
from pathlib import Path
import json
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
    def test_dividend_outage_keeps_prior_outcomes_and_no_new_cohort(self):
        now=datetime(2026,12,11,6,49,tzinfo=ZoneInfo("Asia/Tokyo"))
        with TemporaryDirectory() as root:
            prior={"signal_count":2,"status_counts":{"pending":2},"results":[]}
            with patch("operational_forward.capture",side_effect=CaptureDeferred("missing dividend_operational")), patch("operational_forward.forward",return_value=prior) as advance:
                x=run_cycle(root,now)
                advance.assert_called_once_with(root,now)
            self.assertEqual(x["capture_status"]["status"],"DEFERRED_SOURCE")
            self.assertEqual(x["capture_status"]["source_session"],"2026-12-10")
            self.assertEqual(x["signal_count"],2)
            self.assertFalse((Path(root)/"forward/snapshots/2026-12-10.json").exists())
            self.assertEqual(json.loads((Path(root)/"forward/performance.json").read_text()),x)
    def test_ep_refresh_defers_capture_but_keeps_integrity_failures(self):
        now=datetime(2026,12,25,9,0,tzinfo=ZoneInfo("Asia/Tokyo"))
        with TemporaryDirectory() as root:
            p=Path(root)/"multi_screen/latest.json"
            p.parent.mkdir(parents=True)
            doc={"asof":"2026-12-24","regime":"B","sources":{"technical":{"state":"READY"}}}
            for source in ({"state":"STALE_OR_INCOMPLETE"},
                           {"state":"UNAVAILABLE","reason":"EP stale or incomplete"}):
                doc["sources"]["EP"]=source
                p.write_text(json.dumps(doc))
                with patch("operational_forward.expected_session",return_value=doc["asof"]):
                    with self.assertRaisesRegex(CaptureDeferred,"missing EP"):
                        capture(root,now)
                self.assertFalse((Path(root)/"forward/snapshots/2026-12-24.json").exists())
            doc["sources"]["EP"]={"state":"UNAVAILABLE","reason":"EP candidate count or grade mismatch"}
            p.write_text(json.dumps(doc))
            with patch("operational_forward.expected_session",return_value=doc["asof"]):
                with self.assertRaises(ValueError) as exc:
                    capture(root,now)
            self.assertNotIsInstance(exc.exception,CaptureDeferred)

    def test_stale_multi_and_expected_ep_refresh_keep_existing_outcomes(self):
        now=datetime(2026,12,25,9,0,tzinfo=ZoneInfo("Asia/Tokyo"))
        with TemporaryDirectory() as root:
            p=Path(root)/"multi_screen/latest.json"
            p.parent.mkdir(parents=True)
            prior={"signal_count":1,"status_counts":{"closed":1},"results":[{"id":"2026-12-21:1234","status":"closed"}]}
            for stamp in ("2026-12-23","2026-12-24"):
                p.write_text(json.dumps({"asof":stamp,"regime":"B","sources":{"technical":{"state":"READY"},"EP":{"state":"STALE_OR_INCOMPLETE"}}}))
                with patch("operational_forward.expected_session",return_value="2026-12-24"), patch("operational_forward.forward",return_value=dict(prior)) as advance:
                    x=run_cycle(root,now)
                    advance.assert_called_once_with(root,now)
                self.assertEqual(x["capture_status"]["status"],"DEFERRED_SOURCE")
                self.assertEqual(x["results"],prior["results"])
                self.assertFalse((Path(root)/"forward/snapshots/2026-12-24.json").exists())
            p.write_text(json.dumps({"asof":"2026-12-24","regime":"B","sources":{"technical":{"state":"READY"},"EP":{"state":"UNAVAILABLE","reason":"EP candidate count or grade mismatch"}}}))
            with patch("operational_forward.expected_session",return_value="2026-12-24"), patch("operational_forward.forward") as advance:
                with self.assertRaisesRegex(ValueError,"missing EP"):
                    run_cycle(root,now)
                advance.assert_not_called()

    def test_integrity_error_still_fails_closed(self):
        now=datetime(2026,12,11,6,49,tzinfo=ZoneInfo("Asia/Tokyo"))
        with patch("operational_forward.capture",side_effect=ValueError("pass count mismatch")), patch("operational_forward.forward") as advance:
            with self.assertRaisesRegex(ValueError,"pass count mismatch"):
                run_cycle("unused",now)
            advance.assert_not_called()
    def test_old_multi_waits_without_freezing_previous_day(self):
        now=datetime(2026,12,11,6,49,tzinfo=ZoneInfo("Asia/Tokyo"))
        with TemporaryDirectory() as root:
            p=Path(root)/"multi_screen/latest.json"
            p.parent.mkdir(parents=True)
            p.write_text(json.dumps(dict(asof="2026-12-09",regime="B")))
            prior={"signal_count":2,"status_counts":{"pending":2},"results":[]}
            with patch("operational_forward.forward",return_value=prior):
                x=run_cycle(root,now)
            self.assertEqual(x["capture_status"]["status"],"DEFERRED_SOURCE")
            self.assertFalse((Path(root)/"forward/snapshots/2026-12-10.json").exists())

if __name__=="__main__": unittest.main()
