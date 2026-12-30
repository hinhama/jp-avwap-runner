import csv
import tempfile
import unittest
from pathlib import Path
from ep_failed_shard_audit import audit, classify

class Tests(unittest.TestCase):
    def test_classification(self):
        self.assertEqual(classify("raw price evidence unavailable: missing reference-date raw close or price history"), "raw_price")
        self.assertEqual(classify("need four annual balance sheets"), "annual_history")
        self.assertEqual(classify("missing verified shares outstanding"), "shares")
        self.assertEqual(classify("unrecognized secret-looking text"), "other_error")

    def test_failed_shard_without_summary(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"ep-v8-part-0"
            p.mkdir()
            with (p/"ep_latest.csv").open("w", newline="") as f:
                w=csv.DictWriter(f,fieldnames=["code","status","error"])
                w.writeheader()
                w.writerow({"code":"1234","status":"unavailable","error":"missing verified shares outstanding"})
                w.writerow({"code":"1235","status":"excluded_financial"})
            x=audit(d,"123")
            self.assertEqual(x["attempted"],2)
            self.assertEqual(x["errors"],{"shares":1})
            self.assertFalse(x["shards"][0]["summary_present"])
            self.assertEqual(x["shards"][1]["status"],"ARTIFACT_MISSING")
            self.assertFalse(x["publishable"])
