"""Authorized offline archive of unbound Badmintok match-card candidates."""
import argparse,datetime as dt,hashlib,json,pathlib,re,runpy,sqlite3,tempfile
ROOT=pathlib.Path(__file__).resolve().parent
P=runpy.run_path(str(ROOT/'badmintok-profile-probe.py'))
UTC=dt.timezone.utc
ICT=dt.timezone(dt.timedelta(hours=7))
SCOPE='unbound_third_party_match_reference'
def validate(report):
    if report.get('source')!=P['SOURCE'] or report.get('scope')!=SCOPE or report.get('requestsAttempted')!=0:raise ValueError('invalid_scope')
    if any(report.get(k) is not False for k in ('publicationEnabled','participantBindingVerified','bwfIdVerified','matchRowsBoundToProfile')):raise ValueError('invalid_binding')
    observed=dt.datetime.fromisoformat(report['observedAt'])
    if observed.tzinfo is None or observed>dt.datetime.now(UTC) or observed.utcoffset()!=dt.timedelta(0):raise ValueError('invalid_observation_time')
    summary=report['matchCardSummary'];rows=summary['rows']
    if summary.get('status')!='unbound_card_structure_observed' or any(summary.get(k) is not False for k in ('matchIdentityVerified','participantBindingVerified','completedGamesVerified')):raise ValueError('invalid_summary')
    if not 0<len(rows)==summary['privateCandidateEligible']<=summary['candidateContainers']<=1000:raise ValueError('invalid_row_count')
    seen=set()
    for row in rows:
        if any(row.get(k) is not False for k in ('matchIdentityVerified','participantBindingVerified','scoreOrientationVerified','completedGamesVerified')) or row.get('bwfMatchId') is not None:raise ValueError('invalid_row_binding')
        date=dt.date.fromisoformat(row['dateCandidate'])
        cat=row['disciplineCandidate'];event=row['eventPathCandidate'];players=row['sourcePlayerLinkCandidates'];total=row['matchTotalLabelCandidate']
        if date.isoformat()!=row['dateCandidate'] or date>observed.astimezone(ICT).date() or cat not in ('MS','WS','MD','WD','XD'):raise ValueError('invalid_date_or_category')
        if not re.fullmatch(r'/tournaments/(?:[A-Za-z0-9][A-Za-z0-9_-]{0,159}/){0,3}[A-Za-z0-9][A-Za-z0-9_-]{0,159}',event):raise ValueError('invalid_event_path')
        if not isinstance(players,list) or len(players)!=2 or len(set(players))!=2 or any(not re.fullmatch(r'/players?/[A-Za-z0-9][A-Za-z0-9_-]{0,159}',p) for p in players):raise ValueError('invalid_player_paths')
        if total is not None and not re.fullmatch(r'(?:2\s*[-–—−:]\s*[01]|[01]\s*[-–—−:]\s*2)',total):raise ValueError('invalid_total')
        key=(date,cat,event,tuple(sorted(players)))
        if key in seen:raise ValueError('duplicate_candidate_key')
        seen.add(key)
    return rows
def capture(html,observed):
    if observed.tzinfo is None or observed>dt.datetime.now(UTC):raise ValueError('invalid_observation_time')
    raw=P['inspect'](html,observed.astimezone(ICT).date(),private_rows=True)
    # Retain only the match summary, not unrelated private season records.
    r=dict(source=P['SOURCE'],scope=SCOPE,observedAt=observed.astimezone(UTC).isoformat(),
           requestsAttempted=0,publicationEnabled=False,participantBindingVerified=False,bwfIdVerified=False,
           matchRowsBoundToProfile=False,matchCardSummary=raw['matchCardSummary'])
    validate(r)
    return r
def archive(db,r):
    rows=validate(r)
    payload=json.dumps(r,sort_keys=True,ensure_ascii=False,separators=(',',':'))
    digest=hashlib.sha256(payload.encode()).hexdigest()
    with sqlite3.connect(db,timeout=10) as conn:
        conn.execute('BEGIN IMMEDIATE')
        conn.execute('CREATE TABLE IF NOT EXISTS badmintok_match_captures (observed_at TEXT PRIMARY KEY,digest TEXT NOT NULL,payload TEXT NOT NULL)')
        old=conn.execute('SELECT digest FROM badmintok_match_captures WHERE observed_at=?',(r['observedAt'],)).fetchone()
        if old and old[0]!=digest:raise ValueError('conflicting_capture')
        if not old:conn.execute('INSERT INTO badmintok_match_captures VALUES (?,?,?)',(r['observedAt'],digest,payload))
    summary=r['matchCardSummary']
    return dict(sourceHost='badmintok.my',scope=SCOPE,observedAt=r['observedAt'],
                requestsAttempted=0,publicationEnabled=False,participantBindingVerified=False,bwfIdVerified=False,
                matchRowsBoundToProfile=False,
                matchCardSummary={k:summary[k] for k in ('status','candidateContainers','privateCandidateEligible','duplicateCandidateKeys',
                                  'matchIdentityVerified','participantBindingVerified','completedGamesVerified','requestsFollowed')},
                knownTotalTokens=sum(x['matchTotalLabelCandidate'] is not None for x in rows),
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
    card='<div><a href="/players/a">Synthetic A</a><a href="/players/b">Synthetic B</a><a href="/tournaments/2026/example">Event</a><span>1 Jan 2026 MS Won 2-0</span></div>'
    html='<h2>Latest matches</h2>'+card+card.replace('1 Jan','2 Jan').replace('2-0','unknown')
    r=capture(html,t);assert len(r['matchCardSummary']['rows'])==2
    with tempfile.TemporaryDirectory() as td:
        db=pathlib.Path(td)/'reference.sqlite'
        saved=archive(db,r)
        assert saved['archiveStatus']=='archived_unbound_reference' and saved['knownTotalTokens']==1
        assert 'rows' not in saved['matchCardSummary'] and '/players/' not in json.dumps(saved)
        assert '/tournaments/' not in json.dumps(saved) and saved['sourceHost']=='badmintok.my'
        assert saved['matchCardSummary']['privateCandidateEligible']==2
        with sqlite3.connect(db) as conn:
            digest,payload=conn.execute('SELECT digest,payload FROM badmintok_match_captures').fetchone()
            assert hashlib.sha256(payload.encode()).hexdigest()==digest
            assert json.loads(payload)['source']==P['SOURCE'] and len(json.loads(payload)['matchCardSummary']['rows'])==2
        assert archive(db,r)['archiveStatus']=='already_archived'
        try:archive(db,capture(html.replace('2-0','2-1'),t))
        except ValueError:pass
        else:raise AssertionError('conflicting capture accepted')
        with sqlite3.connect(db) as conn:assert conn.execute('SELECT COUNT(*) FROM badmintok_match_captures').fetchone()[0]==1
        bad=json.loads(json.dumps(r));bad['matchCardSummary']['rows'][0]['participantBindingVerified']=True
        try:archive(db,bad)
        except ValueError:pass
        else:raise AssertionError('verified binding accepted')
    print('PASS: private match-card archive, nullable total tokens, immutable captures and strict unbound scope')
if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:main()
