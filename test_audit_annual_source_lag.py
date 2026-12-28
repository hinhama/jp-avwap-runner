import unittest
from audit_annual_source_lag import select_metadata,classify
class Tests(unittest.TestCase):
    def test_exact_source(self):
        r=dict(docID="S100ZP41",edinetCode="E05072",secCode="47510",periodStart="2025-10-01",periodEnd="2026-09-30",submitDateTime="2026-12-18 15:32",docTypeCode="120",csvFlag="1",withdrawalStatus="0",disclosureStatus="0")
        obj=dict(metadata={"status":"200"},results=[r])
        self.assertEqual(select_metadata(obj,"4751","S100ZP41","2026-12-18","2026-09-30")["docID"],"S100ZP41")
        for k,v in (("secCode","47520"),("docTypeCode","130"),("withdrawalStatus","1"),("periodEnd","2025-09-30")):
            with self.assertRaises(ValueError): select_metadata({**obj,"results":[{**r,k:v}]},"4751","S100ZP41","2026-12-18","2026-09-30")
    def test_lag(self):
        old={"financial_date":"2025-09-30"};p="2026-09-30"
        self.assertEqual(classify(p,old,{"income":[p],"balance":[p]}),"PROVIDER_CURRENT_BUT_STORED_OLDER")
        self.assertEqual(classify(p,old,{"income":[p],"balance":["2025-09-30"]}),"PROVIDER_LATEST_PERIOD_MISSING")
        self.assertEqual(classify(p,old,{"income":[],"balance":[p]}),"PROVIDER_FRESH_CHECK_UNAVAILABLE")
