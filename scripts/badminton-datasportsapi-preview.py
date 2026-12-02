"""DataSportsAPI badminton shadow adapter; no production writes or API calls on import."""
import datetime as dt
import json
import pathlib
import runpy
from zoneinfo import ZoneInfo
from collections import Counter

BASE = 'https://api.datasportsapi.com/v2/fixtures'
PROVIDER = 'DataSportsAPI'
TZ = ZoneInfo('Asia/Bangkok')
S = runpy.run_path(str(pathlib.Path(__file__).with_name('badminton-sportsapi.py')))

def normalize(raw, day, checked):
    if not isinstance(raw, dict) or raw.get('stale') is True:
        raise ValueError('invalid_or_stale_fixture')
    # Both documented full fixture schemas use nested status, team, league,
    # score and UTC startTime. Reuse the conservative sporting validation,
    # never its source identity, credential, quota or network functions.
    row = S['normalize'](raw, day, checked)
    row['id'] = 'datasportsapi-badminton-' + str(raw['id'])
    row['provider'] = PROVIDER
    row['source'] = BASE + '/' + str(raw['id'])
    for proof in row.get('fieldEvidence', {}).values():
        proof.update(provider=PROVIDER, source=row['source'], sourceMatchId=row['id'])
    # Only complete regular series enter final game-level evidence.
    if row['status'] == 'completed' and not S['valid_games'](row):
        row['periodScores'] = [[], []]
    return row

def normalize_summary(raw, day, checked):
    # Summary has a string status and scalar scores, not full fixture proof.
    if not isinstance(raw, dict) or raw.get('status') not in (
            'notstarted', 'inprogress', 'finished', 'postponed', 'canceled'):
        raise ValueError('invalid_summary_status')
    state = raw['status']
    fixture = dict(raw, status={'type':state},
                   homeScore={'current':raw.get('homeScore')},
                   awayScore={'current':raw.get('awayScore')},
                   winner=None)
    row = normalize(fixture, day, checked)
    row['sourceDetail'] = 'summary'
    if state == 'finished':
        # No finish type or explicit winner is supplied in this endpoint.
        row['status'] = 'unconfirmed'
        row['winner'] = None
        row['statusDetail'] = 'summary_finished_unverified'
    return row

def preview(pages, day, checked, mode='full'):
    """Validate already received pages; summary never proves a final winner."""
    if mode not in ('full', 'summary'):
        raise ValueError('invalid_preview_mode')
    stamp = dt.datetime.fromisoformat(checked)
    if stamp.tzinfo is None:
        raise ValueError('missing_observation_timezone')
    accepted, disputed, seen = {}, set(), set()
    occurrences = Counter()
    duplicates = 0
    rejected = 0
    complete = False
    observed = 0
    for payload in pages:
        if complete:
            raise ValueError('extra_page_after_completion')
        if not isinstance(payload, dict) or not isinstance(payload.get('data'), list):
            raise ValueError('invalid_envelope')
        meta = payload.get('meta')
        cursor, complete = S['board_meta'](meta, day)
        if type(meta.get('count')) is not int or meta['count'] != len(payload['data']):
            raise ValueError('page_count_mismatch')
        if cursor and cursor in seen:
            raise ValueError('repeated_cursor')
        if cursor:
            seen.add(cursor)
        observed += len(payload['data'])
        for raw in payload['data']:
            try:
                row = (normalize_summary if mode == 'summary' else normalize)(raw, day, checked)
                ident = row['id']
                occurrences[ident] += 1
                if ident in disputed:
                    rejected += 1
                elif ident in accepted and accepted[ident] != row:
                    disputed.add(ident)
                    accepted.pop(ident)
                    duplicates -= occurrences[ident] - 2
                    rejected += occurrences[ident]
                elif ident in accepted:
                    duplicates += 1
                else:
                    accepted[ident] = row
            except (ValueError, TypeError, KeyError, AttributeError):
                rejected += 1
        if meta.get('complete') is not True:
            complete = False
            break
    rows = list(accepted.values())
    report = dict(provider=PROVIDER, date=day, checkedAt=checked,
                  mode=mode, received=observed, accepted=len(rows), rejected=rejected,
                  identicalDuplicates=duplicates,
                  conflictingIds=len(disputed), boardComplete=complete and not rejected,
                  statusCounts=dict(Counter(r['status'] for r in rows)),
                  populated={k:sum(bool(r.get(k)) for r in rows) for k in
                             ('country','round','gender','discipline')},
                  validFinalGames=sum(S['valid_games'](r) for r in rows),
                  publicationEnabled=False)
    return rows, report

def self_test():
    day='2026-12-02'
    checked=day+'T12:00:00+07:00'
    raw=dict(sport='badminton',id=41,startTime=day+'T02:00:00Z',
             home=dict(id=1,name='Synthetic A',kind='individual'),
             away=dict(id=2,name='Synthetic B',kind='individual'),
             league=dict(id=9,name='Synthetic Men Singles'),
             status=dict(type='finished',finish='regular'),winner='home',
             homeScore=dict(current=2,periods=dict(period1=21,period2=21)),
             awayScore=dict(current=0,periods=dict(period1=15,period2=17)))
    def page(items,cursor=None):
        return dict(data=items,meta=dict(date=day,sport='badminton',tz='Asia/Bangkok',
                    count=len(items),complete=True,nextCursor=cursor,hasNextPage=bool(cursor)))
    rows,r=preview([page([raw])],day,checked)
    assert r['boardComplete'] and r['validFinalGames']==1
    assert rows[0]['id']=='datasportsapi-badminton-41' and rows[0]['provider']==PROVIDER
    assert rows[0]['time']=='09:00' and rows[0]['prices']==[None,None]
    assert not r['publicationEnabled']
    rows,r=preview([page([raw],'next')],day,checked)
    assert not r['boardComplete'] and len(rows)==1
    rows,r=preview([page([raw],'next'),page([dict(raw,stale=True),dict(raw,startTime=day+'T03:00:00Z')])],day,checked)
    assert not rows and r['conflictingIds']==1 and r['rejected']==3
    rows,r=preview([page([raw,dict(raw,id=42,sport='football')])],day,checked)
    assert len(rows)==1 and r['rejected']==1 and not r['boardComplete']
    rows,r=preview([page([raw,raw,dict(raw,startTime=day+'T03:00:00Z')])],day,checked)
    assert not rows and r['rejected']==3 and r['identicalDuplicates']==0
    summary=dict(raw,status='finished',homeScore=2,awayScore=0)
    rows,r=preview([page([summary])],day,checked,mode='summary')
    assert len(rows)==1 and rows[0]['status']=='unconfirmed' and rows[0]['winner'] is None
    assert r['validFinalGames']==0 and rows[0]['periodScores']==[[],[]]
    rows,r=preview([page([dict(summary,status='notstarted',homeScore=None,awayScore=None)])],day,checked,mode='summary')
    assert rows[0]['status']=='scheduled'
    print('PASS: DataSportsAPI shadow adapter identity, local dates, partial pages, scores and quarantine')

if __name__=='__main__':
    self_test()
