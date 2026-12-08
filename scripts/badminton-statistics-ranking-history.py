"""Read-only, aggregate history of private Unified Rankings captures."""
import argparse,datetime as dt,hashlib,json,pathlib,re,runpy,sqlite3,tempfile
ROOT=pathlib.Path(__file__).resolve().parent
UTC=dt.timezone.utc
CATS=('MS','WS','MD','WD','XD')
def load_capture(stamp,digest,payload,now):
    if len(payload)>16_000_000 or hashlib.sha256(payload.encode()).hexdigest()!=digest:
        raise ValueError('invalid_capture_digest')
    p=json.loads(payload)
    t=dt.datetime.fromisoformat(stamp)
    if t.tzinfo is None or t>now or p.get('observedAt')!=stamp or p.get('officialBwf') is not False or p.get('rankingType')!='unified_experimental' or p.get('publicationEnabled') is not False or p.get('publishedDate') is not None:
        raise ValueError('invalid_capture_scope')
    rows=p['rows'];index={}
    if not isinstance(rows,list) or len(rows)>200000 or type(p.get('accepted')) is not int or len(rows)!=p['accepted']:
        raise ValueError('invalid_capture_rows')
    for r in rows:
        cat=r['discipline'];ids=r['sourcePlayerIds'];rank=r['unifiedRank'];points=r['unifiedPoints']
        if cat not in CATS or not isinstance(ids,list) or len(ids)!=(1 if cat in ('MS','WS') else 2) or any(not isinstance(i,str) or not re.fullmatch(r'[1-9][0-9]{0,19}',i) for i in ids) or len(set(ids))!=len(ids) or type(rank) is not int or not 1<=rank<=99999999 or type(points) is not int or not 0<=points<=999999999:
            raise ValueError('invalid_row')
        key=(cat,tuple(sorted(ids)))
        if key in index:raise ValueError('duplicate_row')
        index[key]=(rank,points)
    counts={cat:sum(k[0]==cat for k in index) for cat in CATS}
    if p.get('categoryCounts')!=counts:raise ValueError('inconsistent_counts')
    view=p.get('viewScope')
    if p.get('filterScopeVerified') is True:
        if not isinstance(view,dict) or view.get('rankingType')!='UNIFIED' or view.get('country')!='ALL' or view.get('categories')!=sorted(cat for cat in CATS if counts[cat]):raise ValueError('invalid_view_scope')
        day=dt.date.fromisoformat(view['viewDate'])
        if day.isoformat()!=view['viewDate'] or day>t.astimezone(UTC).date():raise ValueError('invalid_view_date')
    elif view is not None:raise ValueError('unverified_view_scope')
    return t,index,counts,view
def history(db,now=None,limit=12):
    now=now or dt.datetime.now(UTC)
    if now.tzinfo is None or type(limit) is not int or not 1<=limit<=52:
        raise ValueError('invalid_history_scope')
    report=dict(status='no_captures',officialBwf=False,publicationEnabled=False,
                requestsAttempted=0,worldwideCoveragePct=None,filterScopeVerified=False,
                comparisonBasis='same_source_participant_in_adjacent_observed_captures',
                snapshots=[],comparisons=[])
    if not pathlib.Path(db).is_file():return report
    with sqlite3.connect(pathlib.Path(db).resolve().as_uri()+'?mode=ro',uri=True) as conn:
        raw=conn.execute('SELECT observed_at,digest,payload FROM unified_captures ORDER BY observed_at DESC LIMIT ?', (limit,)).fetchall()
    captures=sorted((load_capture(*row,now) for row in raw),key=lambda row:row[0])
    if not captures:return report
    report['status']='observed_private_history'
    for t,idx,counts,view in captures:
        report['snapshots'].append(dict(observedAt=t.isoformat(),accepted=len(idx),categoryCounts=counts,viewScope=view))
    for (t0,old,_,v0),(t1,new,_,v1) in zip(captures,captures[1:]):
        comparable_scope=bool(v0 and v1 and v0['categories']==v1['categories'] and v0['viewDate']<=v1['viewDate'])
        if v0 or v1:
            if not comparable_scope:
                report['comparisons'].append(dict(previousObservedAt=t0.isoformat(),observedAt=t1.isoformat(),status='incomparable_view_scope',categories=None))
                continue
        cats={}
        for cat in CATS:
            a={k for k in old if k[0]==cat};b={k for k in new if k[0]==cat};same=a&b
            cats[cat]=dict(previous=len(a),current=len(b),comparable=len(same),
                           newlyObserved=len(b-a),notObserved=len(a-b),
                           rankImproved=sum(new[k][0]<old[k][0] for k in same),
                           rankDeclined=sum(new[k][0]>old[k][0] for k in same),
                           rankUnchanged=sum(new[k][0]==old[k][0] for k in same),
                           pointsIncreased=sum(new[k][1]>old[k][1] for k in same),
                           pointsDecreased=sum(new[k][1]<old[k][1] for k in same),
                           pointsUnchanged=sum(new[k][1]==old[k][1] for k in same))
        report['comparisons'].append(dict(previousObservedAt=t0.isoformat(),observedAt=t1.isoformat(),
                                          elapsedDays=round((t1-t0).total_seconds()/86400,3),categories=cats,
                                          previousViewDate=v0['viewDate'] if v0 else None,viewDate=v1['viewDate'] if v1 else None,
                                          comparisonStatus='same_view_recheck' if comparable_scope and v0['viewDate']==v1['viewDate'] else 'different_view_dates' if comparable_scope else 'unverified_legacy_scope'))
    return report
def self_test():
    A=runpy.run_path(str(ROOT/'badminton-statistics-ranking-archive.py'))
    t=dt.datetime(2026,1,1,tzinfo=UTC)
    def page(pid,rank,points):
        return f'<h3>Unified Rankings</h3><table><tr><th>Players</th><th>Rk</th><th>Category</th><th>Points</th></tr><tr><td><a href="/Player?playerid={pid}">Synthetic Name</a></td><td>{rank}</td><td>MS</td><td>{points}</td></tr></table>'
    with tempfile.TemporaryDirectory() as td:
        db=pathlib.Path(td)/'test.sqlite'
        assert history(db)['status']=='no_captures' and not db.exists()
        A['archive'](db,A['merge_pages']([page(111,3,100),page(222,4,90)],t))
        A['archive'](db,A['merge_pages']([page(111,2,110),page(333,4,90)],t+dt.timedelta(days=7)))
        before=db.read_bytes()
        r=history(db,t+dt.timedelta(days=8))
        c=r['comparisons'][0]['categories']['MS']
        assert c['comparable']==1 and c['newlyObserved']==1 and c['notObserved']==1
        assert c['rankImproved']==1 and c['pointsIncreased']==1
        assert r['comparisons'][0]['elapsedDays']==7 and len(r['snapshots'])==2
        assert 'Synthetic Name' not in json.dumps(r) and db.read_bytes()==before
        assert history(db,limit=1)['comparisons']==[]
        with sqlite3.connect(db) as conn:conn.execute("UPDATE unified_captures SET digest='bad'")
        try:history(db)
        except ValueError:pass
        else:raise AssertionError('corrupt capture accepted')
    with tempfile.TemporaryDirectory() as td:
        db=pathlib.Path(td)/'scoped.sqlite'
        def scoped(day,cat='MS'):
            controls={'rankingPeriodType':'UNIFIED','rankingPeriodsSelect':day,'categorySelect':cat,'countrySelection':'ALL','pageSizeSelect':'25'}
            return ''.join(f'<select id="{k}"><option selected>{v}</option></select>' for k,v in controls.items())+page(111,3,100).replace('<td>MS</td>',f'<td>{cat}</td>')
        A['archive'](db,A['merge_pages']([scoped('2025-05-05')],t))
        A['archive'](db,A['merge_pages']([scoped('2025-05-05')],t+dt.timedelta(days=1)))
        A['archive'](db,A['merge_pages']([scoped('2025-04-01')],t+dt.timedelta(days=2)))
        r=history(db,t+dt.timedelta(days=3))
        assert r['snapshots'][0]['viewScope']['viewDate']=='2025-05-05'
        assert r['comparisons'][0]['comparisonStatus']=='same_view_recheck'
        assert r['comparisons'][1]['status']=='incomparable_view_scope' and r['comparisons'][1]['categories'] is None
    print('PASS: private history, exact participant comparisons, read-only and integrity guards')
def main():
    p=argparse.ArgumentParser()
    p.add_argument('--db',required=True);p.add_argument('--limit',type=int,default=12)
    p.add_argument('--authorized-private-use',required=True,action='store_true')
    a=p.parse_args()
    W=runpy.run_path(str(ROOT/'badminton-parse-local-worker.py'))
    try:print(json.dumps(history(W['private_path'](a.db),limit=a.limit),sort_keys=True))
    except (OSError,ValueError,KeyError,TypeError,sqlite3.Error):
        print(json.dumps(dict(status='invalid_or_unavailable_private_archive',requestsAttempted=0)))
        return 1
    return 0
if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:sys.exit(main())
