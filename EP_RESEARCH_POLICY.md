# EP research and validation policy

## References inspected
- Biddle et al. (1997), Does EVA beat earnings? https://doi.org/10.1016/S0165-4101(98)00010-X — earnings outperform EVA in relative information content tests; not proof of predictive trading advantage.
- Novy-Marx (2013), Gross profitability premium, https://www.nber.org/papers/w15940 — gross profits/assets and value complement each other.
- Expected profitability (2019), https://doi.org/10.1016/j.econlet.2019.108547 — expected profitability merits separate evaluation.
- Chou et al. (2023), Japan, https://doi.org/10.1016/j.pacfin.2023.102179 — value and operating profitability prevalent in Japanese equities.
- Damodaran, https://pages.stern.nyu.edu/adamodar/New_Home_Page/invfables/eva.htm — EVA measurement adjustments and market-value capital weights.
- JPX, https://www.jpx.co.jp/corporate/news/news-releases/1020/20261027-01.html — capital efficiency and market valuation policy; not trading evidence.

## Research protocol
Freeze current production thresholds; all new thresholds are experimental. Compare EP-only, conventional earnings/value, gross profitability/assets, operating profitability, and combined models on the identical point-in-time universe. Test annual and TTM separately; use forecast vintages only when publication dates are known. Compare fixed WACC against sourced industry and firm estimates; document risk-free rate, ERP, beta, debt cost, weights, tax and their dates. No missing debt as zero. Avoid survivorship, lookahead, post-publication revision and split biases. Include delistings, dividends, trading costs and liquidity where data supports them. Use chronological training/validation/test splits and report multiple-testing limitations, turnover, drawdown, excess total return versus TOPIX, sample count and coverage. Compare AVWAP/market timing separately. Do not promote new thresholds until out-of-sample evidence is available.

## Original-source reconciliation spot check

`ep-source-spot-check.yml` is an on-demand, read-only fixture check for 3153 and 4220. It re-downloads the issuer PDFs, checks SHA-256, and independently extracts the consolidated full-year forecast and the visible March/September borrowings (and leases, when itemized). The artifact lists the actual evidence gaps for the supplied formal receipt. Presence of the forecast row does not establish the complete revision chain; partial components or missing disclosure do not establish a consolidated debt total. Keep these results out of official passes. Use the workflow during existing maintenance rather than scheduling a second job.
