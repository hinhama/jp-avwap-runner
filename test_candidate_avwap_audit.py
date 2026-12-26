import unittest
from candidate_avwap_audit import row_audit,csv_rows,collect,SnapshotNotReady,fetch_public
from unittest.mock import patch
from urllib.error import HTTPError,URLError
from io import BytesIO
import json
from tempfile import TemporaryDirectory
from pathlib import Path
class AuditTests(unittest.TestCase):
    def test_event_not_official(self):
        raw=dict(status="ok",price_date="2026-12-10",stale_sessions="0",close_adjusted="100",
            data_basis="auto_adjusted_daily_typical_price_volume",y_avwap="90",e_avwap="95",s_avwap="98",e_anchor="2026-11-10")
        td=dict(price_date="2026-12-10",e_anchor="2026-11-10",event_grade="E1_EVENT",decision="watch_only")
        c=dict(code="1234",close=100)
        r=row_audit(c,raw,td,None,"2026-12-10")
        self.assertEqual(r["status"],"POSITION_EVENT_ALIGNED")
        self.assertEqual(r["above_count"],3)
        self.assertFalse(r["buy_permission"])
        self.assertIsNone(r["official_grade"])
        self.assertFalse(r["latest_release_verified"])
        self.assertFalse(row_audit(c,raw,td|{"e_anchor":"2026-11-11"},None,"2026-12-10")["event_match"])
        self.assertEqual(row_audit(c,raw|{"price_date":"2026-12-09"},td,None,"2026-12-10")["status"],"HOLD")
        self.assertEqual(row_audit(c,raw|{"close_adjusted":"101"},td,None,"2026-12-10")["status"],"HOLD")
    def test_duplicate_csv_rejected(self):
        with self.assertRaises(ValueError):csv_rows("code,close\n1234,10\n1234,10\n")
    def test_transient_snapshot_mismatches_are_distinct_from_integrity_errors(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            def put(path,doc):
                p=root/path
                p.parent.mkdir(parents=True,exist_ok=True)
                p.write_text(json.dumps(doc))
            final={"asof":"2026-12-24","regime":"B","input_count":0,"rows":[],"watch_count":0}
            multi={"asof":"2026-12-23","regime":"B","rows":[]}
            idx={"price_date":"2026-12-24","total_rows":1,"chunks":{"12":{"count":1}}}
            def fetch(path):return json.dumps(idx)
            put("final_candidates/latest.json",final)
            put("multi_screen/latest.json",multi)
            with self.assertRaisesRegex(SnapshotNotReady,"final/multi"):
                collect(root,"a"*40,fetch)
            put("multi_screen/latest.json",multi|{"asof":final["asof"]})
            with self.assertRaisesRegex(SnapshotNotReady,"public AVWAP"):
                collect(root,"a"*40,lambda _:json.dumps(idx|{"price_date":"2026-12-23"}))
            put("technical_diagnostics/index.json",{"asof":final["asof"],"tdnet_run_id":"1"})
            put("tdnet/index.json",{"run_id":"2"})
            with self.assertRaisesRegex(SnapshotNotReady,"technical/TDnet"):
                collect(root,"a"*40,fetch)
            # Structural corruption must still be a hard failure, not a retriable race.
            with self.assertRaises(ValueError) as exc:
                collect(root,"a"*40,lambda _:json.dumps(idx|{"total_rows":2}))
            self.assertNotIsInstance(exc.exception,SnapshotNotReady)

    def test_transient_public_transport_retries_same_revision(self):
        url="https://raw.githubusercontent.com/hinhama/jp-avwap-data/"+"a"*40+"/data/avwap_index.json"
        with patch("candidate_avwap_audit.urlopen",side_effect=[
            HTTPError(url,503,"Backend.max_conn reached",{},None),URLError("temporary connection"),BytesIO(b"{}")]) as open_url,patch("candidate_avwap_audit.sleep") as pause:
            self.assertEqual(fetch_public("a"*40,"data/avwap_index.json"),"{}")
            self.assertEqual([x.args[0] for x in open_url.call_args_list],[url]*3)
            self.assertEqual([x.args[0] for x in pause.call_args_list],[1,2])
    def test_exhausted_transport_is_retryable_not_publishable(self):
        with patch("candidate_avwap_audit.urlopen",side_effect=HTTPError("url",503,"overloaded",{},None)) as open_url,patch("candidate_avwap_audit.sleep"):
            with self.assertRaisesRegex(SnapshotNotReady,"public transport temporarily unavailable"):
                fetch_public("a"*40,"data/chunks/12.csv")
            self.assertEqual(open_url.call_count,3)
    def test_missing_public_object_is_hard_failure(self):
        with patch("candidate_avwap_audit.urlopen",side_effect=HTTPError("url",404,"missing",{},None)) as open_url,patch("candidate_avwap_audit.sleep") as pause:
            with self.assertRaises(HTTPError):
                fetch_public("a"*40,"data/chunks/12.csv")
            self.assertEqual(open_url.call_count,1)
            pause.assert_not_called()

if __name__=="__main__":unittest.main()
