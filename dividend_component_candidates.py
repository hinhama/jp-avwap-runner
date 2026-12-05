"""Explicit dividend decomposition candidates; never infer annual or forecast scope."""
import re,unicodedata
from decimal import Decimal
AMOUNT=r'([0-9][0-9,]*(?:\.[0-9]+)?)\s*円(?:\s*([0-9]{1,2})\s*銭)?'
PREFIX=r'\s*\(?\s*(?:1株(?:当たり|につき)\s*)?'
def amount(m):
    return Decimal(m.group(1).replace(',',''))+Decimal(m.group(2) or 0)/100
def extract(text):
    s=unicodedata.normalize('NFKC',text or '')
    s=re.sub(r'\s+',' ',s)
    result=[]
    for sentence in re.split(r'[。！？]',s):
        if len(sentence)>1000 or re.search(r'株式分割|併合|分割前|分割後',sentence):continue
        ordinary=list(re.finditer(r'普通配当(?:金)?'+PREFIX+AMOUNT,sentence))
        special=list(re.finditer(r'(?:特別|記念)配当(?:金)?'+PREFIX+AMOUNT,sentence))
        if len(ordinary)!=1 or len(special)!=1:continue
        a,b=amount(ordinary[0]),amount(special[0])
        totals=[amount(m) for m in re.finditer(r'(?:合計|総額|1株当たり)\s*'+AMOUNT,sentence) if not any(x.start()<=m.start()<x.end() for x in ordinary+special)]
        if a<0 or b<=0 or a+b not in totals:continue
        annual=bool(re.search(r'年間配当|年間の配当|当事業年度の配当',sentence))
        installment=bool(re.search(r'期末|中間|第[123]四半期',sentence))
        scope='ambiguous' if annual and installment else 'annual_candidate' if annual else 'installment_candidate' if installment else 'unspecified'
        result.append(dict(ordinary_dps_candidate=float(a),special_dps_candidate=float(b),total_dps_candidate=float(a+b),scope=scope,forecast_verified=False,verified=False,text=sentence[:1000]))
    return result
