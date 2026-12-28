"""Read-only five-sport retained-board audit. No provider calls or publication."""
import argparse
import datetime as dt
import json
import os
import runpy
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
SPORTS = ('football', 'basketball', 'volleyball', 'badminton')
TZ = ZoneInfo('Asia/Bangkok')

def age_minutes(value, now):
    try:
        stamp = dt.datetime.fromisoformat(value)
        if stamp.tzinfo is None or stamp > now:
            return None
        return round((now-stamp).total_seconds()/60, 2)
    except (ValueError, TypeError):
        return None

def live_summary(live):
    labels = [row.get('competition') for row in live['matches']]
    named = all(name and name != 'ยังไม่ระบุรายการ' for name in labels)
    return dict(provider=live['provider'], date=live['date'], checkedAt=live['checkedAt'],
                matches=len(labels), tournaments=len(set(labels)) if named else None,
                connectionStatus='partial', scope=live['scope'])


def audit(tennis, attempt, board, now, live=None, *, day_offset=0):
    today = now.astimezone(TZ).date()
    day = (today + dt.timedelta(days=day_offset)).isoformat()
    result = {}
    tday = tennis.get('dates', {}).get(day)
    # A successful check of today's archive gives no receipt for tomorrow.
    last = tennis.get('lastSuccessAt') if not day_offset else (tday or {}).get('checkedAt')
    age = age_minutes(last, now)
    state = 'missing' if tday is None else 'unknown' if age is None else 'stale' if age > 60 else 'recent_success_timestamp'
    result['tennis'] = dict(matches=(tday or {}).get('matches'), checkedAt=last, ageMinutes=age,
                            state=state, latestAttemptStatus=attempt.get('status') if not day_offset else None,
                            sourceVerified=(tennis.get('verifiedThrough') == day and age is not None and
                                            dt.datetime.fromisoformat(last).astimezone(TZ).date() == today),
                            basis='retained_tennis_success_timestamp_not_public_readback')
    if live and live.get('date') == day and live.get('provider') == 'LiveTennisAPI' and live.get('matches'):
        seen = age_minutes(live['checkedAt'], now)
        if seen is not None and (not tday or age is None or seen < age):
            result['tennis'] = dict(matches=live['matches'], checkedAt=live['checkedAt'],
                provider=live['provider'], ageMinutes=seen, connectionStatus='partial',
                state='stale' if seen > 60 else 'recent_check_partial_or_unverified',
                sourceVerified=dt.datetime.fromisoformat(live['checkedAt']).astimezone(TZ).date() == today,
                basis='validated_live_tennis_fixtures_partial')
    for sport in SPORTS:
        meta = board.get('sports', {}).get(sport, {})
        entry = meta.get('dates', {}).get(day)
        item = entry or {}
        checked = item.get('checkedAt')
        age = age_minutes(checked, now)
        status = item.get('connectionStatus')
        sources = [s for s in meta.get('sources', []) if s.get('date') == day and not s.get('retainedObservation')]
        counts = {k: sum(s.get('status') == k for s in sources) for k in ('ok','partial','failed','deferred')}
        if entry is None:
            state = 'missing'
        elif age is None:
            state = 'unknown'
        elif age > 60:
            state = 'stale'
        elif status != 'ok' or not counts['ok'] or counts['partial'] or counts['failed'] or counts['deferred']:
            state = 'recent_check_partial_or_unverified'
        else:
            state = 'recent_check_with_ok_source'
        result[sport] = dict(matches=item.get('matches'), checkedAt=checked, ageMinutes=age,
                             state=state, connectionStatus=status, datedSources=counts,
                             sourceVerified=(age is not None and dt.datetime.fromisoformat(checked).astimezone(TZ).date()==today
                                 and status in ('ok','partial') and any(s.get('status')=='ok' or
                                 s.get('status')=='partial' and any(type(s.get(k)) is int and s[k]>0 for k in ('matches','accepted'))
                                 for s in sources)),
                             basis='retained_daily_check_not_proof_of_fresh_matches')
    return dict(day=day, auditedAt=now.isoformat(), targetMinutes=60,
                scope='retained_indexes_only_not_live_provider_or_publication', sports=result)

def self_test():
    now = dt.datetime(2026,12,16,12,tzinfo=TZ)
    day = '2026-12-16'
    def stamp(minutes): return (now-dt.timedelta(minutes=minutes)).isoformat()
    tennis = {'dates':{day:{'matches':12}}, 'lastSuccessAt':stamp(30)}
    board = {'sports':{
        'football':{'dates':{day:{'matches':10,'checkedAt':stamp(60),'connectionStatus':'ok'}},'sources':[{'date':day,'status':'ok'}]},
        'basketball':{'dates':{day:{'matches':5,'checkedAt':stamp(61),'connectionStatus':'ok'}}},
        'volleyball':{'dates':{day:{'matches':2,'checkedAt':stamp(5),'connectionStatus':'partial'}}},
        'badminton':{'dates':{day:{'matches':0,'checkedAt':stamp(-1),'connectionStatus':'ok'}}}}}
    r = audit(tennis, {'status':'failed'}, board, now)['sports']
    assert r['tennis']['latestAttemptStatus']=='failed'
    assert r['tennis']['state']=='recent_success_timestamp'
    assert r['football']['state']=='recent_check_with_ok_source'
    assert r['basketball']['state']=='stale'
    assert r['volleyball']['state']=='recent_check_partial_or_unverified'
    assert r['badminton']['state']=='unknown' and r['badminton']['matches']==0
    assert audit({}, {}, {}, now)['sports']['football']['state']=='missing'
    assert age_minutes('2026-12-16T12:00:00',now) is None
    live = dict(date=day, provider='LiveTennisAPI', matches=6, checkedAt=stamp(10))
    assert audit(tennis, {}, {}, now, live)['sports']['tennis']['matches'] == 6
    assert audit(tennis, {}, {}, now, dict(live, checkedAt=stamp(40)))['sports']['tennis']['matches'] == 12
    assert audit({}, {}, {}, now, dict(live, checkedAt=stamp(-1)))['sports']['tennis']['state'] == 'missing'
    # A near-midnight observation belongs to the current Thai check date,
    # even when fixtures belong to the following year.
    now=dt.datetime.fromisoformat('2026-12-31T16:59:00+00:00')
    next_day='2027-01-01'
    tomorrow=dict(live,date=next_day,checkedAt=stamp(5))
    next_board={'sports':{'football':{'dates':{next_day:{'matches':3,'checkedAt':stamp(5),'connectionStatus':'partial'}},
                  'sources':[{'date':'2026-12-31','status':'ok'},
                             {'date':next_day,'status':'ok','retainedObservation':True},
                             {'date':next_day,'status':'deferred'}]}}}
    r=audit(tennis,{},next_board,now,tomorrow,day_offset=1)
    assert r['day']==next_day and r['sports']['tennis']['sourceVerified']
    assert r['sports']['football']['datedSources']['deferred']==1
    assert not r['sports']['football']['sourceVerified']
    assert audit(tennis,{},next_board,now,day_offset=1)['sports']['tennis']['state']=='missing'
    print('PASS: retained five-sport freshness audit')

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--self-test',action='store_true')
    args=parser.parse_args()
    if args.self_test:
        self_test()
        return
    def load(path): return json.loads((ROOT/path).read_text())
    now=dt.datetime.now(TZ)
    tennis=load('dist/daily/index.json')
    attempt=load('dist/daily/last-attempt.json')
    board=load('dist/sports-daily/index.json')
    validate=runpy.run_path(str(ROOT/'scripts/tennis-workers-sidecar.py'))['validate']
    def for_date(offset):
        day=(now.date()+dt.timedelta(days=offset)).isoformat()
        path=ROOT/'dist/live-tennis-daily/tennis'/(day+'.json.gz')
        live=live_summary(validate(path.read_bytes(),day)) if path.exists() else None
        return audit(tennis,attempt,board,now,live,day_offset=offset)
    report=for_date(0)
    report['tomorrow']=for_date(1)
    print(json.dumps(report,ensure_ascii=False))
    summary=os.environ.get('GITHUB_STEP_SUMMARY')
    if summary:
        with open(summary,'a',encoding='utf-8') as f:
            f.write('\n## Five-sport retained data audit (not live verification)\n\n')
            f.write('| Bangkok date | Sport | Stored matches | Age (min) | State | Deferred sources |\n|---|---|---:|---:|---|---:|\n')
            for data in (report,report['tomorrow']):
                for sport,row in data['sports'].items():
                    deferred=row.get('datedSources',{}).get('deferred','—')
                    matches=row['matches'] if row['matches'] is not None else '—'
                    age=row['ageMinutes'] if row['ageMinutes'] is not None else '—'
                    f.write(f"| {data['day']} | {sport} | {matches} | {age} | {row['state']} | {deferred} |\n")

if __name__=='__main__':
    main()
