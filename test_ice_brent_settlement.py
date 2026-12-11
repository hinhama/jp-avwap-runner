import unittest
from ice_brent_settlement import parse_export

D="2026-12-10"
M="2027-02"
HEADER="TRADE_DATE,LONG_NAME,COMMODITY,STRIP,CLOSE_PRICE,SETTLEMENT_PRICE\n"
ROW="20261210,Brent Crude Futures,B,20270201,91.31,99.42\n"
def input_csv(*rows,header=HEADER):
    return (header+"".join(rows)).encode()

class BrentTests(unittest.TestCase):
    def test_picks_settlement_not_close_or_other_month(self):
        r=parse_export(input_csv(ROW.replace("20270201","20270301"),ROW),D,M)
        self.assertEqual(r["settlement_usd_per_barrel"],"99.42")
        self.assertIsNone(r["credit_grade"])
        self.assertFalse(r["production_publish"])
    def test_missing_settlement_never_uses_close(self):
        with self.assertRaisesRegex(ValueError,"settlement"):
            parse_export(input_csv(ROW.replace("99.42","")),D,M)
    def test_wrong_date_and_duplicate_fail_closed(self):
        for rows in [(ROW.replace("20261210","20261209"),),(ROW,ROW)]:
            with self.assertRaisesRegex(ValueError,"no unique"):
                parse_export(input_csv(*rows),D,M)
    def test_spot_or_other_product_rejected(self):
        for row in [ROW.replace("Brent Crude Futures","Dated Brent Spot"),
                    ROW.replace(",B,",",X,")]:
            with self.assertRaisesRegex(ValueError,"no unique"):
                parse_export(input_csv(row),D,M)
    def test_options_export_is_rejected(self):
        with self.assertRaisesRegex(ValueError,"futures CSV"):
            parse_export(input_csv(ROW,header=HEADER.strip()+",PUT_CALL\n"),D,M)
