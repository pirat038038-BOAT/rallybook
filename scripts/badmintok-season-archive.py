"""Private unbound season observations from an authorized saved sample page."""
import argparse,datetime as dt,hashlib,json,pathlib,runpy,sqlite3,tempfile
ROOT=pathlib.Path(__file__).resolve().parent
P=runpy.run_path(str(ROOT/'badmintok-profile-probe.py'))
UTC=dt.timezone.utc
ICT=dt.timezone(dt.timedelta(hours=7))
def capture(html,observed):
    if observed.tzinfo is None or observed>dt.datetime.now(UTC):raise ValueError('invalid_observation_time')
    r=P['inspect'](html,observed.astimezone(ICT).date(),private_rows=True)
    if not P['season_diagnostic_ok'](r):raise ValueError('unconfirmed_season_table')
    # Keep independent archive domains separate after the match parser gained private rows.
    r.pop('matchCardSummary',None)
    return dict(r,source=P['SOURCE'],observedAt=observed.astimezone(UTC).isoformat(),
                scope='unbound_third_party_season_reference',requestsAttempted=0)
def archive(db,r):
    if r.get('source')!=P['SOURCE'] or r.get('scope')!='unbound_third_party_season_reference' or not P['season_diagnostic_ok'](r):raise ValueError('invalid_scope')
    if 'matchCardSummary' in r:raise ValueError('unrelated_match_scope')
    summary=r['seasonSummary'];rows=summary['rows']
    if len(rows)!=summary['accepted'] or any(x.get('participantBindingVerified') is not False or x.get('bwfId') is not None for x in rows):raise ValueError('invalid_rows')
    payload=json.dumps(r,sort_keys=True,ensure_ascii=False,separators=(',',':'))
    digest=hashlib.sha256(payload.encode()).hexdigest()
    with sqlite3.connect(db,timeout=10) as conn:
        conn.execute('BEGIN IMMEDIATE')
        conn.execute('CREATE TABLE IF NOT EXISTS badmintok_season_captures (observed_at TEXT PRIMARY KEY,digest TEXT NOT NULL,payload TEXT NOT NULL)')
        old=conn.execute('SELECT digest FROM badmintok_season_captures WHERE observed_at=?',(r['observedAt'],)).fetchone()
        if old and old[0]!=digest:raise ValueError('conflicting_capture')
        if not old:conn.execute('INSERT INTO badmintok_season_captures VALUES (?,?,?)',(r['observedAt'],digest,payload))
    return dict(sourceHost='badmintok.my',scope=r['scope'],observedAt=r['observedAt'],requestsAttempted=0,
                publicationEnabled=False,participantBindingVerified=False,bwfIdVerified=False,seasonRowsBoundToProfile=False,
                seasonSummary={k:summary[k] for k in ('status','accepted','rejected','categoryCounts','titlesPresent','blankTitles','earliestSeason','latestSeason')},
                archiveStatus='already_archived' if old else 'archived_unbound_reference')
def main():
    p=argparse.ArgumentParser()
    p.add_argument('--html',required=True);p.add_argument('--db',required=True)
    p.add_argument('--observed-at',required=True);p.add_argument('--authorized-private-use',required=True,action='store_true')
    a=p.parse_args()
    W=runpy.run_path(str(ROOT/'badminton-parse-local-worker.py'))
    src=W['private_path'](a.html);db=W['private_path'](a.db)
    if src==db or not src.is_file() or not db.parent.is_dir() or db.exists() and src.samefile(db):raise ValueError('distinct_private_paths_required')
    with src.open('rb') as f:raw=f.read(P['CAP']+1)
    if len(raw)>P['CAP']:raise ValueError('size_limit')
    print(json.dumps(archive(db,capture(raw.decode('utf-8-sig'),dt.datetime.fromisoformat(a.observed_at.replace('Z','+00:00')))),sort_keys=True))
def self_test():
    t=dt.datetime(2026,1,8,tzinfo=UTC)
    html='<h1>Unknown</h1>'+''.join('<h2>'+s+'</h2>' for s in P['SECTIONS'])+'<table><tr><th>Season</th><th>Event</th><th>Played</th><th>Won</th><th>Titles</th></tr><tr><td>2025</td><td>MS</td><td>10</td><td>7</td><td></td></tr></table>'
    html+='<h2>Latest matches</h2><div><a href="/players/a">A</a><a href="/players/b">B</a><a href="/tournaments/2026/example">Event</a><span>1 Jan 2026 MS Won 2-0</span></div>'
    assert P['inspect'](html,t.date(),private_rows=True)['matchCardSummary']['privateCandidateEligible']==1
    r=capture(html,t)
    assert 'matchCardSummary' not in r
    assert r['status']=='profile_heading_not_confirmed' and not r['seasonRowsBoundToProfile']
    assert r['seasonSummary']['rows'][0]['titles'] is None
    with tempfile.TemporaryDirectory() as td:
        db=pathlib.Path(td)/'reference.sqlite'
        saved=archive(db,r)
        assert saved['archiveStatus']=='archived_unbound_reference' and 'rows' not in saved['seasonSummary']
        assert '/players/' not in json.dumps(saved) and '/tournaments/' not in json.dumps(saved)
        with sqlite3.connect(db) as conn:
            payload=conn.execute('SELECT payload FROM badmintok_season_captures').fetchone()[0]
            assert 'matchCardSummary' not in json.loads(payload) and '/tournaments/' not in payload
        assert archive(db,r)['archiveStatus']=='already_archived'
        try:archive(db,capture(html.replace('<td>7</td>','<td>8</td>'),t))
        except ValueError:pass
        else:raise AssertionError('conflicting capture accepted')
        with sqlite3.connect(db) as conn:assert conn.execute('SELECT COUNT(*) FROM badmintok_season_captures').fetchone()[0]==1
    print('PASS: private unbound season archive, nullable titles, immutable captures and no identity binding')
if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:main()
