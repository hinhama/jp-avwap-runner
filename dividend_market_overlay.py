"""Research-only timing overlay; dividend fundamentals are never overridden."""
import json
from pathlib import Path
from collections import Counter

def load(root,asof,universe):
    root=Path(root)
    idx=json.loads((root/'index.json').read_text())
    rows=json.loads((root/'all.json').read_text())
    if idx.get('asof')!=asof or idx.get('coverage')!='FULL_ATTEMPT' or idx.get('universe')!=universe or idx.get('attempted')!=universe or len(rows)!=universe:
        raise ValueError('technical snapshot stale or incomplete')
    if len({r['code'] for r in rows})!=universe:
        raise ValueError('duplicate technical codes')
    if Counter(r.get('status') for r in rows).get('ok',0)!=idx.get('usable'):
        raise ValueError('technical status mismatch')
    return idx.get('market',{}),{r['code']:r for r in rows}

def assess(row,market,asof):
    row=row or {}
    m=market or {}
    regime=m.get('hysteresis',{})
    grade=regime.get('research_grade') if regime.get('asof')==asof else None
    a=row.get('avwap',{}).get('grade_diagnostics',{}) if row.get('status')=='ok' else {}
    av=a.get('research_grade')
    retest=a.get('retest_long') is True
    e_verified=a.get('e_verified') is True
    if grade not in ('A','B','C'):
        decision='HOLD_MISSING_REGIME'
    elif grade=='C':
        decision='DEFER_NEW_BUY_WEAK_MARKET'
    elif av not in ('A+','A','B','C','D'):
        decision='HOLD_MISSING_AVWAP'
    elif av in ('C','D'):
        decision='DEFER_NEW_BUY_WEAK_AVWAP'
    elif av=='B' or not retest or not e_verified:
        decision='WATCH_CONFIRMATION_REQUIRED'
    else:
        decision='PRIORITY_RESEARCH_ONLY'
    return dict(regime=grade,avwap_grade=av,retest_long=retest,e_verified=e_verified,
        timing_research=decision,allocation_multiplier=None,official_trade_permission=None)
