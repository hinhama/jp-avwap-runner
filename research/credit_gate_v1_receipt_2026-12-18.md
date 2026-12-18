# Credit gate v1: reviewed input and receipt verification (2026-12-18)

No changes to scores, forced C, trading limits, morning delivery, bottom-hunter rules or destinations.
The 7:50 JST daily notification remains the actual source reviewer and publisher.
The module is a pure validator; it cannot independently read a cited article or verify a reviewer claim.
Do not mark evidence as confirmed merely to pass validation.

## Policy review
- Use the latest actual Bank of Japan policy announcement, guidance, and available official Ministry of Finance FX intervention disclosures, with market reaction from dated reliable sources. A scheduled/anticipated rate change is not automatically an unexpected shock. Judge hawkishness separately according to the existing approved rule.
- A monthly/quarterly intervention release lag is not evidence of no intervention. Review contemporaneous FX, equity and other credible market reporting. If insufficient to determine policy or acute carry unwind, explicitly hold; do not infer normal or false from silence.
- The 2026-12-18 decision is dated evidence, not an input available at 07:50 that day. Recheck evidence during the next decision session.
- Record actual review timestamps and the basis for evidence availability at the 07:50 cutoff. Do not claim that a later acquisition occurred earlier. If publication/availability before cutoff is not verifiable, hold. No retrospective report or history backfill.
- Source review uses official BOJ and MOF URLs plus reliable market sources. Rationale fields document observed expectation vs outcome, guidance, reaction, and any uncertainty. The helper checks fields and URLs, not actual page contents.

## Formal decision
Call `credit_gate_v1_receipt.prepare(session, observed_at, market, review, history)`.
All timestamps are actual JST ISO8601 with +09:00. `session` is the current Japanese exchange session; `observed_at` is the actual execution observation timestamp, not a fabricated scheduled time.
The helper derives independent ICE Brent, SIFMA, XNYS, XTKS session dates through credit_macro_probe.py.
Pass market data with exactly four keys: brent, us10y, sp500, boj_usdjpy. Each item contains:
- confirmed: true only after actual instrument/observation dates/source review;
- definition: ICE_BRENT_SAME_CONTRACT_SETTLEMENT, TREASURY_PAR_10Y, SP500_PRICE_RETURN_CLOSE, or BOJ_USDJPY_17JST respectively;
- sources: real HTTPS URLs; reviewed_at: actual review time; available_by: actual verified availability timestamp, not a guess; availability_rationale: evidence of availability by cutoff;
- rows: ordered objects with date and value. Brent and Treasury have prior fifth session and latest session, SP500 exact 200 consecutive sessions, BOJ prior twentieth, prior fifth, latest. Brent also specifies same contract YYYY-MM. All comparison dates and prices must be verified; no forward filling.

review fields: decision_session, reviewed_at, available_by, availability_rationale, policy (normal/hawkish/unexpected), carry_unwind (boolean only if confirmed), reviewed_latest_official_news=true, reviewed_market_reaction=true, official_sources (BOJ and MOF), market_sources, policy_rationale, carry_rationale.

history: map of actual immutable official receipts for the prior four Japanese sessions (use calendar dates, not calendar-day subtraction). Only needed receipts may establish continuity. Incomplete or conflicting state => hold, not promotion. Complete raw C independently establishes C.
The output includes a receipt in the exact requested schema, an assessment and streak; publish only the receipt. The helper calls the approved assess and step functions. No bottom-hunter fields, personal assets, guarantee amount or holdings in the receipt.

## Publication
Fetch actual latest.json and date-specific history before writing. Only verified 404 means absent; access error means abort. Pass both to publication_plan(receipt, latest, existing_history). Newer latest, different same-day latest, or immutable history conflict block publication. If matching existing latest is confirmed, history creation can recover an interrupted same-day save only after re-verification of all inputs.
1. Save latest.json (create if absent, SHA-checked update if existing); re-read and verify exact receipt, decision_session, actual commit.
2. Only then create history/YYYY-MM-DD.json using the identical JSON bytes. Never overwrite. Re-read and compare with latest. If archive failure, report latest saved / history not saved; do not pretend success.
3. Re-check newest latest before any write; do not overwrite a later session. On conflicts, fail closed and report reason. No writes from diagnostic Actions or synthetic tests.

If code execution unavailable during scheduled notification, the task must apply the same checks explicitly rather than treating this code or diagnostics as evidence. Source and policy review are not automated independent verification; the GitHub Actions unit tests exercise synthetic cases only.
