"""Source-note split research. No silent rescaling of five-year reported DPS."""
import re,unicodedata
from decimal import Decimal,InvalidOperation,ROUND_HALF_UP
from datetime import date

EVENT=re.compile(r'(\d{4})年(\d{1,2})月(\d{1,2})日\s*(?:付で|を効力発生日として|をもって|に)\s*[,、]?\s*(?:普通株式)?(\d+(?:\.\d+)?)株(?:につき|当たり)\s*(\d+(?:\.\d+)?)株の割合で\s*株式(分割|併合)')
def events(notes,asof):
    end=date.fromisoformat(asof); found={}
    for note in notes:
        s=unicodedata.normalize('NFKC',note.get('text',''))
        for m in EVENT.finditer(s):
            try:
                y,mo,d=int(m[1]),int(m[2]),int(m[3])
                day=date(y,mo,d); before,after=Decimal(m[4]),Decimal(m[5])
                if before<=0 or after<=0 or day>end:continue
                ratio=after/before
                if (m[6]=='分割' and ratio<=1) or (m[6]=='併合' and ratio>=1):continue
                found.setdefault(day.isoformat(),set()).add(str(ratio.normalize()))
            except (ValueError,InvalidOperation):continue
    return [dict(date=k,ratio=float(Decimal(next(iter(v)))) if len(v)==1 else None,conflict=len(v)>1,verified=False) for k,v in sorted(found.items())]

def assess(record,asof):
    notes=record.get('share_basis_candidates') or []
    splits=events(notes,asof)
    out=dict(split_events=splits,share_basis_verified=False,ordinary_verified=False,adjusted_annual_candidate=None,quality='SHARE_BASIS_RESEARCH_ONLY')
    if not splits:return out
    if len(splits)!=1 or splits[0]['conflict']:return out
    period=date.fromisoformat(record['period_end'])
    current=next((x for x in record.get('reported_dps_history',[]) if x.get('fiscal_year_offset')==0),{})
    a,i=current.get('annual_dps'),current.get('interim_dps')
    if a is None or i is None or i<0 or a<i:return out
    if date.fromisoformat(splits[0]['date'])>period:return out
    # Explicit note must state both payment bases. Never infer from date alone.
    texts=[unicodedata.normalize('NFKC',x.get('text','')) for x in notes]
    mixed=any(re.search(r'中間配当(?:額|金)?は株式分割前',s) and re.search(r'期末配当(?:額|金)?は株式分割後',s) for s in texts)
    if not mixed:return out
    ratio=Decimal(str(splits[0]['ratio']))
    value=(Decimal(str(i))/ratio+Decimal(str(a))-Decimal(str(i))).quantize(Decimal('.01'),rounding=ROUND_HALF_UP)
    out.update(adjusted_annual_candidate=float(value),basis='EXPLICIT_MIXED_INTERIM_PRE_FINAL_POST',reported_annual=a,reported_interim=i)
    return out
