"""June filing cohort research. Not formal EP, Kabu-oji, or dividend passes."""
import argparse,json,math
from pathlib import Path
from datetime import datetime,date
from decimal import Decimal,InvalidOperation
from collections import Counter
from zoneinfo import ZoneInfo
import pandas as pd
import yfinance as yf
import exchange_calendars as xc
from edinet_history_facts import TAGS,DEBT
from ep_point_in_time import select_vintages
from dividend_cashflow_evidence import assess as cashflow
JST=ZoneInfo('Asia/Tokyo')

def fact(facts,tags,context):
    vals=set()
    for r in facts:
        if r.get('element') not in tags or r.get('context')!=context or r.get('unit')!='JPY':continue
        try:
            v=Decimal(r['value'])
            if not v.is_finite():return None
            vals.add(v)
        except (InvalidOperation,KeyError,TypeError):return None
    return float(next(iter(vals))) if len(vals)==1 else None

def factors(facts):
    def get(k,ctx):return fact(facts,TAGS[k],ctx)
    op=get('op','CurrentYearDuration');prior=get('op','Prior1YearDuration')
    cf=cashflow(facts)
    equity=get('equity','CurrentYearInstant')
    if equity is None:
        a,b=get('shareholders','CurrentYearInstant'),get('oci','CurrentYearInstant')
        if a is not None and b is not None:equity=a+b
    cash=get('cash','CurrentYearInstant')
    debt=[fact(facts,{k},'CurrentYearInstant') for k in sorted(DEBT)]
    known=[v for v in debt if v is not None]
    capital=equity+sum(known)-cash if equity is not None and cash is not None and known and min(known)>=0 else None
    return dict(op=op,prior_op=prior,operating_cf=cf['operating_cf'],fcf=cf['fcf_research'],dividends_paid=cf['dividends_paid_research'],
        operating_growth_proxy=(op-prior)/abs(prior) if op is not None and prior is not None and prior>0 else None,
        cash_conversion_proxy=cf['operating_cf']/op if op is not None and op>0 and cf['operating_cf'] is not None else None,
        fcf_dividend_coverage=cf['fcf_research']/cf['dividends_paid_research'] if cf['fcf_research'] is not None and cf['dividends_paid_research'] is not None else None,
        parent_equity_candidate=equity,disclosed_debt_component_count=len(known),partial_debt_capital_candidate=capital,
        partial_debt_ep_spread_proxy=.7*op/capital-.06 if op is not None and capital is not None and capital>0 else None,
        debt_complete_verified=False,official_ep=None,official_pass=None)

def cohort(rows,cutoff):
    candidates=[];rejected=0
    for row in rows:
        r=row.get('report',{})
        try:
            code=r['secCode']; pub=datetime.fromisoformat(r['submitDateTime'])
            period=date.fromisoformat(r['periodEnd'])
            if len(code)!=5 or code[-1]!='0' or not code[:4].isalnum() or pub.tzinfo is not None or period>pub.date():raise ValueError()
            if r.get('docTypeCode')!='120' or r.get('withdrawalStatus')!='0' or r.get('disclosureStatus')!='0' or row.get('status') not in ('facts_found','no_matching_facts'):raise ValueError()
            sha=row['sha256']
            if len(sha)!=64 or any(c not in '0123456789abcdef' for c in sha):raise ValueError()
            candidates.append(dict(code=code[:4],period_end=period.isoformat(),published_at=pub.replace(tzinfo=JST).isoformat(),document_id=r['docID'],sha256=sha,**factors(row.get('facts',[]))))
        except (KeyError,ValueError,TypeError):rejected+=1
    selected=select_vintages(candidates,cutoff)
    latest={}
    for r in selected:latest[r['code']]=r
    return list(latest.values()),rejected

def sample_rank(rows,key,limit):
    usable=sorted([r for r in rows if r[key] is not None and math.isfinite(r[key])],key=lambda r:(r[key],r['code']))
    n=len(usable)
    # Fixed non-overlapping quintiles, evenly spaced sample inside each group.
    out=[]
    for q in range(5):
        group=usable[q*n//5:(q+1)*n//5]
        k=min(limit,len(group))
        for i in range(k):
            out.append({**group[i*len(group)//k],'quintile':q+1,'factor':key})
    return out,n

def outcome(frame,entry,exits):
    h=frame.copy();ix=pd.DatetimeIndex(h.index)
    if ix.tz is not None:ix=ix.tz_convert('Asia/Tokyo').tz_localize(None)
    h.index=ix.normalize()
    if h.index.has_duplicates:raise ValueError('duplicate')
    if pd.Timestamp(entry) not in h.index:raise ValueError('entry missing')
    o=float(h.loc[entry,'Open'])
    if not math.isfinite(o) or o<=0 or h.loc[entry,'Volume']<=0:raise ValueError('entry invalid')
    out={}
    for label,day in exits.items():
        try:
            c=float(h.loc[day,'Close'])
            if not math.isfinite(c) or c<=0 or h.loc[day,'Volume']<=0:raise ValueError()
            out[label]=c/o-1-.002
        except (KeyError,ValueError,TypeError):out[label]=None
    return out

def main():
    p=argparse.ArgumentParser();p.add_argument('facts');p.add_argument('output');p.add_argument('--cutoff',default='2026-06-30T23:59:59+09:00');p.add_argument('--per-quintile',type=int,default=24);a=p.parse_args()
    rows,rejected=cohort(json.loads(Path(a.facts).read_text()),a.cutoff)
    if not rows or a.per_quintile<1:raise ValueError('empty cohort')
    keys=('operating_growth_proxy','cash_conversion_proxy','fcf_dividend_coverage','partial_debt_ep_spread_proxy')
    ranked={k:sample_rank(rows,k,a.per_quintile) for k in keys}
    codes=sorted({r['code'] for rs,n in ranked.values() for r in rs})
    cal=xc.get_calendar('XTKS');day=datetime.fromisoformat(a.cutoff).astimezone(JST).date()
    sessions=[str(x.date()) for x in cal.sessions_in_range(str(day+pd.Timedelta(days=1)),str(day+pd.Timedelta(days=150)))]
    entry=sessions[0];exits={'20':sessions[19],'60':sessions[59]}
    end=str(pd.Timestamp(exits['60']).date()+pd.Timedelta(days=1))
    perf={};errors={}
    for code in codes:
        try:
            h=yf.Ticker(code+'.T').history(start=entry,end=end,auto_adjust=True,timeout=20)
            perf[code]=outcome(h,entry,exits)
        except Exception as e:errors[code]=str(e)[:120]
    groups={};details=[]
    for key,(rs,n) in ranked.items():
        qout={}
        for q in range(1,6):
            g=[r for r in rs if r['quintile']==q]
            stats={}
            for period in exits:
                vals=[perf[r['code']][period] for r in g if r['code'] in perf and perf[r['code']][period] is not None]
                stats[period]=dict(usable=len(vals),mean=sum(vals)/len(vals) if vals else None,positive_rate=sum(v>0 for v in vals)/len(vals) if vals else None)
            qout[str(q)]=dict(sampled=len(g),horizons=stats)
        groups[key]=dict(eligible=n,quintiles=qout)
        details.extend({**r,'outcomes':perf.get(r['code'])} for r in rs)
    result=dict(quality='ANNUAL_FILING_COHORT_RESEARCH_ONLY',cutoff=a.cutoff,filings=len(rows),rejected=rejected,entry=entry,exits=exits,sampled_codes=len(codes),price_usable=len(perf),
        official_pass_count=None,groups=groups,errors=errors,details=details,
        limitations=['June filing cohort only, no full historical universe','comparative annual durations not independently verified','debt components incomplete; EP spread proxy is NOT official EP','vendor adjusted price returns and fixed 0.2% costs','single cohort, not independent validation'])
    Path(a.output).write_text(json.dumps(result,ensure_ascii=False,allow_nan=False,indent=2))
    print('Annual filing cohort',json.dumps({k:v for k,v in result.items() if k not in ('details','errors')},ensure_ascii=False))
    if not perf:raise ValueError('no price results')
if __name__=='__main__':main()
