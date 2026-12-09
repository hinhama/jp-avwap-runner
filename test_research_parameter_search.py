import unittest
from research_parameter_search import fit,metrics,prepare
class SearchTests(unittest.TestCase):
    def pair(self,code,day,good=True):
        r=dict(code=code,signal_date=day,limit=100,stop=95,target=110,entry_sessions=3,regime="B",relative_strength={"20":.1})
        b=[dict(date="2026-01-02",open=100,high=101,low=99,close=100),
           dict(date="2026-01-05",open=100,high=120 if good else 101,low=99 if good else 80,close=100)]
        return r,b
    def test_fit_only_train(self):
        train=[self.pair(str(i),"2025-12-01") for i in range(40)]
        test=[self.pair(str(i),"2026-01-01",False) for i in range(25)]
        a=fit(dict(train=train,test=test),(1.,2.,20,"all"))
        b=fit(dict(train=train,test=[self.pair(str(i),"2026-01-01") for i in range(25)]),(1.,2.,20,"all"))
        self.assertEqual(a["selected"]["params"],b["selected"]["params"])
        self.assertFalse(a["deploy"])
        self.assertEqual(a["status"],"TEST_OR_COST_STRESS_FAILED")
    def test_insufficient(self):
        self.assertIsNone(fit(dict(train=[],test=[]),(1.,2.,10,"all"))["selected"])
    def test_boundary(self):
        r=dict(signal_date="2025-12-31",entry_sessions=3)
        c,e=prepare([r],{},["2025-12-31","2026-01-02"],"2026-11-30")
        self.assertEqual(e["purged_boundary_or_tail"],1)
    def test_cost(self):
        x=[self.pair("1234","2026-01-01")]
        self.assertAlmostEqual(metrics(x,(1.,2.,20,"all"),20)["expectancy"]-metrics(x,(1.,2.,20,"all"),50)["expectancy"],.003)
if __name__=="__main__":unittest.main()
