"""Private dated ranking snapshots from authorized saved pages only."""
import argparse,datetime as dt,hashlib,json,pathlib,runpy,sqlite3,tempfile
ROOT=pathlib.Path(__file__).resolve().parent
P=runpy.run_path(str(ROOT/'badmintonpeople-ranking-probe.py'))
UTC=dt.timezone.utc
def capture(html,observed):
    if observed.tzinfo is None or observed>dt.datetime.now(UTC):raise ValueError('invalid_observation_time')
    today=observed.astimezone(dt.timezone(dt.timedelta(hours=7))).date()
    data=P['parse'](html,today,private_rows=True)
    if not data['accepted']:raise ValueError('no_reference_rows')
    return dict(data,source=P['SOURCE'],observedAt=observed.astimezone(UTC).isoformat(),
                scope='third_party_reference_only',officialBwfVerified=False,
                participantBindingVerified=False,publicationEnabled=False,
                worldwideCoveragePct=None,requestsAttempted=0)
def archive(db,report):
    if report['source']!=P['SOURCE'] or report['scope']!='third_party_reference_only' or any(report[k] is not False for k in ('officialBwfVerified','participantBindingVerified','publicationEnabled')):
        raise ValueError('invalid_scope')
    payload=json.dumps(report,ensure_ascii=False,sort_keys=True,separators=(',',':'))
    digest=hashlib.sha256(payload.encode()).hexdigest()
    with sqlite3.connect(db,timeout=10) as conn:
        conn.execute('BEGIN IMMEDIATE')
        conn.execute('CREATE TABLE IF NOT EXISTS reference_captures (observed_at TEXT PRIMARY KEY,digest TEXT NOT NULL,payload TEXT NOT NULL)')
        old=conn.execute('SELECT digest FROM reference_captures WHERE observed_at=?',(report['observedAt'],)).fetchone()
        if old and old[0]!=digest:raise ValueError('conflicting_capture')
        if not old:conn.execute('INSERT INTO reference_captures VALUES (?,?,?)',(report['observedAt'],digest,payload))
    return dict({k:v for k,v in report.items() if k!='rows'},status='already_archived' if old else 'archived_private_reference')
def main():
    p=argparse.ArgumentParser()
    p.add_argument('--html',required=True);p.add_argument('--db',required=True)
    p.add_argument('--observed-at',required=True)
    p.add_argument('--authorized-private-use',required=True,action='store_true')
    a=p.parse_args()
    W=runpy.run_path(str(ROOT/'badminton-parse-local-worker.py'))
    src=W['private_path'](a.html);db=W['private_path'](a.db)
    if src==db or not src.is_file() or not db.parent.is_dir() or db.exists() and src.samefile(db):raise ValueError('distinct_private_paths_required')
    with src.open('rb') as f:raw=f.read(P['CAP']+1)
    if len(raw)>P['CAP']:raise ValueError('size_limit')
    report=capture(raw.decode('utf-8-sig'),dt.datetime.fromisoformat(a.observed_at.replace('Z','+00:00')))
    print(json.dumps(archive(db,report),sort_keys=True))
def self_test():
    now=dt.datetime(2026,1,8,tzinfo=UTC)
    html='<div>Men\'s Singles · Top 100 · Updated 6 January 2026</div><table><tr>'+''.join('<th>'+x+'</th>' for x in P['HEADER'])+'</tr><tr><td>1</td><td>Synthetic Name</td><td>THA</td><td>20</td><td>90,000</td><td>—</td></tr></table>'
    r=capture(html,now)
    assert r['rows'][0]['referencePoints']==90000 and r['rows'][0]['bwfId'] is None
    assert r['rows'][0]['displayedDate']=='2026-01-06' and not r['participantBindingVerified']
    with tempfile.TemporaryDirectory() as td:
        db=pathlib.Path(td)/'private.sqlite'
        saved=archive(db,r)
        assert saved['status']=='archived_private_reference' and 'Synthetic Name' not in json.dumps(saved)
        assert archive(db,r)['status']=='already_archived'
        try:archive(db,capture(html.replace('90,000','91,000'),now))
        except ValueError:pass
        else:raise AssertionError('conflicting capture accepted')
        assert archive(db,capture(html,now+dt.timedelta(days=7)))['status']=='archived_private_reference'
        with sqlite3.connect(db) as conn:assert conn.execute('SELECT COUNT(*) FROM reference_captures').fetchone()[0]==2
    print('PASS: dated private reference rows, idempotence, conflict guard and no BWF identity inference')
if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:main()
