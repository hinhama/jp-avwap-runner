"""Candidate-only evidence join. Never promote extracted text to verified ordinary dividends."""
import calendar,json,math,re
from pathlib import Path
from datetime import date,datetime

def load(tdnet_root,edinet_root):
    data={}; coverage={}; errors={}
    for key,root,index_name,data_name,count_key in (
        ('tdnet',tdnet_root,'index.json','by_code.json','attempted'),
        ('edinet',edinet_root,'dividend_index.json','dividend_by_code.json','indexed')):
        try:
            p=Path(root); idx=json.loads((p/index_name).read_text()); rows=json.loads((p/data_name).read_text())
            if idx.get('quality')!='CANDIDATE_ONLY' or idx.get('official_pass_count') is not None:
                raise ValueError('unexpected evidence quality')
            if not isinstance(rows,dict) or any(not re.fullmatch(r'[0-9A-Z]{4}',k) or not isinstance(v,list) for k,v in rows.items()):
                raise ValueError('invalid code index')
            if sum(map(len,rows.values()))!=idx.get(count_key): raise ValueError('count mismatch')
            data[key]=rows; coverage[key]=idx.get('coverage',idx.get('source_coverage'))
        except (OSError,ValueError,TypeError,KeyError) as e:
            data[key]={}; errors[key]=str(e)[:180]
    return data,coverage,errors

def assess(code,data,asof,close=None):
    end=date.fromisoformat(asof)
    td=[]; annual=[]; invalid=0
    for r in data.get('tdnet',{}).get(code,[]):
        try:
            day=date.fromisoformat(r['disclosure_date'])
            if day>end or r.get('code')!=code or not re.fullmatch('[0-9a-f]{64}',r['pdf_sha256']): continue
            if r.get('verified') is not False or r.get('quality')!='CANDIDATE_ONLY': raise ValueError()
            td.append(r)
        except (ValueError,KeyError,TypeError): invalid+=1
    for r in data.get('edinet',{}).get(code,[]):
        try:
            stamp=datetime.fromisoformat(r['submitted_jst'])
            period=date.fromisoformat(r['period_end'])
            if stamp.tzinfo is not None or period>stamp.date(): raise ValueError()
            if stamp.date()>end or not re.fullmatch('[0-9a-f]{64}',r['sha256']): continue
            if r.get('verified') is not False or r.get('quality')!='ANNUAL_CANDIDATE_ONLY': raise ValueError()
            annual.append(r)
        except (ValueError,KeyError,TypeError): invalid+=1
    # Most recent observed disclosure is not proof of latest company guidance.
    latest=max((r['disclosure_date'] for r in td),default=None)
    current=[r for r in td if r['disclosure_date']==latest]
    forecasts=set()
    for r in current:
        for p in r.get('total_dps_candidates') or []:
            try:
                y,m=int(p['fiscal_year']),int(p['fiscal_month'])
                fiscal=date(y,m,calendar.monthrange(y,m)[1])
                a,b=float(p['forecast_total_dps']),float(p['prior_total_dps'])
                if fiscal>=end and all(math.isfinite(v) and v>=0 for v in (a,b)): forecasts.add((fiscal.isoformat(),a,b))
            except (ValueError,KeyError,TypeError,OverflowError): continue
    selected=max(annual,key=lambda r:(r['period_end'],r['submitted_jst'],r['doc_id']),default=None)
    out=dict(quality='CANDIDATE_ONLY',official_pass=None,tdnet_documents=len(td),annual_documents=len(annual),
             latest_observed_tdnet=latest,forecast_conflict=len(forecasts)>1,invalid_records=invalid,
             policy_kinds=sorted({p['kind'] for r in td+annual for p in (r.get('policy_candidates') or []) if isinstance(p,dict) and isinstance(p.get('kind'),str)}),
             component_candidates=[dict(source=source,document=r.get('doc_id') or r.get('source_url'),source_date=r.get('submitted_jst') or r.get('disclosure_date'),**x) for source,records in (('TDNET',td),('EDINET',annual)) for r in records for x in (r.get('component_candidates') or []) if isinstance(x,dict) and x.get('verified') is False],
             missing=['verified_latest_ordinary_dps','verified_ordinary_yield_history','verified_cashflow','verified_current_policy'])
    if len(forecasts)==1:
        fiscal,a,b=next(iter(forecasts))
        out.update(fiscal_end_candidate=fiscal,forecast_total_dps_candidate=a,prior_total_dps_candidate=b)
        if isinstance(close,(float,int)) and math.isfinite(close) and close>0:
            out['forecast_total_yield_candidate']=a/close
    if selected:
        out['annual_candidate']={k:selected[k] for k in ('doc_id','sha256','period_end','submitted_jst','cashflow')}
    return out
