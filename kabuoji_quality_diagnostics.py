"""Annual financial quality and overlap diagnostics, not Kabu-oji's proprietary score."""
import math

def assess(fin,tech,asof):
    result=dict(official_score=None,official_pass=False,business_location=None,
                decision='diagnostic_only',financial_research=None,technical_research=None)
    if not fin or fin.get('status')!='ok' or fin.get('price_date')!=asof:
        result['reason']='missing clean same-session financial evidence'
        return result
    try:
        n,cap,debt,cash,ep,prev,old=(float(fin[k]) for k in
            ('nopat','capital','interest_debt','cash','ep','ep_previous','ep_two_years_ago'))
        if not all(math.isfinite(x) for x in (n,cap,debt,cash,ep,prev,old)) or cap<=0 or min(debt,cash)<0:
            raise ValueError('invalid financial metrics')
        roic=n/cap
        checks=dict(roic_above_9pct=roic>=.09,positive_ep=ep>0,
                    ep_growth_three_years=ep>prev>old,
                    ep_positive_wacc8=n-.08*cap>0,
                    net_cash=cash>=debt)
        result['financial_research']=dict(roic=roic,checks=checks,passed=sum(checks.values()),
            total=len(checks),basis='annual fixed-tax EP proxy')
    except (KeyError,ValueError,TypeError) as e:
        result['reason']=str(e)
        return result
    f=tech.get('fujiko_inputs',{})
    av=tech.get('avwap',{}).get('grade_diagnostics',{})
    result['technical_research']=dict(stage2=f.get('stage2_proxy'),avwap=av.get('research_grade'),
        overheated=f.get('overheated'),freshness=f.get('freshness'))
    result['research_overlap']=bool(all(checks.values()) and f.get('research_phase') in ('K_PLUS_PROXY','ACE_PROXY')
        and f.get('freshness')=='FRESH' and not f.get('overheated',True)
        and av.get('research_grade') in ('A','A+'))
    result['missing_formal']=['business_location','formal_financial_score','formal_long_term_technical_score','mandatory_gates']
    return result
