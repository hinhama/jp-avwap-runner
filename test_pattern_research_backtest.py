import unittest
from unittest.mock import patch
import pandas as pd
from pattern_research_backtest import replay

class ReplayTests(unittest.TestCase):
    def test_next_session_only(self):
        ix=pd.bdate_range('2025-01-01',periods=230)
        h=pd.DataFrame(dict(Open=104.,High=105.,Low=103.,Close=104.,Volume=1000.),index=ix)
        day=str(ix[204].date())
        h.iloc[205]=[104.,105.,103.,104.,1000.]
        h.iloc[206]=[105.,125.,104.,120.,1000.]
        p=dict(pattern='double_bottom',side='long',anchor='fixture',trigger=110.,invalidation=100.,gap=.01)
        with patch('pattern_research_backtest.detect',return_value=[p]):
            result=replay('1301',h,day,str(ix[-1].date()))
        self.assertEqual(len(result),1)
        self.assertEqual(result[0]['entry_date'],str(ix[205].date()))
        self.assertEqual(result[0]['exit_date'],str(ix[206].date()))
        self.assertEqual(result[0]['reason'],'target')
    def test_no_future_fill(self):
        ix=pd.bdate_range('2025-01-01',periods=205)
        h=pd.DataFrame(dict(Open=104.,High=105.,Low=103.,Close=104.,Volume=1000.),index=ix)
        day=str(ix[-1].date())
        p=dict(pattern='double_bottom',side='long',anchor='fixture',trigger=110.,invalidation=100.,gap=.01)
        with patch('pattern_research_backtest.detect',return_value=[p]):
            result=replay('1301',h,day,day)
        self.assertEqual(result[0]['status'],'pending')
    def test_signal_date_regime(self):
        ix=pd.bdate_range('2025-01-01',periods=230)
        h=pd.DataFrame(dict(Open=104.,High=105.,Low=103.,Close=104.,Volume=1000.),index=ix)
        day=str(ix[204].date())
        p=dict(pattern='double_bottom',side='long',anchor='fixture',trigger=110.,invalidation=100.,gap=.01)
        with patch('pattern_research_backtest.detect',return_value=[p]):
            r=replay('1301',h,day,str(ix[-1].date()),benchmark=h,regimes={day:'C',str(ix[205].date()):'A'})
        self.assertEqual(r[0]['regime'],'C')
        self.assertEqual(r[0]['relative_strength']['20'],0)
if __name__=='__main__': unittest.main()
