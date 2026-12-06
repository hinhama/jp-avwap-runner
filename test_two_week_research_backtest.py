import unittest
from unittest.mock import patch
import pandas as pd
from two_week_research_backtest import replay
class ReplayTests(unittest.TestCase):
    def test_fresh_and_next_session(self):
        ix=pd.bdate_range('2025-01-01',periods=270)
        h=pd.DataFrame(dict(Open=100.,High=101.,Low=99.,Close=100.,Volume=1000.),index=ix)
        day=str(ix[251].date())
        with patch('two_week_research_backtest.assess',return_value={'research_watch':True}):
            rows=replay('1301',h,day,str(ix[-1].date()),regimes={day:'B'})
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['signal_date'],day)
        self.assertEqual(rows[0]['entry_date'],str(ix[252].date()))
        self.assertEqual(rows[0]['regime'],'B')
        self.assertEqual(rows[0]['reason'],'time')
    def test_no_signal(self):
        ix=pd.bdate_range('2025-01-01',periods=252)
        h=pd.DataFrame(dict(Open=100.,High=101.,Low=99.,Close=100.,Volume=1000.),index=ix)
        day=str(ix[-1].date())
        with patch('two_week_research_backtest.assess',return_value={'research_watch':False}):
            self.assertEqual(replay('1301',h,day,day),[])
