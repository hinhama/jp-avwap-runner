import unittest
from tdnet_dividend_cache_audit import index,compare
def row(code,value=None,status="candidate",sha="a"*64):
    return dict(code=code,disclosure_date="2026-12-25",source_url="https://example.invalid/"+code,pdf_sha256=sha,status=status,quality="CANDIDATE_ONLY",verified=False,total_dps_candidates=[dict(fiscal_year=2027,fiscal_month=3,forecast_total_dps=value,prior_total_dps=20)] if value is not None else [])
class Tests(unittest.TestCase):
    def test_exact_keys(self):
        old=index([row("1000",30),row("1001"),row("1002",10),row("1003",10)])
        new=index([row("1000",30),row("1001",25),row("1002",status="unavailable"),row("1003",10,sha="b"*64)])
        c=compare(old,new)["counts"]
        self.assertEqual(c["common_old_parsed_preserved"],1)
        self.assertEqual(c["common_old_parsed_lost_or_changed"],1)
        self.assertEqual(c["common_new_parsed"],1)
        self.assertEqual(c["removed_parsed"],1)
        self.assertEqual(c["added_parsed"],1)
    def test_duplicate_rejected(self):
        with self.assertRaises(ValueError): index([row("1000"),row("1000")])
