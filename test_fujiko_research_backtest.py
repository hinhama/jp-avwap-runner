import unittest
from unittest.mock import patch
import pandas as pd
from fujiko_research_backtest import replay
class ReplayTests(unittest.TestCase):
    def test_phase_onset(self):
        ix=pd.bdate_range('2025-01-01',periods=285)
        h=pd.DataFrame(dict(Open=100.,High=101.,Low=99.,Close=100.,Volume=1000.),index=ix)
        days=[str(t.date()) for t in ix[256:260]]
        regimes=dict.fromkeys(days,'B')
        def f(past,day):
            return dict(research_phase=None if day==days[0] else 'ACE_PROXY',rsr_proxy=90,pg_a_proxy=False)
        with patch('fujiko_research_backtest.inputs',side_effect=f),patch('fujiko_research_backtest.rank_universe',return_value=1):
            rows,coverage,errors=replay({'1301':h},h,regimes,days[0],days[-1])
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['signal_date'],days[1])
        self.assertEqual(rows[0]['entry_date'],days[2])
        self.assertEqual(errors,0)
    def test_unknown_initial_phase(self):
        ix=pd.bdate_range('2025-01-01',periods=260)
        h=pd.DataFrame(dict(Open=100.,High=101.,Low=99.,Close=100.,Volume=1000.),index=ix)
        days=[str(t.date()) for t in ix[256:]]
        with patch('fujiko_research_backtest.inputs',return_value=dict(research_phase='ACE_PROXY')),patch('fujiko_research_backtest.rank_universe',return_value=1):
            rows,_,_=replay({'1301':h},h,dict.fromkeys(days,'B'),days[0],days[-1])
        self.assertEqual(rows,[])
