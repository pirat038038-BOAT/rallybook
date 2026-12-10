"""Partition unknown badminton categories by row observation freshness and source health."""
import argparse
import collections
import datetime as dt
import json
import pathlib
import runpy

ROOT=pathlib.Path(__file__).resolve().parents[1]
Q=runpy.run_path(str(ROOT/'scripts/badminton-daily-column-check.py'))
BKK=Q['BKK']
PROVIDERS={'Scores24','Betapilive','AiScore','SportsAPI','Badminton API','BWF import'}
STATUSES={'ok','partial','failed','deferred','not_configured','unavailable'}

def stamp(value):
    try:
        t=dt.datetime.fromisoformat(value.replace('Z','+00:00'))
        return t if t.utcoffset() is not None else None
    except (ValueError,TypeError,AttributeError,OverflowError):return None

def audit(board,day,now):
    Q['audit'](board,None,day,now)
    attempted=stamp(board.get('attemptedAt'))
    if attempted is None or attempted>now:raise ValueError('invalid_board_attempt')
    health=collections.defaultdict(set)
    for p in board.get('sourceHealth',[]) or []:
        if not isinstance(p,dict) or p.get('date')!=day.isoformat() or p.get('provider') not in PROVIDERS:continue
        if p.get('scope','board')!='board':continue
        status=p.get('status')
        if status in STATUSES:health[p['provider']].add(status)
    groups=collections.defaultdict(collections.Counter)
    known=collections.Counter()
    partitions=collections.Counter()
    for row in board['matches']:
        provider=row.get('provider')
        if provider not in PROVIDERS:provider='other'
        if Q['Q']['game_category'](row)!='unknown':
            known[provider]+=1;continue
        statuses=health[provider]
        source=next(iter(statuses)) if len(statuses)==1 else 'ambiguous' if statuses else 'not_reported'
        observed=stamp(row.get('checkedAt'))
        if observed is None or observed>now or observed>attempted+dt.timedelta(minutes=10):
            freshness='invalid_or_missing_row_timestamp'
        elif attempted-observed>dt.timedelta(hours=2):freshness='older_than_two_hours'
        elif attempted-observed>dt.timedelta(hours=1):freshness='one_to_two_hours_old'
        else:freshness='within_one_hour_of_board_attempt'
        groups[provider][(source,freshness)]+=1
        partitions[(source,freshness)]+=1
    def table(counter):
        return [dict(sourceStatus=s,rowObservationAge=a,rows=n) for (s,a),n in sorted(counter.items())]
    unknown=sum(partitions.values())
    if unknown+sum(known.values())!=len(board['matches']):raise ValueError('denominator_mismatch')
    return dict(status='stored_category_freshness_audit',date=day.isoformat(),boardAttemptedAt=attempted.isoformat(),
        fixtureRows=len(board['matches']),knownCategoryRows=sum(known.values()),unknownCategoryRows=unknown,
        gapPartitions=table(partitions),providers=[dict(provider=p,knownRows=known[p],
            unknownRows=sum(groups[p].values()),gapPartitions=table(groups[p])) for p in sorted(set(groups)|set(known))],
        ageReference='stored_board_attempt_not_current_time',freshTimestampProvesCategory=False,
        sourceStatusProvesIndividualRowRefresh=False,requestsAttempted=0,actualCategoryWrites=0,publicationEnabled=False)

def self_test():
    day=dt.date(2026,12,10);now=dt.datetime(2026,12,10,13,tzinfo=BKK)
    row=dict(id='one',date=day.isoformat(),provider='Betapilive',aId='a',bId='b',a='Test Alpha',b='Test Beta',
        start='2026-12-10T20:00:00+07:00',gender=None,discipline='doubles',checkedAt='2026-12-10T09:00:00+07:00')
    board=dict(sport='badminton',date=day.isoformat(),attemptedAt=now.isoformat(),
        sourceHealth=[dict(provider='Betapilive',date=day.isoformat(),status='deferred')],
        matches=[row,dict(row,id='two',checkedAt=now.isoformat()),dict(row,id='three',checkedAt=None),
            dict(row,id='four',gender='mixed')])
    before=json.dumps(board,sort_keys=True)
    r=audit(board,day,now)
    assert r['unknownCategoryRows']==3 and r['knownCategoryRows']==1
    assert {p['rowObservationAge']:p['rows'] for p in r['gapPartitions']}=={
        'older_than_two_hours':1,'within_one_hour_of_board_attempt':1,'invalid_or_missing_row_timestamp':1}
    assert all(p['sourceStatus']=='deferred' for p in r['gapPartitions'])
    assert audit(dict(board,sourceHealth=[]),day,now)['gapPartitions'][0]['sourceStatus']=='not_reported'
    assert audit(dict(board,sourceHealth=board['sourceHealth']+[dict(provider='Betapilive',date=day.isoformat(),status='ok')]),day,now)['gapPartitions'][0]['sourceStatus']=='ambiguous'
    assert json.dumps(board,sort_keys=True)==before
    print('PASS: unknown-category freshness and exact-date provider status partitions, no writes')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--date',type=dt.date.fromisoformat,required=True)
    a=p.parse_args()
    board=Q['read'](ROOT/'dist/sports-daily/badminton'/(a.date.isoformat()+'.json.gz'))
    print(json.dumps(audit(board,a.date,dt.datetime.now(BKK)),sort_keys=True))

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:main()
