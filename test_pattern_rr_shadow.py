import unittest
from datetime import datetime,date,timedelta
from pattern_rr_shadow import candidates,paired,group,JST
class Tests(unittest.TestCase):
    def test_capture_and_dedup(self):
        p=dict(pattern="double_bottom",anchor="2026-12-01",side="long",gap=.01,assessment={"levels":{"entry_proxy":100,"sl_proxy":95,"rr_at_least_2":True}})
        r=dict(code="1234",status="ok",patterns=[p])
        seen=set();a,n=candidates([r],"2026-12-08",datetime(2026,12,9,14,tzinfo=JST),"C",seen)
        self.assertEqual(n,{"PRICE_ONLY_RESEARCH":1})
        self.assertFalse(candidates([r],"2026-12-08",datetime(2026,12,9,14,tzinfo=JST),"C",seen)[0])
    def test_common_horizon(self):
        r=dict(signal_date="2026-12-09",limit=100,stop=95,entry_sessions=5,hold_sessions=20)
        bars=[dict(date=str(date(2026,12,10)+timedelta(days=i)),open=100,high=112,low=99,close=105) for i in range(25)]
        self.assertEqual(paired(r,bars[:24])["status"],"PENDING")
        z=paired(r,bars)
        self.assertEqual(z["variants"]["2"]["reason"],"target")
        self.assertEqual(z["variants"]["3"]["reason"],"time")
        report=group([dict(r,code="1234",regime="B",source_tier="PRICE_ONLY_RESEARCH",**z)])
        self.assertEqual(report["AB"]["paired_closed"],1)
        self.assertEqual(report["operational_AB"]["paired_closed"],0)
if __name__=="__main__":unittest.main()
