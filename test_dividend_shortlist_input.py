import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from dividend_shortlist_input import select


class ShortlistInputTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.day="2026-12-11"
        self.index=dict(asof=self.day,quality="DIAGNOSTIC_ONLY",coverage="FULL_ATTEMPT",
                        universe=3689,attempted=3689,usable=3572,unavailable=117,
                        provider_outage=False,official_pass_count=None)

    def publish(self):
        (self.root/"index.json").write_text(json.dumps(self.index))
        (self.root/"published_run.json").write_text(json.dumps(
            dict(run_id="48962615651",collector="success",publish="success",summary=self.index)))

    def test_same_session_publication_or_manual_review(self):
        self.publish()
        for trigger in (None,"48962615651"):
            self.assertEqual(select(self.root,self.day,trigger),("48962615651","READY"))

    def test_green_noop_does_not_select_or_shadow_publication(self):
        self.publish()
        self.assertEqual(select(self.root,self.day,"48974201189"),
                         (None,"TRIGGER_DID_NOT_PUBLISH_CURRENT_FULL_SNAPSHOT"))
        self.assertEqual(select(self.root,self.day)[0],"48962615651")

    def test_stale_partial_and_missing_receipt_skip(self):
        self.assertIsNone(select(self.root,self.day)[0])
        self.publish()
        self.assertIsNone(select(self.root,"2026-12-14")[0])
        self.index["attempted"]=40
        self.publish()
        self.assertIsNone(select(self.root,self.day)[0])
        (self.root/"published_run.json").rename(self.root/"latest_run.json")
        self.assertIsNone(select(self.root,self.day)[0])
