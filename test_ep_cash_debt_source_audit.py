import io,csv,zipfile,unittest
from ep_cash_debt_source_audit import extract,matches,classify_cash
class SourceTests(unittest.TestCase):
    def test_extract(self):
        f=io.StringIO();w=csv.writer(f,delimiter='\t')
        w.writerow(['要素ID','項目名','コンテキストID','連結・個別','ユニットID','値'])
        for ctx,scope,value in [('CurrentYearInstant','連結','100'),('Prior1YearInstant','連結','80'),('CurrentYearInstant','個別','500'),('CurrentYearInstant','連結','NaN')]:
            w.writerow(['jppfs_cor:CashAndDeposits','現金及び預金',ctx,scope,'JPY',value])
        b=io.BytesIO()
        with zipfile.ZipFile(b,'w') as z:z.writestr('XBRL_TO_CSV/example.csv',f.getvalue().encode('utf-16'))
        r=extract(b.getvalue())
        self.assertEqual(len(r),2)
        self.assertEqual(len(matches(r,100)),1)
    def test_provider(self):
        c=dict(within_1pct=False,reference=100)
        self.assertEqual(classify_cash(c,c,{'Cash And Cash Equivalents':100}),'same_provider_definition_disagreement')
        self.assertEqual(classify_cash(c,c,{'Cash And Cash Equivalents':120}),'provider_snapshot_changed')
        self.assertEqual(classify_cash(c,c,{}),'provider_field_unavailable')
