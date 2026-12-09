import unittest
import pandas as pd
from price_volume_diagnostics import features
from technical_market_diagnostics import classify
from two_week_diagnostics import operational as two_week_operational

class TechnicalTests(unittest.TestCase):
    def frame(self):
        ix=pd.bdate_range(end='2026-12-01',periods=260)
        c=pd.Series([100+i*.1 for i in range(len(ix))],index=ix)
        return pd.DataFrame(dict(Open=c,High=c+.5,Low=c-.5,Close=c,Volume=1000.0))
    def test_features(self):
        f=features(self.frame(),'2026-12-01')
        self.assertAlmostEqual(f['atr14'],1.0)
        self.assertTrue(f['ma25_rising'])
        self.assertTrue(classify(f)['trend_watch'])
        self.assertEqual(classify(f)['decision'],'diagnostic_only')
    def test_future(self):
        h=self.frame()
        expected=features(h,'2026-12-01')
        h.loc[pd.Timestamp('2026-12-02')]=[1000,1100,900,1000,99999]
        self.assertEqual(features(h,'2026-12-01'),expected)
    def test_stale(self):
        with self.assertRaises(ValueError): features(self.frame(),'2026-12-02')
    def test_bad_bar(self):
        h=self.frame(); h.iloc[-1,h.columns.get_loc('Low')]=999
        with self.assertRaises(ValueError): features(h,'2026-12-01')
    def test_breakout(self):
        h=self.frame();h.iloc[-1]=[130,132,129,131,2000]
        self.assertTrue(classify(features(h,'2026-12-01'))['breakout_watch'])
class TwoWeekOperationalTests(unittest.TestCase):
    def inputs(self):
        f=dict(status='ok',price_date='2026-12-01',operating_income=20,equity=80,assets=100,
               interest_debt=10,cash=20,nopat=15,capital=100)
        checks={k:True for k in ('return20_in_range','high52_gap_in_range','above_weekly30','above_ma25',
             'contraction','clv_at_least_point2','volume_ratio_in_range','breakout20')}
        t=dict(close=1000,atr14=20,turnover20=2e8,relative_volume=1.5,ma={'25':980},
               relative_strength={'20':.03},momentum={'rsi14':55},
               two_week_research=dict(research_watch=True,checks=checks,clv=.5,return20=.03,high52_gap=-.1),
               avwap=dict(values={'e':{'verified':True}},grade_diagnostics={'research_grade':'A'}))
        return f,t
    def test_two_week_pass(self):
        f,t=self.inputs()
        x=two_week_operational(f,t,'2026-12-01',True,'B')
        self.assertEqual((x['status'],x['grade'],x['timing']),('PASS','A+','REVIEW_CATALYST_AND_INTRADAY'))
        self.assertEqual(x['levels']['rr'],2)
        self.assertFalse(x['buy_permission'])
        self.assertEqual(two_week_operational(f,t,'2026-12-01',True,'C')['timing'],'DEFER_MARKET')
    def test_two_week_overheat_and_risk(self):
        f,t=self.inputs()
        t['momentum']['rsi14']=75
        self.assertEqual(two_week_operational(f,t,'2026-12-01',True,'B')['reason'],'overheat')
        t['momentum']['rsi14']=55
        t['atr14']=50
        self.assertEqual(two_week_operational(f,t,'2026-12-01',True,'B')['reason'],'risk_width')
    def test_two_week_missing(self):
        f,t=self.inputs()
        self.assertEqual(two_week_operational(f,t,'2026-12-02',True,'B')['status'],'NOT_EVALUABLE')
        self.assertEqual(two_week_operational(f,t,'2026-12-01',False,'B')['status'],'NOT_EVALUABLE')
        t['two_week_research']['checks']['contraction']=None
        self.assertEqual(two_week_operational(f,t,'2026-12-01',True,'B')['status'],'NOT_EVALUABLE')
if __name__=='__main__': unittest.main()
