import unittest
import pandas as pd
from annual_financial_replay import cohort,factors,sample_rank,outcome

def row(code,pub,op):
    return dict(report=dict(secCode=code+'0',submitDateTime=pub,periodEnd='2026-03-31',docTypeCode='120',withdrawalStatus='0',disclosureStatus='0',docID=code+pub),status='facts_found',sha256='a'*64,facts=[dict(element='jppfs_cor:OperatingIncome',context='CurrentYearDuration',unit='JPY',value=str(op)),dict(element='jppfs_cor:OperatingIncome',context='Prior1YearDuration',unit='JPY',value='100')])

class AnnualTests(unittest.TestCase):
    def test_cutoff(self):
        rows=[row('1301','2026-06-29T12:00:00',120),row('1301','2026-07-01T09:00:00',500)]
        r,rejected=cohort(rows,'2026-06-30T23:59:59+09:00')
        self.assertEqual(len(r),1)
        self.assertAlmostEqual(r[0]['operating_growth_proxy'],.2)
        self.assertIsNone(r[0]['official_ep'])
        self.assertIsNone(r[0]['partial_debt_ep_spread_proxy'])
    def test_conflicting_fact(self):
        r=row('1301','2026-06-29T12:00:00',120)
        r['facts'].append(dict(r['facts'][0],value='999'))
        self.assertIsNone(factors(r['facts'])['operating_growth_proxy'])
    def test_rank(self):
        rows=[dict(code=str(i),factor=i) for i in range(100)]
        r,n=sample_rank(rows,'factor',3)
        self.assertEqual(n,100)
        self.assertEqual(len(r),15)
        self.assertEqual(len({x['code'] for x in r}),15)
    def test_outcome(self):
        h=pd.DataFrame(dict(Open=[100,110],Close=[102,120],Volume=[100,100]),index=pd.to_datetime(['2026-07-01','2026-07-28']))
        r=outcome(h,'2026-07-01',{'20':'2026-07-28','60':'2026-09-28'})
        self.assertAlmostEqual(r['20'],.198)
        self.assertIsNone(r['60'])
