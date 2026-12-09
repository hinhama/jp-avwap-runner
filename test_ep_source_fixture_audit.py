import unittest
from ep_source_fixture_audit import check_pages, check_pdf, debt, forecast

FORECAST = """3.2027年3月期の連結業績予想
百万円
通期 82,000 10.0 8,900 22.1 9,000 21.0 6,100 18.5 288.60
"""
DEBT = """(単位：百万円)
2026年3月31日 2026年9月30日
流動負債
短期借入金 700 700
その他 100 200
固定負債
その他 123 456
"""

class SpotCheckTests(unittest.TestCase):
    def test_components_are_yen_and_missing_not_zero(self):
        self.assertEqual(debt(DEBT), {"short_borrowing": (700_000_000,700_000_000)})

    def test_scope_excludes_duplicate_lease_labels(self):
        page = DEBT.replace("その他 100 200","リース債務 1 2").replace("その他 123 456","リース債務 3 4")
        self.assertEqual(debt(page)["current_lease"], (1_000_000, 2_000_000))
        self.assertEqual(debt(page)["long_lease"], (3_000_000, 4_000_000))

    def test_duplicate_component_rejected(self):
        with self.assertRaisesRegex(ValueError, "duplicate"):
            debt(DEBT.replace("その他 100 200", "短期借入金 1 2"))

    def test_bad_date_unit_rejected(self):
        for page in [DEBT.replace("2026年9月30日","2025年9月30日"),
                     DEBT.replace("百万円","円")]:
            with self.assertRaises(ValueError):
                debt(page)

    def test_multiple_forecast_rows_rejected(self):
        with self.assertRaisesRegex(ValueError, "unique"):
            forecast(FORECAST + FORECAST.splitlines()[-1] + "\n")

    def test_pdf_drift_rejected(self):
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            check_pdf("3153", b"updated document")

    def test_good_rows_do_not_certify_formal_guards(self):
        row = check_pages("3153", (FORECAST,DEBT))
        self.assertFalse(row["debt_completeness_verified"])
        self.assertFalse(row["latest_forecast_revision_chain_verified"])
        self.assertIsNone(row["official_pass"])

    def test_nominal_values_changes_rejected(self):
        with self.assertRaisesRegex(ValueError, "do not match"):
            check_pages("3153", (FORECAST, DEBT.replace("700 700","700 701")))
