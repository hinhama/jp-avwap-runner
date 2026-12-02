"""Research AVWAP grade, requiring all three endpoints and reconstructed slopes."""
def grade_avwap(evidence):
    values=evidence.get('values',{})
    if evidence.get('quality')!='POSITION_ONLY' or not all(k in values for k in ('y','e','s')):
        return {'research_grade':None,'reason':'missing aligned endpoints'}
    if not all(values[k].get('quality')=='ENDPOINT_MATCH_RESEARCH' for k in ('y','e','s')):
        return {'research_grade':None,'reason':'missing reconstructed slopes'}
    above=sum(values[k]['gap']>0 for k in ('y','e','s'))
    rising=sum(values[k]['slope5']>0 for k in ('y','e','s'))
    falling=sum(values[k]['slope5']<0 for k in ('y','e','s'))
    near=any(abs(values[k]['gap'])<=.02 for k in ('y','e','s'))
    grade=None
    if above==3 and rising>=2: grade='A+'
    elif above==0 and falling>=2: grade='D'
    elif above>=2 and rising>=2: grade='A'
    elif above<=1 or falling>=2: grade='C'
    elif near: grade='B'
    return dict(research_grade=grade,official_grade=None,above_count=above,
                rising_count=rising,falling_count=falling,
                e_verified=values['e'].get('verified') is True,
                retest_long=any(values[k].get('retest_long') is True for k in ('e','s')),
                quality='RESEARCH_ONLY')
