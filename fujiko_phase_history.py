"""Track observed phase onset without claiming unknown historical first ignition."""
import json
from pathlib import Path
import exchange_calendars as xc

def update(rows,asof,previous,full):
    cal=xc.get_calendar('XTKS')
    prior=str(cal.previous_session(cal.date_to_session(asof)).date())
    continuous=previous.get('asof')==prior and previous.get('coverage')=='FULL_ATTEMPT'
    old=previous.get('states',{}) if continuous else {}
    states={}
    for row in rows:
        code=row['code']; f=row.get('fujiko_inputs')
        if not f: continue
        phase=f.get('research_phase')
        p=old.get(code)
        state=dict(phase=phase,first_seen=asof if phase else None,confirmed_onset=False,age_sessions=None)
        if phase and p:
            if p.get('phase')==phase and p.get('first_seen'):
                state['first_seen']=p['first_seen']
                state['confirmed_onset']=bool(p.get('confirmed_onset'))
            elif p.get('phase')!=phase:
                state['confirmed_onset']=True
        if phase and state['confirmed_onset']:
            age=len(cal.sessions_in_range(state['first_seen'],asof))-1
            state['age_sessions']=age
        age=state['age_sessions']
        f['freshness']='UNKNOWN' if phase and age is None else (
            'FRESH' if age is not None and age<=(5 if phase=='ACE_PROXY' else 3) else
            'AGING' if age is not None and age<=10 else 'LATE' if age is not None else 'INACTIVE')
        f['phase_state']=state
        states[code]=state
    return dict(asof=asof,coverage='FULL_ATTEMPT' if full else 'PILOT',
                continuous=continuous,states=states)

def load(path):
    try: return json.loads(Path(path).read_text(encoding='utf-8'))
    except FileNotFoundError: return {}
