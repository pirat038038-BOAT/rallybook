"""Read-only audit of a stored daily badminton board and exact rank sidecar."""
import argparse
import collections
import datetime as dt
import gzip
import json
import pathlib
import runpy

ROOT=pathlib.Path(__file__).resolve().parents[1]
Q=runpy.run_path(str(ROOT/'scripts/badminton-data-quality.py'))
BKK=dt.timezone(dt.timedelta(hours=7))
FIELDS=('provider','aId','bId','start','gender','discipline')
MAX_SAFE=9007199254740991

def read(path):
    with gzip.open(path,'rb') as f:
        raw=f.read(32_000_001)
    if len(raw)>32_000_000:
        raise ValueError('archive_size_limit')
    return json.loads(raw)

def audit(board,sidecar,day,now):
    if now.tzinfo is None or type(day) is not dt.date:
        raise ValueError('invalid_audit_scope')
    date=day.isoformat()
    if not isinstance(board,dict) or board.get('sport')!='badminton' or board.get('date')!=date or not isinstance(board.get('matches'),list):
        raise ValueError('invalid_daily_board')
    ranks={}
    rank_status='missing'
    if sidecar is not None:
        if isinstance(sidecar,dict) and sidecar.get('sport')=='badminton' and sidecar.get('date')==date and isinstance(sidecar.get('matches'),dict):
            ranks=sidecar['matches']
            rank_status='observed'
        else:
            rank_status='invalid_scope'
    rows=[];seen=set()
    for raw in board['matches']:
        if not isinstance(raw,dict) or raw.get('date')!=date or not isinstance(raw.get('id'),str) or not raw['id'] or raw['id'] in seen:
            raise ValueError('invalid_or_duplicate_daily_row')
        seen.add(raw['id'])
        row=dict(raw,bwfRanks=[None,None])
        entry=ranks.get(row['id'])
        if isinstance(entry,dict) and not row.get('sourceConflicts') and not row.get('supplemental'):
            binding=entry.get('binding');pair=entry.get('ranks')
            if isinstance(binding,dict) and all(k in binding and k in row and binding[k]==row[k] for k in FIELDS) and isinstance(pair,list) and len(pair)==2:
                for i,r in enumerate(pair):
                    if not isinstance(r,dict) or type(r.get('rank')) is not int or not 1<=r['rank']<=MAX_SAFE or type(r.get('points')) is not int or not 0<=r['points']<=MAX_SAFE or not isinstance(r.get('source'),str) or not r['source'].startswith('https://'):
                        continue
                    try:published=dt.date.fromisoformat(r['publishedDate'])
                    except (KeyError,TypeError,ValueError):continue
                    if r['publishedDate']==published.isoformat() and published<=now.astimezone(BKK).date() and 1<=(day-published).days<=14:
                        row['bwfRanks'][i]=r
        rows.append(row)
    def columns(items):
        result=Q['column_gaps'](items,now.isoformat())
        category=next(c for c in result if c['column']=='category')
        category['missing']=sum(Q['game_category'](r)=='unknown' for r in items)
        for c in result:
            c['available']=c['eligible']-c['missing']
            c['coveragePct']=round(100*c['available']/c['eligible'],2) if c['eligible'] else None
        return result
    # Count all stored rows, including incomplete ones; provider groups are
    # disjoint. No names, IDs, prices or raw responses in the report.
    groups=collections.defaultdict(list)
    providers={'Scores24','Betapilive','AiScore','SportsAPI','Badminton API','BWF import'}
    for row in rows:
        p=row.get('provider')
        groups[p if isinstance(p,str) and p in providers else 'other'].append(row)
    attempted=Q['timestamp'](board.get('attemptedAt'))
    return dict(status='observed_board',date=date,checkedAt=now.isoformat(),
                boardAttemptedAt=attempted.isoformat() if attempted and attempted<=now else None,
                rows=len(rows),rankSidecar=rank_status,columns=columns(rows),
                providers=[dict(provider=p,rows=len(rs),columns=columns(rs)) for p,rs in sorted(groups.items())],
                scope='stored_daily_rows_not_browser_supplements_or_worldwide_coverage',
                worldwideCoveragePct=None,requestsAttempted=0)

def self_test():
    now=dt.datetime(2026,12,8,20,tzinfo=BKK)
    day=now.date()
    row=dict(id='one',date=day.isoformat(),provider='Scores24',source='https://example.invalid',
             a='Synthetic A',b='Synthetic B',aId='1',bId='2',start='2026-12-08T10:00:00+07:00',
             time='10:00',checkedAt='2026-12-08T12:00:00+07:00',gender='men',discipline='singles',
             competition='Synthetic Open',status='completed',winner=1,score=['2','0'],
             periodScores=[[21,21],[19,18]],prices=[None,None])
    rank=dict(rank=12,points=400,publishedDate='2026-12-01',source='https://bwf.sport/rankings')
    sidecar=dict(sport='badminton',date=day.isoformat(),matches={'one':dict(binding={k:row[k] for k in FIELDS},ranks=[rank,None])})
    second=dict(row,id='two',provider='Betapilive',gender='mixed',bwfRanks=[rank,rank],periodScores=[[],[]])
    board=dict(sport='badminton',date=day.isoformat(),matches=[row,second])
    before=json.dumps(board,sort_keys=True)
    report=audit(board,sidecar,day,now)
    c={x['column']:x for x in report['columns']}
    assert report['rows']==2 and c['rankA']['available']==1 and c['rankB']['available']==0
    assert c['rankPointsA']['available']==1 and c['category']['available']==1
    assert c['game1']['available']==1 and c['game3']['coveragePct'] is None
    assert sum(p['rows'] for p in report['providers'])==2
    assert len(c)==len(report['columns']) and json.dumps(board,sort_keys=True)==before
    assert 'Synthetic A' not in json.dumps(report)
    for invalid in (None,dict(sidecar,date='2026-12-07')):
        assert next(c for c in audit(board,invalid,day,now)['columns'] if c['column']=='rankA')['available']==0
    for invalid in (dict(board,matches=[row,row]),dict(board,matches=[dict(row,date='2026-12-07')])):
        try:audit(invalid,sidecar,day,now)
        except ValueError:pass
        else:raise AssertionError('invalid archive accepted')
    print('PASS: stored-board coverage, exact rank binding, category and game eligibility, provider partitions, no writes')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--date',type=dt.date.fromisoformat,default=dt.datetime.now(BKK).date())
    p.add_argument('--summary-only',action='store_true')
    a=p.parse_args()
    date=a.date.isoformat()
    path=ROOT/'dist/sports-daily/badminton'/(date+'.json.gz')
    rp=ROOT/'dist/sports-detail/badminton/ranks'/(date+'.json.gz')
    try:
        report=audit(read(path),read(rp) if rp.exists() else None,a.date,dt.datetime.now(BKK))
        if a.summary_only:report.pop('providers')
        print(json.dumps(report,ensure_ascii=False,sort_keys=True))
        return 0
    except (OSError,ValueError,TypeError,KeyError):
        print(json.dumps({'status':'archive_unavailable_or_invalid','date':date,'requestsAttempted':0}))
        return 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:sys.exit(main())
