# ICE Brent source boundary

The morning credit review needs the daily settlement of the declared nearby
ICE Futures Europe Brent Crude contract, not a delayed intraday quote, last
trade, spot price, expiry index or a date-less continuous contract. The public
ICE quotes page labels the displayed price `Last`. It does not verify
`SETTLEMENT_PRICE`. ICE provides futures end-of-day exports through its
data subscription. See the [data dictionary](https://www.ice.com/publicdocs/futures/ICE_Futures_Data_MFT_User_Guide.pdf#page=14)
and [Brent contract specifications](https://www.ice.com/products/219/Brent-Crude-Futures).

Given a legitimately obtained local ICE Europe futures EOD export and the
delivery month confirmed for that session:

```sh
python ice_brent_settlement.py /path/to/local-ice-eod.csv --trade-date 2026-12-10 --delivery-month 2027-02
```

The CLI only reports the selected value, source file hash and explicit
non-production status. Verify the export's origin and exact contract outside
the format validation. Keep licensed files and credentials out of GitHub.
The workflow runs synthetic tests only. No subscription, credentials or live
settlement feed have been connected. Absence is not a zero or prior-day value.
