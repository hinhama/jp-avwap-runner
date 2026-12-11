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

## Production eligibility for the 07:50 JST briefing

- **Public ICE Report Center: not a source for production.** Its
  [terms, sections 2–4](https://www.ice.com/publicdocs/data/ICE_Report_Center_Click_Through_Agreement.pdf#page=2)
  describe displayed prices as unofficial and restrict reuse and disclosure.
  Do not scrape it for the gate, commit its rows to GitHub or accept its
  click-through merely to try to feed this system.
- **Regular MFT files:** the [subscription guide](https://www.ice.com/publicdocs/futures/ICE_Futures_Data_MFT_User_Guide.pdf#page=8)
  lists the first regular snapshot at 07:30 JST in December and the second,
  containing all final settlements, at 08:45 JST. Ordinary EOD reports are
  later still. Recheck time zone conversions across daylight-saving changes.
  The current 07:25 JST probe is earlier than the first snapshot.
  Do not rely on the first snapshot unless the exact contract has its final,
  not indicative, settlement in that publication before the briefing cutoff.
- **Licensed settlement feed:** the [ICE Futures Europe data catalog](https://developer.ice.com/fixed-income-data-services/catalog/ice-futures-europe)
  lists streaming and delayed settlement fields. This does not establish
  latency for this contract or usage rights. Before recommending a paid
  connection, confirm automated/internal use and permitted storage or sharing,
  then compare the first verified timestamp and any corrections against the
  07:50 JST cutoff over multiple trading sessions. Do not publish licensed
  source data to this repository unless the license explicitly permits it.

These checks are read-only and do not change the decision schedule. Late data
is research evidence only, not a reason to backfill a past decision. Continue
to withhold the production receipt when a required exact-session source or
any other decision evidence is missing.
