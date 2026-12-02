import unittest
from tdnet_evidence import match,apply
class TDnetEvidenceTests(unittest.TestCase):
    def test_match(self):
        row=dict(code='1301',price_date='2026-12-01',e_anchor='2026-11-09')
        v={'1301':{**row,'event_grade':'E1_EVENT','official_time':'11:30'}}
        x=match(row,v,'2026-12-01')
        self.assertTrue(x['event_verified'])
        self.assertFalse(x['trade_eligible'])
        self.assertFalse(x['latest_release_verified'])
        e=apply({'values':{'e':{'verified':False}}},x)
        self.assertTrue(e['values']['e']['event_verified'])
        self.assertFalse(e['values']['e']['verified'])
        self.assertFalse(match({**row,'e_anchor':'2026-11-10'},v,'2026-12-01')['event_verified'])
        self.assertFalse(match(row,v,'2026-12-02')['event_verified'])
if __name__=='__main__': unittest.main()
