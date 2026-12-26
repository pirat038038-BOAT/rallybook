"""Read-only audit of a stored daily badminton board and exact rank sidecar."""
import argparse
import collections
import datetime as dt
import gzip
import json
import pathlib
import runpy
import subprocess

ROOT=pathlib.Path(__file__).resolve().parents[1]
Q=runpy.run_path(str(ROOT/'scripts/badminton-data-quality.py'))
R=runpy.run_path(str(ROOT/'scripts/badminton-ranking.py'))
BKK=dt.timezone(dt.timedelta(hours=7))
FIELDS=('provider','aId','bId','start','gender','discipline')
MAX_SAFE=9007199254740991

def read(path):
    with gzip.open(path,'rb') as f:
        raw=f.read(32_000_001)
    if len(raw)>32_000_000:
        raise ValueError('archive_size_limit')
    return json.loads(raw)

def dated_board_health(board,day,now):
    # A successful archive write is not evidence of a successful source read.
    # Only dated fixture boards with an explicit original observation count.
    providers={'Scores24','Betapilive','SportsAPI'}
    reports=board.get('sourceHealth')
    fresh=set();stale=set();unverified=set()
    for r in reports if isinstance(reports,list) else []:
        if not isinstance(r,dict) or r.get('provider') not in providers or r.get('date')!=day.isoformat() or r.get('scope','board')!='board':continue
        p=r['provider'];count=r.get('matches')
        if r.get('retainedObservation') or r.get('status') not in ('ok','partial') or type(count) is not int or count<0 or (r['status']=='partial' and count==0):
            unverified.add(p);continue
        stamp=Q['timestamp'](r.get('checkedAt'))
        if not stamp or stamp>now:unverified.add(p);continue
        if now-stamp<=dt.timedelta(minutes=60):fresh.add(p)
        else:stale.add(p)
    return dict(status='fresh_dated_board' if fresh else 'no_verified_fresh_dated_board',
        freshProviders=sorted(fresh),staleProviders=sorted(stale-fresh),unverifiedProviders=sorted(unverified-fresh-stale),
        worldwideScheduleConfirmed=False)

def audit(board,sidecar,day,now,*,visible=False):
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
    providers={'Scores24','Betapilive','AiScore','SportsAPI','Badminton API','BWF import','MoviOdds','OddsPapi'}
    def primary(row):
        p=row.get('provider')
        return p if isinstance(p,str) and p in providers else 'other'
    def rank_reason(q):
        if q is None:return 'rank_missing'
        if not isinstance(q,dict):return 'invalid_rank_record'
        if type(q.get('rank')) is not int or not 1<=q['rank']<=MAX_SAFE:return 'invalid_rank'
        if type(q.get('points')) is not int or not 0<=q['points']<=MAX_SAFE:return 'invalid_points'
        if not isinstance(q.get('source'),str) or not q['source'].startswith('https://'):return 'invalid_source'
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
        valid=R['verified_rank_sides'](row,[q if rank_reason(q)=='available' else None for q in pair])
        for i,q in enumerate(pair):
            cause=reason or rank_reason(q)
            if cause=='available' and (not valid[i] or row.get('aId')==row.get('bId')):
                cause='unverified_bwf_identity'
            if visible and cause=='available' and raw['bwfRanks'][i]!=q:
                cause='browser_rejected_rank'
            if cause=='available':row['bwfRanks'][i]=q
            side='A' if i==0 else 'B'
            reason_counts[(side,cause)]+=1
            provider_reasons[primary(row)][(side,cause)]+=1
        profiles=entry.get('profiles') if reason is None else None
        row['bwfProfiles']=R['verified_profile_sides'](row,profiles,now.astimezone(BKK).date())
        if visible and raw.get('bwfProfiles')!=row['bwfProfiles']:
            raise ValueError('profile_projection_mismatch')
        rows.append(row)
    def reasons(counts):
        return {side:{cause:n for (s,cause),n in sorted(counts.items()) if s==side} for side in ('A','B')}
    def columns(items):
        result=Q['column_gaps'](items,now.isoformat())
        category=next(c for c in result if c['column']=='category')
        category['missing']=sum(Q['game_category'](r)=='unknown' for r in items)
        if visible:
            # Use the same projected rows as the page including withholding
            # incomplete pairs. Active, daily and historical scopes differ.
            active=[r for r in items if r.get('status') in ('scheduled','live') and not r.get('sourceConflicts')]
            past=items if day<now.astimezone(BKK).date() else []
            def metric(name,eligible,test,sources):
                result.append(dict(column=name,eligible=len(eligible),
                                   missing=sum(not test(r) for r in eligible),sources=sources))
            for i,side in enumerate('AB'):
                metric('profile'+side,items,lambda r:bool(R['profile_links'](r,i,now.astimezone(BKK).date())),['BWF'])
            for c in result:
                if c['column']=='freshVerifiedWinner':c['missing']=sum(not r['verifiedFresh'] for r in active)
            metric('dailyPair',items,Q['priced'],['Scores24','MoviOdds'])
            metric('archivePair',past,lambda r:bool(r.get('badmintonArchivePair')),['odds-history'])
            metric('displayedPair',items,lambda r:Q['priced'](r) or bool(r.get('badmintonArchivePair')),['Daily','odds-history'])
            # Keep all past fixtures in the result-coverage denominator,
            # including expired observations whose result remains unknown.
            metric('pastResult',past,lambda r:r.get('status') in ('completed','cancelled','postponed') and not r.get('sourceConflicts'),['Daily'])
        for c in result:
            c['available']=c['eligible']-c['missing']
            c['coveragePct']=round(100*c['available']/c['eligible'],2) if c['eligible'] else None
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
    # Report every discipline even when the observed board has zero rows.
    # The denominator is the accepted rows for that category, never an estimate
    # of scheduled matches worldwide. In particular, missing categories are N/A.
    categories={k:[] for k in ('MS','WS','MD','WD','XD','unknown')}
    for row in rows:
        categories[Q['game_category'](row)].append(row)
    category_coverage=[]
    for category,items in categories.items():
        metrics=columns(items)
        measurable=[c for c in metrics if c['eligible']]
        category_coverage.append(dict(category=category,rows=len(items),columns=metrics,
            measurableColumns=len(measurable),columnsMeeting90=sum(c['coveragePct']>=90 for c in measurable),
            status='observed_rows' if items else 'no_observed_rows'))
    attempted=Q['timestamp'](board.get('attemptedAt'))
    return dict(status='observed_board',date=date,checkedAt=now.isoformat(),
                boardAttemptedAt=attempted.isoformat() if attempted and attempted<=now else None,
                datedBoardHealth=dated_board_health(board,day,now),
                taskGapCounts=task_gaps(rows),categoryCoverage=category_coverage,
                rows=len(rows),rankSidecar=rank_status,rankGapReasons=reasons(reason_counts),columns=columns(rows),
                providers=[dict(provider=p,rows=len(rs),rankGapReasons=reasons(provider_reasons[p]),columns=columns(rs),taskGapCounts=task_gaps(rs)) for p,rs in sorted(groups.items())],
                scope='visible_daily_including_supplements' if visible else 'stored_daily_rows_not_browser_supplements_or_worldwide_coverage',
                worldwideCoveragePct=None,requestsAttempted=0)

def compare(before,after):
    # Compare the same calendar date only; unknown eligibility is not zero.
    if before.get('status')!='observed_board' or after.get('status')!='observed_board' or before.get('date')!=after.get('date') or before.get('scope')!=after.get('scope'):
        raise ValueError('incompatible_baseline')
    first=Q['timestamp'](before.get('checkedAt'))
    last=Q['timestamp'](after.get('checkedAt'))
    if not first or not last or first>last:raise ValueError('invalid_baseline_time')
    def indexed(report):
        result={}
        for c in report['columns']:
            name=c['column'];n=c['eligible'];v=c['available']
            if name in result or type(n) is not int or type(v) is not int or not 0<=v<=n:raise ValueError('invalid_column')
            result[name]=(n,v)
        return result
    a,b=indexed(before),indexed(after)
    rows=[]
    for name in sorted(a.keys()|b.keys()):
        x,y=a.get(name),b.get(name)
        p=100*x[1]/x[0] if x and x[0] else None
        q=100*y[1]/y[0] if y and y[0] else None
        delta=round(q-p,2) if p is not None and q is not None else None
        rows.append(dict(column=name,beforeEligible=x[0] if x else None,afterEligible=y[0] if y else None,
            beforeAvailable=x[1] if x else None,afterAvailable=y[1] if y else None,
            availableDelta=y[1]-x[1] if x and y else None,
            beforePct=round(p,2) if p is not None else None,afterPct=round(q,2) if q is not None else None,
            deltaPp=delta,trend='unknown' if delta is None else 'increased' if delta>0 else 'decreased' if delta<0 else 'unchanged',
            denominatorChanged=x[0]!=y[0] if x and y else None,targetMet=q>=90 if q is not None else None))
    return dict(date=after['date'],beforeCheckedAt=before['checkedAt'],afterCheckedAt=after['checkedAt'],
        beforeRows=before['rows'],afterRows=after['rows'],rowDelta=after['rows']-before['rows'],columns=rows,
        scope=after['scope'],worldwideCoveragePct=None)

def self_test():
    now=dt.datetime(2026,12,8,20,tzinfo=BKK)
    day=now.date()
    row=dict(id='one',date=day.isoformat(),provider='Scores24',source='https://example.invalid',
             a='Synthetic A',b='Synthetic B',aId='1',bId='2',start='2026-12-08T10:00:00+07:00',
             time='10:00',checkedAt='2026-12-08T12:00:00+07:00',gender='men',discipline='singles',
             competition='Synthetic Open',status='completed',winner=1,score=['2','0'],
             periodScores=[[21,21],[19,18]],prices=[None,None])
    rank=dict(bwfId='12345',rank=12,points=400,publishedDate='2026-12-01',source='https://bwf.sport/rankings')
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
    by_category={r['category']:r for r in report['categoryCoverage']}
    assert set(by_category)=={'MS','WS','MD','WD','XD','unknown'}
    assert by_category['MS']['rows']==1 and by_category['unknown']['rows']==1
    assert by_category['MD']['status']=='no_observed_rows' and by_category['MD']['measurableColumns']==0
    assert all(c['coveragePct'] is None for c in by_category['MD']['columns'])
    for name in c:
        assert sum(next(x for x in g['columns'] if x['column']==name)['eligible'] for g in by_category.values())==c[name]['eligible']
        assert sum(next(x for x in g['columns'] if x['column']==name)['available'] for g in by_category.values())==c[name]['available']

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
    for seconds,state in ((3600,'freshProviders'),(3600.001,'staleProviders'),(7200,'staleProviders')):
        evidence=dict(fresh,checkedAt=(now-dt.timedelta(seconds=seconds)).isoformat())
        assert dated_board_health(dict(sourceHealth=[evidence]),day,now)[state]==['Scores24']
    baseline=dict(report,columns=[dict(column='x',eligible=10,available=5),dict(column='y',eligible=0,available=0)])
    updated=dict(report,columns=[dict(column='x',eligible=20,available=8),dict(column='y',eligible=1,available=1)])
    changes=compare(baseline,updated)['columns']
    assert changes[0]['availableDelta']==3 and changes[0]['deltaPp']==-10 and changes[0]['denominatorChanged']
    assert changes[1]['deltaPp'] is None and changes[1]['trend']=='unknown'
    try:compare(baseline,dict(updated,date='2026-12-09'))
    except ValueError:pass
    else:raise AssertionError('cross-date baseline accepted')
    print('PASS: stored-board coverage, exact rank binding, category and game eligibility, provider partitions, no writes')

def visible_audit(board,sidecar,day,now):
    date=day.isoformat()
    def optional(folder):
        path=ROOT/'dist'/folder/'badminton'/(date+'.json.gz')
        return read(path) if path.exists() else None
    backup=ROOT/'dist/badminton-fixtures/oddspapi.json'
    args=dict(date=date,now=int(now.timestamp()*1000),board=board,ranks=sidecar,
              overlay=optional('moviodds-daily'),archive=optional('odds-history'),
              backup=json.loads(backup.read_text()) if backup.exists() else None)
    out=subprocess.run(['node',str(ROOT/'scripts/badminton-visible-board.cjs')],
                       input=json.dumps(args),text=True,capture_output=True,timeout=30,check=True)
    view=json.loads(out.stdout)
    if len(view['rows'])<len(board['matches']):raise ValueError('primary_row_lost')
    report=audit(dict(board,matches=view['rows']),sidecar,day,now,visible=True)
    report.update(primaryRows=len(board['matches']),supplementalRows=len(view['rows'])-len(board['matches']),
                  reviewRows=view['review'],duplicates=view['duplicates'],
                  statusCounts=dict(collections.Counter(r['status'] for r in view['rows'])))
    return report

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--date',type=dt.date.fromisoformat,default=dt.datetime.now(BKK).date())
    p.add_argument('--visible',action='store_true',help='Replay the browser projection with Node and local supplements')
    p.add_argument('--summary-only',action='store_true')
    p.add_argument('--baseline',type=pathlib.Path,help='Earlier JSON audit for the same date')
    a=p.parse_args()
    date=a.date.isoformat()
    path=ROOT/'dist/sports-daily/badminton'/(date+'.json.gz')
    rp=ROOT/'dist/sports-detail/badminton/ranks'/(date+'.json.gz')
    try:
        report=(visible_audit if a.visible else audit)(read(path),read(rp) if rp.exists() else None,a.date,dt.datetime.now(BKK))
        if a.baseline:
            report['comparison']=compare(json.loads(a.baseline.read_text()),report)
        if a.summary_only:report.pop('providers')
        print(json.dumps(report,ensure_ascii=False,sort_keys=True))
        return 0
    except (OSError,ValueError,TypeError,KeyError,subprocess.SubprocessError):
        print(json.dumps({'status':'archive_unavailable_or_invalid','date':date,'requestsAttempted':0}))
        return 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:sys.exit(main())

