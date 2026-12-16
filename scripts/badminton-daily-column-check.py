"""Read-only audit of a stored daily badminton board and exact rank sidecar."""
import argparse
import collections
import datetime as dt
import gzip
import json
import pathlib
import runpy
from urllib.parse import urlsplit

ROOT=pathlib.Path(__file__).resolve().parents[1]
Q=runpy.run_path(str(ROOT/'scripts/badminton-data-quality.py'))
BKK=dt.timezone(dt.timedelta(hours=7))
FIELDS=('provider','aId','bId','start','gender','discipline')
MAX_SAFE=9007199254740991
CATEGORIES=('MS','WS','MD','WD','XD','unknown')
BWF_HOSTS={'bwfbadminton.com','www.bwfbadminton.com','system.bwfbadminton.com',
           'bwf.tournamentsoftware.com','extranet-api.bwf.sport','bwf.sport'}

def official_rank_source(value):
    if not isinstance(value,str) or value!=value.strip():return False
    try:
        u=urlsplit(value)
        return (u.scheme=='https' and u.hostname in BWF_HOSTS and
                u.username is None and u.password is None and
                u.port in (None,443) and not u.query and not u.fragment)
    except ValueError:return False

def target_metrics(eligible,available):
    if type(eligible) is not int or type(available) is not int or not 0<=available<=eligible:
        raise ValueError('invalid_column_counts')
    required=(9*eligible+9)//10
    return dict(targetPct=90,targetCount=required,
                additionalTo90=max(0,required-available),
                targetMet=available>=required if eligible else None)

def target_summary(columns):
    measured=[c for c in columns if c['targetMet'] is not None]
    below=sorted((c for c in measured if not c['targetMet']),
                 key=lambda c:(-c['additionalTo90'],c['coveragePct'],c['column']))
    return dict(targetPct=90,measuredColumns=len(measured),
                passedColumns=len(measured)-len(below),belowTargetColumns=len(below),
                notApplicableColumns=len(columns)-len(measured),
                allMeasuredColumnsMet=not below if measured else None,
                additionalCellsTo90=sum(c['additionalTo90'] for c in below),
                recoveryPriorities=[dict(column=c['column'],additionalTo90=c['additionalTo90'],
                    eligible=c['eligible'],available=c['available'],sources=c['sources']) for c in below])


def read(path):
    with gzip.open(path,'rb') as f:
        raw=f.read(32_000_001)
    if len(raw)>32_000_000:
        raise ValueError('archive_size_limit')
    return json.loads(raw)

def dated_board_health(board,day,now,max_age_minutes=90):
    if type(max_age_minutes) is not int or not 1<=max_age_minutes<=90:raise ValueError('invalid_source_age_limit')
    # A successful archive write is not evidence of a successful source read.
    # Only dated fixture boards with an explicit original observation count.
    providers={'Scores24','Betapilive','SportsAPI'}
    reports=board.get('sourceHealth')
    fresh=set();stale=set();unverified=set();latest={}
    for r in reports if isinstance(reports,list) else []:
        if not isinstance(r,dict) or r.get('provider') not in providers or r.get('date')!=day.isoformat() or r.get('scope','board')!='board':continue
        p=r['provider'];count=r.get('matches')
        if r.get('retainedObservation') or r.get('status') not in ('ok','partial') or type(count) is not int or count<0 or (r['status']=='partial' and count==0):
            unverified.add(p);continue
        stamp=Q['timestamp'](r.get('checkedAt'))
        if not stamp or stamp>now:unverified.add(p);continue
        latest[p]=max(latest.get(p,stamp),stamp)
        if now-stamp<=dt.timedelta(minutes=max_age_minutes):fresh.add(p)
        else:stale.add(p)
    return dict(status='fresh_dated_board' if fresh else 'no_verified_fresh_dated_board',
        freshProviders=sorted(fresh),staleProviders=sorted(stale-fresh),unverifiedProviders=sorted(unverified-fresh-stale),
        maxAgeMinutes=max_age_minutes,providerObservationAgeSeconds={p:int((now-t).total_seconds()) for p,t in sorted(latest.items())},
        worldwideScheduleConfirmed=False)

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
    reason_counts=collections.Counter()
    provider_reasons=collections.defaultdict(collections.Counter)
    providers={'Scores24','Betapilive','AiScore','SportsAPI','Badminton API','BWF import'}
    def primary(row):
        p=row.get('provider')
        return p if isinstance(p,str) and p in providers else 'other'
    def rank_reason(q):
        if q is None:return 'rank_missing'
        if not isinstance(q,dict):return 'invalid_rank_record'
        if type(q.get('rank')) is not int or not 1<=q['rank']<=MAX_SAFE:return 'invalid_rank'
        if type(q.get('points')) is not int or not 0<=q['points']<=MAX_SAFE:return 'invalid_points'
        if not official_rank_source(q.get('source')):return 'invalid_source'
        try:published=dt.date.fromisoformat(q['publishedDate'])
        except (KeyError,TypeError,ValueError):return 'invalid_publication_date'
        if q['publishedDate']!=published.isoformat():return 'invalid_publication_date'
        if published>now.astimezone(BKK).date():return 'future_publication'
        if published>=day:return 'not_before_match_date'
        if (day-published).days>14:return 'stale_publication'
        return 'available'
    for raw in board['matches']:
        if not isinstance(raw,dict) or raw.get('date')!=date or not isinstance(raw.get('id'),str) or not raw['id'] or raw['id'] in seen:
            raise ValueError('invalid_or_duplicate_daily_row')
        seen.add(raw['id'])
        row=dict(raw,bwfRanks=[None,None])
        entry=ranks.get(row['id'])
        pair=[None,None]
        if row.get('sourceConflicts'):reason='fixture_conflict'
        elif row.get('supplemental'):reason='supplemental_fixture'
        elif rank_status!='observed':reason='sidecar_'+rank_status
        elif row['id'] not in ranks:reason='entry_missing'
        elif not isinstance(entry,dict):reason='invalid_entry'
        elif not all(k in row for k in FIELDS) or entry.get('binding')!={k:row[k] for k in FIELDS}:reason='binding_mismatch'
        elif not isinstance(entry.get('ranks'),list) or len(entry['ranks'])!=2:reason='invalid_pair'
        else:
            reason=None
            pair=entry['ranks']
        for i,q in enumerate(pair):
            cause=reason or rank_reason(q)
            if cause=='available':row['bwfRanks'][i]=q
            side='A' if i==0 else 'B'
            reason_counts[(side,cause)]+=1
            provider_reasons[primary(row)][(side,cause)]+=1
        rows.append(row)
    def reasons(counts):
        return {side:{cause:n for (s,cause),n in sorted(counts.items()) if s==side} for side in ('A','B')}
    def columns(items):
        result=Q['column_gaps'](items,now.isoformat())
        category=next(c for c in result if c['column']=='category')
        category['missing']=sum(Q['game_category'](r)=='unknown' for r in items)
        for c in result:
            c['available']=c['eligible']-c['missing']
            c['coveragePct']=round(100*c['available']/c['eligible'],2) if c['eligible'] else None
            c.update(target_metrics(c['eligible'],c['available']))
        return result
    # Count all stored rows, including incomplete ones; provider groups are
    # disjoint. No names, IDs, prices or raw responses in the report.
    groups=collections.defaultdict(list)
    for row in rows:
        groups[primary(row)].append(row)
    # Use disjoint task families to avoid counting rank + points, or
    # game cells + complete game series, as independent missing matches.
    tasks={
        'fixture':('date','verifiedKickoff','competition','country','category','participantA','participantB','status'),
        'tournament':('tournamentCalendarId','hostCountryCode','hostCity','tournamentLevel','tournamentSeries','venue','prizeMoneyWithCurrency'),
        'round':('round',),
        'ranking':('rankA','rankB','rankPointsA','rankPointsB'),
        'results':('score','winner','gameScores','game1','game2','game3'),
        'prices':('priceA','priceB','freshVerifiedWinner'),
    }
    def task_gaps(items):
        counts={k:dict(rowsAffected=0,missingCells=0,eligibleCells=0) for k in tasks}
        for row in items:
            one={c['column']:c for c in columns([row])}
            for group,fields in tasks.items():
                missing=sum(one[field]['missing'] for field in fields)
                item=counts[group]
                item['rowsAffected']+=int(missing>0)
                item['missingCells']+=missing
                item['eligibleCells']+=sum(one[field]['eligible'] for field in fields)
        return counts
    def breakdown(items):
        cols=columns(items)
        return dict(rows=len(items),columns=cols,targetSummary=target_summary(cols),
                    taskGapCounts=task_gaps(items))
    category_rows=collections.defaultdict(list)
    for row in rows:category_rows[Q['game_category'](row)].append(row)
    overall=columns(rows)
    attempted=Q['timestamp'](board.get('attemptedAt'))
    return dict(status='observed_board',date=date,checkedAt=now.isoformat(),
                boardAttemptedAt=attempted.isoformat() if attempted and attempted<=now else None,
                datedBoardHealth=dated_board_health(board,day,now),
                taskGapCounts=task_gaps(rows),
                rows=len(rows),rankSidecar=rank_status,rankGapReasons=reasons(reason_counts),columns=overall,
                targetSummary=target_summary(overall),
                categories=[dict(category=k,**breakdown(category_rows[k])) for k in CATEGORIES],
                providers=[dict(provider=p,rankGapReasons=reasons(provider_reasons[p]),**breakdown(rs)) for p,rs in sorted(groups.items())],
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
    assert c['rankA']['targetCount']==2 and c['rankA']['additionalTo90']==1 and c['rankA']['targetMet'] is False
    assert c['game3']['targetMet'] is None and c['game3']['additionalTo90']==0
    assert target_metrics(10,9)['targetMet'] is True
    assert target_metrics(11,9)['additionalTo90']==1
    assert target_metrics(10001,9000)['targetMet'] is False
    assert target_metrics(0,0)['targetMet'] is None
    assert report['targetSummary']['allMeasuredColumnsMet'] is False
    assert report['targetSummary']['additionalCellsTo90']==sum(x['additionalTo90'] for x in c.values())
    categories={x['category']:x for x in report['categories']}
    assert categories['MS']['rows']==1 and categories['unknown']['rows']==1
    assert categories['WD']['targetSummary']['allMeasuredColumnsMet'] is None
    for field,col in c.items():
        assert sum(next(x for x in group['columns'] if x['column']==field)['eligible'] for group in categories.values())==col['eligible']
        assert sum(next(x for x in group['columns'] if x['column']==field)['available'] for group in categories.values())==col['available']
    assert audit(dict(board,matches=[]),None,day,now)['targetSummary']['allMeasuredColumnsMet'] is None
    assert sum(p['rows'] for p in report['providers'])==2
    assert report['taskGapCounts']['ranking']==dict(rowsAffected=2,missingCells=6,eligibleCells=8)
    assert report['taskGapCounts']['prices']==dict(rowsAffected=0,missingCells=0,eligibleCells=0)
    for group,counts in report['taskGapCounts'].items():
        assert counts['rowsAffected']<=report['rows']
        for field,n in counts.items():
            assert sum(p['taskGapCounts'][group][field] for p in report['providers'])==n
    assert audit(dict(board,matches=[]),None,day,now)['taskGapCounts']['ranking']['rowsAffected']==0
    assert len(c)==len(report['columns']) and json.dumps(board,sort_keys=True)==before
    assert 'Synthetic A' not in json.dumps(report)
    assert report['rankGapReasons']=={'A':{'available':1,'entry_missing':1},'B':{'entry_missing':1,'rank_missing':1}}
    assert report['providers'][0]['rankGapReasons']['A']=={'entry_missing':1}
    for side in ('A','B'):
        assert sum(report['rankGapReasons'][side].values())==report['rows']
        assert report['rankGapReasons'][side].get('available',0)==c['rank'+side]['available']
    for changed,expected in (
        (dict(rank,publishedDate='2026-11-20'),'stale_publication'),
        (dict(rank,publishedDate='2026-12-08'),'not_before_match_date'),
        (dict(rank,publishedDate='2026-12-09'),'future_publication'),
        (dict(rank,points=-1),'invalid_points'),
        (dict(rank,source='http://example.invalid'),'invalid_source'),
        (dict(rank,source='https://example.invalid'),'invalid_source'),
        (dict(rank,source='https://bwf.sport.example.invalid/rankings'),'invalid_source'),
        (dict(rank,source='https://user@bwf.sport/rankings'),'invalid_source'),
        (dict(rank,source='https://bwf.sport/rankings?token=x'),'invalid_source'),
        (dict(rank,publishedDate='bad'),'invalid_publication_date'),
    ):
        sc=dict(sidecar,matches={'one':dict(binding={k:row[k] for k in FIELDS},ranks=[changed,None])})
        assert audit(board,sc,day,now)['rankGapReasons']['A'][expected]==1
    wrong=dict(sidecar,matches={'one':dict(binding={k:row[k] for k in FIELDS}|{'extra':True},ranks=[rank,rank])})
    assert audit(board,wrong,day,now)['rankGapReasons']['A']['binding_mismatch']==1
    assert audit(board,None,day,now)['rankGapReasons']['A']['sidecar_missing']==2
    assert audit(board,dict(sidecar,date='2026-12-07'),day,now)['rankGapReasons']['A']['sidecar_invalid_scope']==2
    assert audit(dict(board,matches=[dict(row,sourceConflicts=['conflict'])]),sidecar,day,now)['rankGapReasons']['A']=={'fixture_conflict':1}
    assert audit(dict(board,matches=[]),None,day,now)['rankGapReasons']=={'A':{},'B':{}}
    for invalid in (None,dict(sidecar,date='2026-12-07')):
        assert next(c for c in audit(board,invalid,day,now)['columns'] if c['column']=='rankA')['available']==0
    for invalid in (dict(board,matches=[row,row]),dict(board,matches=[dict(row,date='2026-12-07')])):
        try:audit(invalid,sidecar,day,now)
        except ValueError:pass
        else:raise AssertionError('invalid archive accepted')
    fresh=dict(provider='Scores24',date=day.isoformat(),scope='board',status='ok',matches=0,checkedAt=now.isoformat())
    assert dated_board_health(dict(sourceHealth=[fresh]),day,now)['freshProviders']==['Scores24']
    for change in ({'retainedObservation':True},{'status':'partial'},{'status':'failed'},{'checkedAt':None},{'date':'2026-12-07'},{'scope':'exact_fixture_detail'},{'checkedAt':(now+dt.timedelta(minutes=1)).isoformat()}):
        assert dated_board_health(dict(sourceHealth=[dict(fresh,**change)]),day,now)['status']=='no_verified_fresh_dated_board'
    assert dated_board_health(dict(sourceHealth=[dict(fresh,checkedAt=(now-dt.timedelta(hours=2)).isoformat())]),day,now)['staleProviders']==['Scores24']
    borderline=dict(fresh,checkedAt=(now-dt.timedelta(minutes=75)).isoformat())
    assert dated_board_health(dict(sourceHealth=[borderline]),day,now)['freshProviders']==['Scores24']
    hourly=dated_board_health(dict(sourceHealth=[borderline]),day,now,max_age_minutes=60)
    assert hourly['freshProviders']==[] and hourly['staleProviders']==['Scores24']
    assert hourly['providerObservationAgeSeconds']=={'Scores24':4500}
    assert dated_board_health(dict(sourceHealth=[borderline,fresh]),day,now,60)['providerObservationAgeSeconds']=={'Scores24':0}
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
        if a.summary_only:
            report.pop('providers')
            report.pop('categories')
        print(json.dumps(report,ensure_ascii=False,sort_keys=True))
        return 0
    except (OSError,ValueError,TypeError,KeyError):
        print(json.dumps({'status':'archive_unavailable_or_invalid','date':date,'requestsAttempted':0}))
        return 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:sys.exit(main())
