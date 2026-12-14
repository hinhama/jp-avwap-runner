"""Synthetic regression cases. No licensed values or production receipt."""
from datetime import datetime
import unittest
from unittest.mock import patch

from credit_risk_daily import credit_receipt

class HolidayReceipts(unittest.TestCase):
    def test_year_end_windows_match_each_market_not_just_recent_dates(self):
        # NYSE early close/holidays: https://www.nyse.com/trade/hours-calendars
        # ICE expiration is not daily settlement:
        # https://www.ice.com/products/219/brent-crude-futures/expiry
        cases = [
            ("2026-12-25", "2026-12-24", "2026-12-24", "2026-12-17"),
            ("2026-12-28", "2026-12-24", "2026-12-25", "2026-12-18"),
            ("2027-01-04", "2026-12-31", "2026-12-30", "2026-12-23"),
        ]
        for session, sp, jp, comparison in cases:
            with self.subTest(session=session):
                # Deliberately synthetic Treasury and ICE inputs. Their
                # independent calendar rules must not come from NYSE.
                ice = sp
                treasury = "2026-12-23" if sp == "2026-12-24" else "2026-12-30"
                month = "2027-03" if session == "2027-01-04" else "2027-02"
                available = session + "T07:45:00+09:00"
                audit = datetime.fromisoformat(session + "T08:10:00+09:00")
                def field(day, source, basis, **extra):
                    return dict(score=1, observation_date=day, source=source,
                                basis=basis, evidence_available_at=available, **extra)
                fields = {
                    "brent": field(ice, "ICE_FUTURES_EUROPE", "FINAL_SETTLEMENT", delivery_month=month),
                    "us10y": field(treasury, "US_TREASURY", "PAR_YIELD_10Y"),
                    "sp500": field(sp, "SP_DJI", "SP500_OFFICIAL_CLOSE"),
                    "boj_usdjpy": field(jp, "BANK_OF_JAPAN", "USDJPY_TOKYO_1700_MID",
                                        comparison_date=comparison, comparison_basis="USDJPY_TOKYO_1700_MID"),
                }
                receipt = dict(rule_version="CREDIT_GATE_V2_REPORTED", decision_session=session,
                               observed_at=session+"T07:50:00+09:00", grade="B", forced_c=False,
                               hysteresis_confirmed=True, total_score=4, components=fields)
                self.assertEqual(credit_receipt(receipt, audit)["status"], "UNKNOWN")
                with patch("credit_risk_daily.REVIEWED_SESSIONS", {session: dict(
                        ice_session=ice, treasury_session=treasury, ice_delivery_month=month)}):
                    self.assertEqual(credit_receipt(receipt, audit)["grade"], "B")
                    with patch.dict(fields["us10y"], observation_date=sp):
                        self.assertEqual(credit_receipt(receipt, audit)["reason"], "wrong_macro_session:us10y")
                    with patch.dict(fields["sp500"], observation_date=session):
                        self.assertEqual(credit_receipt(receipt, audit)["reason"], "wrong_macro_session:sp500")
                    with patch.dict(fields["brent"], basis="EXPIRY_CASH_SETTLEMENT"):
                        self.assertEqual(credit_receipt(receipt, audit)["reason"], "wrong_macro_source_or_basis:brent")
                    if session == "2027-01-04":
                        with patch.dict(fields["brent"], delivery_month="2027-02"):
                            self.assertEqual(credit_receipt(receipt, audit)["reason"], "wrong_brent_delivery_month")

if __name__ == "__main__":
    unittest.main()
