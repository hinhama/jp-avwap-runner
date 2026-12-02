import unittest,tempfile,json
from pathlib import Path
import pandas as pd
from financial_shared_input import build,FIELDS
from financial_shared_reader import load
class FinancialTests(unittest.TestCase):
    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); src=root/'src.csv'; summary=root/'summary.json'; out=root/'out'
            row={k:1 for k in FIELDS}
            row.update(code='1301',status='ok',price_date='2026-12-01',financial_date='2026-03-31')
            pd.DataFrame([row,dict(row,code='25935'),dict(row,code='130A')]).to_csv(src,index=False)
            summary.write_text(json.dumps(dict(issues=[],shards=20,asof=['2026-12-01'],attempted=3)))
            idx=build(src,summary,out)
            self.assertEqual(idx['source_universe'],3)
            self.assertEqual(idx['universe'],2)
            self.assertEqual(idx['excluded_codes'],['25935'])
            self.assertIn('130A',load(out,'2026-12-01'))
            self.assertIn('1301',load(out,'2026-12-01'))
            with self.assertRaises(ValueError): load(out,'2026-12-02')
            with open(out/'part-13.csv','a') as f: f.write('corrupted')
            with self.assertRaises(ValueError): load(out,'2026-12-01')
if __name__=='__main__': unittest.main()
