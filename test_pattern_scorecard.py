import unittest
from pattern_scorecard import scorecard,levels,assess,WEIGHTS,operational,completed_levels
class PatternScoreTests(unittest.TestCase):
    def test_missing(self):
        s=scorecard({'rr':5})
        self.assertIsNone(s['grade'])
        self.assertEqual(s['upper_bound'],100)
    def test_full(self):
        self.assertEqual(scorecard(WEIGHTS)['grade'],'A')
    def test_bounds(self):
        with self.assertRaises(ValueError): scorecard({'rr':6})
    def test_long(self):
        p=dict(side='long',trigger=110,invalidation=100)
        l=levels(p,104,2)
        self.assertGreater(l['rr_proxy'],2)
        self.assertLess(l['sl_proxy'],100)
        self.assertFalse(assess(p,dict(close=104,atr14=2,atr_contraction=.7))['official_pass'])
    def test_short(self):
        l=levels(dict(side='short',trigger=100,invalidation=110),106,2)
        self.assertLess(l['tp1_proxy'],100)
        self.assertGreater(l['sl_proxy'],110)
    def test_invalid(self):
        self.assertIsNone(levels(dict(side='long',trigger=110,invalidation=100),111,2))
        self.assertIsNone(levels(dict(side='long'),104,2))
    def op_frame(self,close=1090,volume=.7,regime='B'):
        return dict(close=close,atr14=20,atr_contraction=.7,turnover20=2e8,relative_volume=volume,
                    ma={'25':1050,'75':1000},ma25_rising=True,relative_strength={'5':.1,'20':.1,'60':.1},
                    momentum={'divergence':{'long':{'rsi':True,'macd':True}}},
                    market={'hysteresis':{'research_grade':regime}},
                    avwap={'quality':'POSITION_ONLY','values':{'y':{'gap':.1},'s':{'gap':.05},'e':{'verified':True}},
                           'grade_diagnostics':{'research_grade':'A'}})
    def test_operational_p4(self):
        # Narrow approach to a 110 trigger with a tight but known structural floor.
        p=dict(side='long',trigger=1100,invalidation=1085,gap=1/110,geometry_research=25)
        x=operational(p,self.op_frame())
        self.assertEqual((x['status'],x['stage'],x['timing']),('PASS','P4','REVIEW_SMALL_ENTRY'))
        self.assertFalse(x['buy_permission'])
        self.assertEqual(operational(p,self.op_frame(regime='C'))['timing'],'DEFER_MARKET')
        self.assertEqual(operational(p,self.op_frame(),False)['status'],'NOT_EVALUABLE')
    def test_operational_p5(self):
        p=dict(side='long',trigger=1100,invalidation=950,recent_support=1080,geometry_research=25)
        x=operational(p,self.op_frame(close=1110,volume=1.8),True,True)
        self.assertEqual((x['status'],x['stage'],x['timing']),('PASS','P5','REVIEW_BREAKOUT_ADD'))
        self.assertGreaterEqual(x['levels']['rr_proxy'],2)
        self.assertEqual(operational(p,self.op_frame(close=1110,volume=.9),True,True)['status'],'WATCH')
        self.assertIsNone(completed_levels(p,1150,20))
    def test_operational_missing_core(self):
        p=dict(side='long',trigger=1100,invalidation=1085,gap=1/110,geometry_research=25)
        f=self.op_frame();f.pop('relative_strength')
        self.assertEqual(operational(p,f)['status'],'NOT_EVALUABLE')
if __name__=='__main__': unittest.main()
