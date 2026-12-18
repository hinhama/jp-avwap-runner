# Credit gate / bottom-hunter research decision (2026-12-18 JST)

Research only. No change to production CREDIT_GATE_V1_REPORTED, formal publication,
hysteresis, scheduled notifications, or existing Y/E/S AVWAP. Proxy v1.1 grades
are not reconstructed v1.0. No personal assets or positions.

## Evidence

- [Combined exposure and funding comparison](https://github.com/hinhama/jp-avwap-runner/actions/runs/50178257041):
  on 2020+ proxy data, gate-plus-bottom underperformed gate alone in net return
  and drawdown; the 3% funding scenario is hypothetical.
- [12-stock swing experiment](https://github.com/hinhama/jp-avwap-runner/actions/runs/50183216436):
  no B plus same-day 5-score observations in the 2020+ evaluation period.
- [Recent-score experiment](https://github.com/hinhama/jp-avwap-runner/actions/runs/50183440967):
  only 2 C-to-B events with a prior-five-session maximum score >=5 in 2020+;
  average ten-session net return -0.0645%.
- [Original 12-stock AVWAP experiment](https://github.com/hinhama/jp-avwap-runner/actions/runs/50188688042):
  on C-to-B mornings in 2020+, reclaim selected 25 stock entries on 10 dates.
  Average net ten-session return +0.8162%, same-date matched excess +1.1980 pp.
- [55-stock cross-sectional replication](https://github.com/hinhama/jp-avwap-runner/actions/runs/50222734232):
  excludes original 12; 55/55 fetched, >=50 complete per date;
  72/72 development B dates and 55/55 evaluation B dates accepted.
  C-to-B primary result:

| Period | Eligible dates | Reclaim dates | Stock entries | Net 10-day | Matched whole-basket | Excess |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 2007–2019 | 48 | 41 | 304 | +0.0076% | -0.3114% | +0.3190 pp |
| 2020+ | 19 | 17 | 124 | -2.2944% | -0.4906% | -1.8038 pp |

2020+ approximate 60-calendar-day block resampling interval for excess
[-3.4737, -0.5122] percentage points, 13 blocks. Diagnostic only, not a
confirmatory statistical claim. Date-weighted win rate 29.41%, average
individual maximum adverse excursion -6.4707%. All-B reclaim excess +0.0234 pp.

## Decision

Do not promote daily swing AVWAP reclaim or the 2-of-3 stock reversal score as a
new required credit-resumption filter based on these results. The apparent
improvement in the original 12 names failed cross-sectional replication.
The seven-item bottom hunter remains experimental/reference only; do not
change the existing notification/production rule based on proxy research.

Limitations: current survivor baskets, overlapping market dates (not independent
out-of-time validation), approximate daily HLC3-volume AVWAP anchored at the
lowest low among 20 preceding sessions, price-only data, 20bp round-trip and
hypothetical 3% funding, ten-session fixed exit without stop/downgrade execution.
Formal v1.0 historical component scores and verified hysteresis remain needed.
Priority: recover exact original v1.0 scoring and verified history; do not keep
optimizing thresholds on this same historical sample.
