import unittest
from edinet_dividend_index import build
class IndexTests(unittest.TestCase):
    def row(self):
        return dict(report=dict(secCode='13010',docTypeCode='120',withdrawalStatus='0',disclosureStatus='0',docID='SAMPLE',submitDateTime='2026-06-20 15:00:00',periodEnd='2026-03-31'),sha256='a'*64,status='facts_found',facts=[],audit={'dividend_policy_candidates':[{'kind':'doe','verified':False}]})
    def test_index(self):
        r=self.row()
        data,s=build([r,r])
        self.assertEqual(s['indexed'],1)
        self.assertEqual(s['rejected'],1)
        self.assertEqual(s['policy_codes'],1)
        self.assertFalse(data['1301'][0]['verified'])
        self.assertIsNone(data['1301'][0]['cashflow']['free_cf'])
    def test_invalid(self):
        r=self.row(); r['report']['periodEnd']='2027-03-31'
        self.assertEqual(build([r])[1]['indexed'],0)
        r=self.row(); r['report']['secCode']='13011'
        self.assertEqual(build([r])[1]['indexed'],0)
