import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from financial_revision_health import check_row, REGISTRY, checks

class RestatementChecks(unittest.TestCase):
    def setUp(self):
        d=TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root=Path(d.name)
        self.rev=dict(code="9368",period="2026-03-31",published="2026-10-29",
                      corrected_operating_profit_million_yen=4946,superseded_operating_profit_million_yen=4957)
        self.p=self.root/"shared_financial"
        self.p.mkdir()
    def file(self,value,date="2026-03-31",corrupt=False):
        s=f"code,status,price_date,financial_date,operating_income\n9368,ok,2026-12-09,{date},{value}\n"
        (self.p/"part-93.csv").write_text(s)
        (self.p/"index.json").write_text(json.dumps(dict(asof="2026-12-09",quality="ANNUAL_PROXY_ONLY",
                              parts=[dict(path="part-93.csv",sha256="" if corrupt else hashlib.sha256(s.encode()).hexdigest())])))
        return check_row(self.root,"2026-12-09",self.rev)[1]
    def test_superseded(self):
        self.assertEqual(self.file(4957000000),"SUPERSEDED_OPERATING_PROFIT")
    def test_issuer_precision(self):
        self.assertEqual(self.file(4946885000),"REVISION_OPERATING_PROFIT_MATCH")
    def test_other_bad_value_not_assumed_old(self):
        self.assertEqual(self.file(4900000000),"OPERATING_PROFIT_RECONCILIATION_NEEDED")
    def test_unrelated_newer_year_does_not_confirm_historical(self):
        self.assertEqual(self.file(4957000000,"2027-03-31"),"REVISION_HISTORICAL_ROW_NOT_CHECKED")
    def test_hash_mismatch(self):
        self.assertEqual(self.file(4946000000,corrupt=True),"REVISION_INPUT_UNAVAILABLE")
    def test_malformed_registry(self):
        p=self.root/REGISTRY
        p.parent.mkdir(parents=True)
        p.write_text("{")
        self.assertEqual(checks(self.root,"2026-12-09")[0][1],"REVISION_REGISTRY_UNAVAILABLE")

    def test_annual_filing_detects_older_fiscal_period(self):
        self.rev = dict(code="9368",kind="ANNUAL_FILING_PERIOD",period="2026-09-30",published="2026-11-11")
        self.assertEqual(self.file(4946000000,"2025-09-30"),"ANNUAL_INPUT_PERIOD_BEHIND")
        self.assertEqual(self.file(4946000000,"2026-09-30"),"ANNUAL_INPUT_PERIOD_CURRENT")
        self.assertEqual(self.file(4946000000,"2026-10-31"),"ANNUAL_INPUT_PERIOD_CURRENT")
        self.assertEqual(self.file(4946000000,"2026-12-10"),"ANNUAL_INPUT_PERIOD_IN_FUTURE")
        self.assertEqual(self.file(4946000000,"not-a-date"),"REVISION_INPUT_UNAVAILABLE")
        self.assertEqual(check_row(self.root,"2026-11-10",self.rev)[1],"REVISION_NOT_YET_EFFECTIVE")
