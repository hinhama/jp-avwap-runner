import tempfile,unittest
from pathlib import Path
import pandas as pd
from shared_price_history import load
class SharedHistoryTests(unittest.TestCase):
    def test_session_and_duplicate(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'market-result-00'/'adjusted_history'
            p.mkdir(parents=True)
            h=pd.DataFrame({k:[100]*210 for k in ['Open','High','Low','Close','Volume']},index=pd.bdate_range(end='2026-12-02',periods=210))
            h.to_csv(p/'1301.csv.gz',index_label='Date')
            self.assertEqual(len(load(d,'1301','2026-12-02')),210)
            with self.assertRaises(ValueError): load(d,'1301','2026-12-03')
            q=Path(d)/'market-result-01'/'adjusted_history'
            q.mkdir(parents=True)
            h.to_csv(q/'1301.csv.gz',index_label='Date')
            with self.assertRaises(ValueError): load(d,'1301','2026-12-02')
