"""Persist a minimum one-hour interval between career-high collection attempts."""
import datetime as dt
import json
import os
import pathlib
import sys

ROOT=pathlib.Path(__file__).resolve().parents[1]
STATE=ROOT/'data/tennis-career-high-cadence.json'
PROFILE=ROOT/'dist/career-high.json'
INTERVAL_HOURS=1
INTERVAL=INTERVAL_HOURS*3600
UTC=dt.timezone.utc

def timestamp(value):
    if not isinstance(value,str):
        raise ValueError('Expected ISO timestamp')
    parsed=dt.datetime.fromisoformat(value.replace('Z','+00:00'))
    if parsed.tzinfo is None:
        raise ValueError('Timestamp lacks timezone')
    return parsed.astimezone(UTC)

def decision(state,profile,now):
    if state is not None:
        if not isinstance(state,dict) or type(state.get('intervalHours')) is not int or state.get('intervalHours') not in (12,INTERVAL_HOURS):
            raise ValueError('Invalid reservation state')
        # Migrate the previous 12-hour reservation without losing its actual attempt timestamp.
        last=timestamp(state['lastAttemptReservedAt'])
    else:
        # Migration: the existing collector saved its actual cycle start.
        queue=profile.get('profileRecoveryQueue',{})
        old=queue.get('plannedAt')
        last=timestamp(old) if old else None
    if last is not None and last>now:
        raise ValueError('Future reservation timestamp')
    next_at=last+dt.timedelta(seconds=INTERVAL) if last else now
    return now>=next_at,next_at

def reserve(now):
    profile=json.loads(PROFILE.read_text())
    state=json.loads(STATE.read_text()) if STATE.exists() else None
    due,next_at=decision(state,profile,now)
    if not due:
        print('CAREER_HIGH_SKIP nextEligibleAt='+next_at.isoformat())
        return 3
    data={'intervalHours':INTERVAL_HOURS,'lastAttemptReservedAt':now.isoformat(),
          'nextEligibleAt':(now+dt.timedelta(seconds=INTERVAL)).isoformat(),
          'scope':'career-high profile collector only; reservation is not a successful source observation'}
    temp=STATE.with_suffix('.tmp')
    temp.write_text(json.dumps(data,indent=2)+'\n')
    os.replace(temp,STATE)
    print('CAREER_HIGH_RESERVED '+json.dumps(data,sort_keys=True))
    return 0

def self_test():
    t=timestamp('2026-12-10T13:24:00Z')
    state={'intervalHours':12,'lastAttemptReservedAt':t.isoformat()}
    assert decision(state,{},t)==(False,t+dt.timedelta(hours=1))
    assert not decision(state,{},t+dt.timedelta(minutes=59,seconds=59))[0]
    assert decision(state,{},t+dt.timedelta(hours=1))[0]
    assert decision(state,{},t+dt.timedelta(days=2))[0]
    hourly={'intervalHours':1,'lastAttemptReservedAt':t.isoformat()}
    assert not decision(hourly,{},t+dt.timedelta(minutes=59,seconds=59))[0]
    assert decision(hourly,{},t+dt.timedelta(hours=1))[0]
    profile={'profileRecoveryQueue':{'plannedAt':t.isoformat()}}
    assert not decision(None,profile,t+dt.timedelta(minutes=59))[0]
    assert decision(None,profile,t+dt.timedelta(hours=1))[0]
    assert decision(None,{},t)[0]
    for bad in ({},{'intervalHours':2,'lastAttemptReservedAt':t.isoformat()},{'intervalHours':True,'lastAttemptReservedAt':t.isoformat()},{'intervalHours':1,'lastAttemptReservedAt':'invalid'},{'intervalHours':12,'lastAttemptReservedAt':(t+dt.timedelta(hours=1)).isoformat()}):
        try:decision(bad,{},t)
        except (ValueError,KeyError):pass
        else:raise AssertionError('Invalid state allowed collection')
    print('PASS hourly career-high gate, legacy 12-hour migration, exact boundary and fail-closed state')

if __name__=='__main__':
    if '--self-test' in sys.argv:self_test()
    elif '--reserve' in sys.argv:
        try:sys.exit(reserve(dt.datetime.now(UTC)))
        except (OSError,ValueError,KeyError,TypeError) as e:
            print('CAREER_HIGH_GATE_ERROR '+type(e).__name__)
            sys.exit(2)
    else:sys.exit(2)
