import unittest
from datetime import datetime
from ep_ttm_operating_bridge import bridge
def f(ctx,v):return dict(element='jppfs_cor:OperatingIncome',context=ctx,unit='JPY',value=str(v))
def sources():
    r=dict(secCode='13010',edinetCode='E00001',withdrawalStatus='0',disclosureStatus='0')
    a=dict(report=dict(r,docID='a',docTypeCode='120',periodStart='2025-04-01',periodEnd='2026-03-31',submitDateTime='2026-06-29T09:00:00'),sha256='a'*64,facts=[f('CurrentYearDuration',100)])
    h=dict(report=dict(r,docID='h',docTypeCode='160',periodStart='2026-04-01',periodEnd='2026-09-30',submitDateTime='2026-11-10T09:00:00'),sha256='b'*64,facts=[f('CurrentInterimDuration',60),f('Prior1InterimDuration',40)])
    return a,h
class BridgeTests(unittest.TestCase):
    def test_math(self):
        a,h=sources();r=bridge(a,h,datetime(2026,12,4))
        self.assertEqual(r['ttm_operating_income_candidate'],120)
        self.assertEqual(r['ttm_nopat_candidate'],84)
        self.assertIsNone(r['official_ttm_ep'])
    def test_future(self):
        a,h=sources()
        with self.assertRaisesRegex(ValueError,'future_filing'):bridge(a,h,datetime(2026,10,1))
    def test_period(self):
        a,h=sources();h['report']['periodStart']='2026-04-02'
        with self.assertRaisesRegex(ValueError,'nonconsecutive'):bridge(a,h,datetime(2026,12,4))
    def test_conflict(self):
        a,h=sources();h['facts'].append(f('Prior1InterimDuration',50))
        with self.assertRaisesRegex(ValueError,'ambiguous'):bridge(a,h,datetime(2026,12,4))
