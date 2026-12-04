"""Annual consolidated cash flow research; never certify unverified taxonomy/signs."""
from decimal import Decimal,InvalidOperation
from edinet_history_facts import TAGS
def assess(facts,context='CurrentYearDuration'):
    def unique(key):
        vals=set()
        for r in facts:
            if r.get('element') not in TAGS[key] or r.get('context')!=context or r.get('unit')!='JPY': continue
            try:
                v=Decimal(r['value'])
                if not v.is_finite(): return None
                vals.add(v)
            except (InvalidOperation,KeyError,TypeError): return None
        return float(next(iter(vals))) if len(vals)==1 else None
    ocf,icf,ppe,intangible,dividends=[unique(k) for k in ('cf','investing_cf','ppe_purchase','intangible_purchase','cash_dividends_paid')]
    combined=unique('noncurrent_purchase')
    # Do not sum an aggregate with component purchases or assume absent components are zero.
    capex=None
    if combined is not None and ppe is None and intangible is None and combined<=0:
        capex=-combined
    elif combined is None and ppe is not None and intangible is not None and ppe<=0 and intangible<=0:
        capex=-(ppe+intangible)
    fcf=ocf-capex if ocf is not None and capex is not None else None
    paid=-dividends if dividends is not None and dividends<0 else None
    return dict(capex_research=capex,fcf_research=fcf,dividends_paid_research=paid,fcf_payout_research=paid/fcf if paid is not None and fcf is not None and fcf>0 else None,noncurrent_purchase_raw=combined,operating_cf=ocf,investing_cf=icf,ppe_purchase_raw=ppe,intangible_purchase_raw=intangible,cash_dividends_paid_raw=dividends,
        operating_plus_investing_cf=ocf+icf if ocf is not None and icf is not None else None,
        free_cf=None,annual_cash_dividends=None,cashflow_verified=False,quality='ANNUAL_FACT_CANDIDATE')
