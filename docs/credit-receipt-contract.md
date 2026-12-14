# Morning credit receipt validation

The decision cutoff is 07:50 Asia/Tokyo on the JPX decision session. The
08:10 schedule and later runs are audits of that decision, not permission to
incorporate a release after the cutoff. No retroactive decision backfill.

V2 requires an offset-aware timestamp on the decision session at or before
07:50 and an evidence-available timestamp no later than that decision for
each component. S&P must use the official index close for the expected NYSE
session; the BOJ comparison must use the same 17:00 JST quote basis and
the fifth preceding Tokyo market session. Any calendar exceptions that
prevent exact expected-date coverage leave the gate closed. The independently
reviewed, decision-keyed ICE and Treasury session policy also requires the
exact ICE delivery month. The policy is intentionally empty pending primary
source and cutoff validation. Old receipts, unapproved sources, alternate
instruments and missing components cannot open the gate.

This is a consumer metadata check, not authentication of declared timestamps,
proof of licensing, or independent scoring. A trusted producer and auditable
before-cutoff capture/publication evidence must be verified before enabling
the reviewed policy. The macro probe remains research-only; fixtures do not
claim that a real feed is ready. Keep restricted data and credentials out of
the repository.
