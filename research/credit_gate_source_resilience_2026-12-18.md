# 信用地合いゲート：公式データ取得の運用補強（2026-12-18 JST）

## S&P500
- [実装コミット](https://github.com/hinhama/jp-avwap-runner/commit/7ef6db9d662e7bf2ea15b2fd7fffe59c500db4ab)
- [CI](https://github.com/hinhama/jp-avwap-runner/actions/runs/50269808018)
- [2026-12-17 S&P DJI / FRED 証拠](../data/credit_research/2026-12-17-sp500.json)
- FRED CSV / FRED表の順で取得。通信障害又は不足時のみ、実際に公式FRED表から取得し独立XNYS暦に一致した対象セッション専用199終値の保存記録を照合。
- 日付・商品・取得記録時刻・199営業日連続・重複値・最終日のS&P DJI公式確定値を検査。別日ファイル、欠損、矛盾、未来の確認記録、不正な出典を拒否。過去の判定や代替商品の値は利用しない。
- 2026-12-17データは7:50の定時実行より後の確認記録（7:53 JST公式カード、18:18 JST GitHub記録）。朝時点に戻して判定・保存しない。
- 取得プローブは診断のみ。正式採点・昇格・JSON保存は従来の条件を全て満たした場合に限る。

## Brent 原本に関する確認
- ICE Futures Europe [End of Day Futures Report](https://www.ice.com/report/10) の実ページを確認した。レポートへの進入に利用条件への同意と人間認証が必要。条件はデータの第三者への伝達・再配布を許諾なく制限する旨を明記している。[公式CSV購読案内](https://www.ice.com/report-center/data-subscription) もある。
- 今回は同意、認証、購入、原本の取得・再配布を行わなかった。
- [12/17の同限月の報道照合記録](../data/credit_research/2026-12-17-brent.json) は取得済みの独立した調査資料であり、取引所原本としては扱わない。原本の利用許諾又はユーザーによる出典採用基準の明示確認がない限り、正式JSONへ保存しない。
- 日銀政策レビューは従来どおり公式発表と判定時刻を別途確認する。政策を後日の報道で遡及確定しない。

定時通知・判定条件・建玉上限・ヒステリシス・保存先は変更しない。
