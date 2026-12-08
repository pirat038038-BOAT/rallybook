"""Combine authorized saved Unified Rankings pages, never official BWF data."""
import argparse,collections,datetime as dt,hashlib,json,pathlib,runpy,sqlite3,tempfile
ROOT=pathlib.Path(__file__).resolve().parent
P=runpy.run_path(str(ROOT/'badminton-statistics-ranking.py'))
UTC=dt.timezone.utc
CONTROLS=runpy.run_path(str(ROOT/'badminton-statistics-ranking-controls.py'))

def page_scope(html,observed,rows):
    # The live default view was a historical period, not today's ranking.
    required=('rankingPeriodType','rankingPeriodsSelect','categorySelect','countrySelection','pageSizeSelect')
    controls=[s for s in CONTROLS['inspect'](html)['selects'] if s['name'] in required]
    if not controls:return None  # legacy capture without scope evidence
    if len(controls)!=len(required) or set(s['name'] for s in controls)!=set(required) or any(len(s['explicitSelected'])!=1 for s in controls):raise ValueError('unverified_page_scope')
    selected={s['name']:s['explicitSelected'][0] for s in controls}
    if selected['rankingPeriodType']!='UNIFIED' or selected['countrySelection']!='ALL' or selected['pageSizeSelect'] not in ('25','50','100') or selected['categorySelect'] not in P['CATS']:raise ValueError('unsupported_page_scope')
    date=dt.date.fromisoformat(selected['rankingPeriodsSelect'])
    if date.isoformat()!=selected['rankingPeriodsSelect'] or date>observed.astimezone(UTC).date():raise ValueError('invalid_view_date')
    if len(rows)>int(selected['pageSizeSelect']) or any(r['discipline']!=selected['categorySelect'] for r in rows):raise ValueError('page_category_mismatch')
    return dict(viewDate=date.isoformat(),rankingType='UNIFIED',country='ALL',category=selected['categorySelect'],pageSize=int(selected['pageSizeSelect']))

def merge_pages(pages,observed):
    if not 1<=len(pages)<=75 or observed.tzinfo is None or observed>dt.datetime.now(UTC):
        raise ValueError('invalid_capture')
    rows={};digests=set();duplicates=0;rejected=0;scopes=[]
    for html in pages:
        digest=hashlib.sha256(html.encode()).hexdigest()
        if digest in digests:raise ValueError('repeated_page')
        digests.add(digest)
        p=P['preview'](html,observed)
        if not p['accepted']:raise ValueError('empty_page')
        scopes.append(page_scope(html,observed,p['rows']))
        rejected+=p['rejected']
        for r in p['rows']:
            key=(r['discipline'],tuple(r['sourcePlayerIds']))
            if key in rows:
                if rows[key]!=r:raise ValueError('conflicting_participant_across_pages')
                duplicates+=1
            rows[key]=r
    view=None
    if any(s is not None for s in scopes):
        if any(s is None for s in scopes):raise ValueError('mixed_verified_and_unscoped_pages')
        shared={(s['viewDate'],s['rankingType'],s['country']) for s in scopes}
        if len(shared)!=1:raise ValueError('mixed_ranking_views')
        date,kind,country=next(iter(shared))
        view=dict(viewDate=date,rankingType=kind,country=country,categories=sorted({s['category'] for s in scopes}))
    ordered=[rows[k] for k in sorted(rows)]
    counts=collections.Counter(r['discipline'] for r in ordered)
    return dict(source=P['SOURCE'],rankingType='unified_experimental',officialBwf=False,
                observedAt=observed.astimezone(UTC).isoformat(),publishedDate=None,
                pages=len(pages),accepted=len(ordered),duplicates=duplicates,rejected=rejected,
                categoryCounts={k:counts[k] for k in sorted(P['CATS'])},
                complete=False,filterScopeVerified=view is not None,viewScope=view,publicationEnabled=False,
                requestsAttempted=0,rows=ordered)

def archive(db,report):
    # A capture is immutable. Re-importing exact content at the same
    # timestamp is harmless; contradictory content at that time is not.
    if report.get('officialBwf') is not False or report.get('rankingType')!='unified_experimental' or report.get('publicationEnabled') is not False or report.get('publishedDate') is not None:
        raise ValueError('invalid_capture_type')
    payload=json.dumps(report,ensure_ascii=False,sort_keys=True,separators=(',',':'))
    digest=hashlib.sha256(payload.encode()).hexdigest()
    with sqlite3.connect(db,timeout=10) as conn:
        conn.execute('BEGIN IMMEDIATE')
        conn.execute('CREATE TABLE IF NOT EXISTS unified_captures (observed_at TEXT PRIMARY KEY, digest TEXT NOT NULL, payload TEXT NOT NULL)')
        old=conn.execute('SELECT digest FROM unified_captures WHERE observed_at=?',(report['observedAt'],)).fetchone()
        if old:
            if old[0]!=digest:raise ValueError('conflicting_capture')
            status='already_archived'
        else:
            conn.execute('INSERT INTO unified_captures VALUES (?,?,?)',(report['observedAt'],digest,payload))
            status='archived_private_capture'
    return dict({k:v for k,v in report.items() if k!='rows'},status=status)

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--html',action='append',required=True,help='Saved page; repeat for additional pages from same capture')
    p.add_argument('--observed-at',required=True,help='Actual capture timestamp with UTC offset; not ranking publication date')
    p.add_argument('--db',required=True)
    p.add_argument('--authorized-private-use',required=True,action='store_true')
    a=p.parse_args()
    W=runpy.run_path(str(ROOT/'badminton-parse-local-worker.py'))
    paths=[W['private_path'](v) for v in a.html]
    db=W['private_path'](a.db)
    if not 1<=len(paths)<=75 or len(set(paths))!=len(paths) or db in paths or not db.parent.is_dir():
        raise ValueError('distinct_private_paths_required')
    if any(not x.is_file() or x.stat().st_size>4_000_000 or db.exists() and x.samefile(db) for x in paths):
        raise ValueError('invalid_input_path')
    # Bound total local input; no live retrieval or inference of filter values.
    if sum(x.stat().st_size for x in paths)>64_000_000:raise ValueError('capture_size_limit')
    pages=[x.read_text(encoding='utf-8-sig') for x in paths]
    report=merge_pages(pages,dt.datetime.fromisoformat(a.observed_at.replace('Z','+00:00')))
    print(json.dumps(archive(db,report),sort_keys=True))

def self_test():
    now=dt.datetime(2026,1,1,tzinfo=UTC)
    def page(pid,rank,points=80000,cat='MS'):
        return f'<h3>Unified Rankings</h3><table><tr><th>Players</th><th>Rk</th><th>Category</th><th>Points</th></tr><tr><td><a href="/Player?playerid={pid}">Synthetic A</a></td><td>{rank}</td><td>{cat}</td><td>{points}</td></tr></table>'
    a=page(123,1);b=page(124,2)
    r=merge_pages([a,b],now)
    assert r['accepted']==2 and r['pages']==2 and r['categoryCounts']['MS']==2
    assert not r['complete'] and not r['filterScopeVerified'] and not r['officialBwf']
    assert merge_pages([a,a+' '],now)['duplicates']==1
    for pages in ([a,a],[a,page(123,1,70000)]):
        try:merge_pages(pages,now)
        except ValueError:pass
        else:raise AssertionError('invalid overlapping pages accepted')
    def scoped(html,day='2025-05-05',cat='MS',country='ALL'):
        selections={'rankingPeriodType':'UNIFIED','rankingPeriodsSelect':day,'categorySelect':cat,'countrySelection':country,'pageSizeSelect':'25'}
        return ''.join(f'<select id="{k}"><option selected>{v}</option></select>' for k,v in selections.items())+html
    observed=merge_pages([scoped(a),scoped(b)],now)
    assert observed['filterScopeVerified'] and observed['viewScope']['viewDate']=='2025-05-05'
    assert observed['publishedDate'] is None and not observed['complete']
    for pages in ([scoped(a),b],[scoped(a),scoped(b,'2025-05-06')],[scoped(a,cat='WS')],[scoped(a,country='USA')],[scoped(a,'2027-01-01')]):
        try:merge_pages(pages,now)
        except ValueError:pass
        else:raise AssertionError('mixed or invalid view accepted')
    with tempfile.TemporaryDirectory() as td:
        db=pathlib.Path(td)/'capture.sqlite'
        saved=archive(db,r)
        assert saved['status']=='archived_private_capture' and 'Synthetic A' not in json.dumps(saved)
        assert archive(db,r)['status']=='already_archived'
        try:archive(db,merge_pages([a],now))
        except ValueError:pass
        else:raise AssertionError('conflicting capture accepted')
        assert archive(db,merge_pages([a],now+dt.timedelta(days=7)))['status']=='archived_private_capture'
        with sqlite3.connect(db) as conn:assert conn.execute('SELECT COUNT(*) FROM unified_captures').fetchone()[0]==2
    print('PASS: multi-page private capture, conflict quarantine, immutable history and no official ranking claim')

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:main()
