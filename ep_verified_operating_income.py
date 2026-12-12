"""Narrow, filed operating-income corrections for documented provider conflicts."""

# Exact JPY, consolidated annual period. October filing corroborates the
# earlier TDnet release. Use its own availability date conservatively.
_REVIEWED = {
    ("3193", "2026-07-31"): ("2026-10-27", 2_797_226_000, "S100Z9DH"),
}

def reviewed_operating_income(code, period, asof):
    record = _REVIEWED.get((code, period))
    if record is None or asof < record[0]:
        return None, None
    return record[1], record[2]
