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


def published_run(root, asof):
    """Return only the receipt for the full index actually published on main."""
    root=Path(root)
    index=json.loads((root/'index.json').read_text())
    receipt_path=root/'published_run.json'
    if not receipt_path.exists():
        receipt_path=root/'latest_run.json'  # legacy full publication
    receipt=json.loads(receipt_path.read_text())
    run=str(receipt.get('run_id',''))
    if (index.get('asof')!=asof or index.get('coverage')!='FULL_ATTEMPT'
        or index.get('attempted')!=index.get('universe') or index.get('usable',0)<=0
        or receipt.get('collector')!='success' or receipt.get('publish')!='success'
        or receipt.get('summary')!=index or not run.isdecimal() or int(run)<=0):
        raise ValueError('matching full technical publication receipt unavailable')
    return run,index


def preserve_legacy_publication(root):
    """Keep an exact legacy full receipt before an execution receipt replaces it."""
    root=Path(root)
    target=root/'published_run.json'
    if target.exists() or not (root/'index.json').exists() or not (root/'latest_run.json').exists():
        return False
    index=json.loads((root/'index.json').read_text())
    try:
        published_run(root,index['asof'])
    except (KeyError,ValueError):
        # Never promote a missed, pilot, mismatched, or malformed receipt.
        return False
    target.write_bytes((root/'latest_run.json').read_bytes())
    return True


def load_published(root, full, asof, universe_codes):
    """Bind the full artifact to the published exact-session index and universe."""
    run,index=published_run(root,asof)
    full=Path(full)
    if json.loads((full/'index.json').read_text())!=index:
        raise ValueError('technical artifact does not match published index')
    market,rows=load(full,asof,len(universe_codes))
    if set(rows)!=set(universe_codes):
        raise ValueError('technical/dividend universe mismatch')
    if market.get('hysteresis',{}).get('asof')!=asof:
        raise ValueError('technical market regime date mismatch')
    return run,market,rows

def proxy_publication_pending(root, proxy, asof, universe, regime):
    """Validate proxy integrity first; valid older publication bindings are pending, not faults."""
    root=Path(root)
    receipt=json.loads((root/"dividend_diagnostics/published_run.json").read_text())
    index=json.loads((root/"dividend_diagnostics/index.json").read_text())
    tech_run,_=published_run(root/"technical_diagnostics",asof)
    return proxy_binding_pending(proxy,receipt,index,tech_run,asof,universe,regime)

def proxy_binding_pending(proxy, receipt, index, tech_run, asof, universe, regime):
    def run_number(value):
        value=str(value)
        if not value.isdecimal() or int(value)<=0:
            raise ValueError("invalid publication run ID")
        return int(value)
    if receipt.get("summary")!=index or receipt.get("collector")!="success" or receipt.get("publish")!="success":
        raise ValueError("dividend publication receipt mismatch")
    div_run=run_number(receipt.get("run_id"))
    tech_run=run_number(tech_run)
    counts=proxy.get("counts")
    candidates=proxy.get("candidates")
    if not (proxy.get("asof")==asof and proxy.get("rule_version")=="HIGH_DIVIDEND_PROXY_V1"
            and proxy.get("quality")=="FULL_UNIVERSE_CANDIDATE_PROXY"
            and proxy.get("universe")==universe==proxy.get("attempted")
            and proxy.get("official_pass_count") is None and proxy.get("buy_permission") is False
            and isinstance(counts,dict) and all(type(n) is int and n>=0 for n in counts.values())
            and sum(counts.values())==universe and isinstance(candidates,list)
            and len(candidates)==proxy.get("operational_pass_count")==counts.get("PASS",0)
            and len({r["code"] for r in candidates})==len(candidates)
            and all(isinstance(r["code"],str) and r["code"] and r.get("status")=="PASS"
                    and r.get("grade") in ("START_PROXY","STRONG_PROXY") for r in candidates)):
        raise ValueError("dividend operational snapshot corrupt")
    previous_div=run_number(proxy.get("dividend_source_run_id"))
    previous_tech=proxy.get("technical_run_id")
    if previous_tech is not None:
        previous_tech=run_number(previous_tech)
    if previous_div>div_run or (previous_tech is not None and previous_tech>tech_run):
        raise ValueError("dividend proxy refers to future publication")
    if previous_div<div_run or previous_tech is None or previous_tech<tech_run:
        return True
    if regime not in ("A","B","C") or proxy.get("regime")!=regime or proxy.get("market_overlay_source")!="MATCHING_FULL_TECHNICAL_PUBLICATION":
        raise ValueError("dividend proxy current binding inconsistent")
    return False
