"""Read-only private reference history, keyed by source-displayed date."""
import argparse,datetime as dt,hashlib,json,pathlib,re,runpy,sqlite3,tempfile
ROOT=pathlib.Path(__file__).resolve().parent
P=runpy.run_path(str(ROOT/'badmintonpeople-ranking-probe.py'))
CATS=('MS','WS','MD','WD','XD')
UTC=dt.timezone.utc
ICT=dt.timezone(dt.timedelta(hours=7))

def history(db,now=None,limit=52):
    now=now or dt.datetime.now(UTC)
    if now.tzinfo is None or type(limit) is not int or not 1<=limit<=104:raise ValueError('invalid_scope')
    today=now.astimezone(ICT).date()
    result=dict(status='no_captures',officialBwfVerified=False,publicationEnabled=False,
                participantBindingVerified=False,requestsAttempted=0,worldwideCoveragePct=None,
                captureCount=0,categories={},targetPositions=500,latestTargetPositions=0)
    raw=[]
    if pathlib.Path(db).is_file():
        with sqlite3.connect(pathlib.Path(db).resolve().as_uri()+'?mode=ro',uri=True) as conn:
            raw=conn.execute('SELECT observed_at,digest,payload FROM reference_captures ORDER BY observed_at DESC LIMIT ?', (limit,)).fetchall()
    groups={}
    for stamp,digest,payload in raw:
        if len(payload)>8_000_000 or hashlib.sha256(payload.encode()).hexdigest()!=digest:raise ValueError('invalid_digest')
        t=dt.datetime.fromisoformat(stamp);p=json.loads(payload)
        if t.tzinfo is None or t>now or p['observedAt']!=stamp or p['source']!=P['SOURCE'] or p['scope']!='third_party_reference_only' or any(p[k] is not False for k in ('officialBwfVerified','participantBindingVerified','publicationEnabled')):raise ValueError('invalid_capture')
        if not isinstance(p['rows'],list) or len(p['rows'])!=p['accepted'] or len(p['rows'])>500:raise ValueError('invalid_rows')
        if not isinstance(p['categories'],dict) or not set(p['categories'])<=set(CATS):raise ValueError('invalid_categories')
        for cat,c in p['categories'].items():
            day=dt.date.fromisoformat(c['displayedDate'])
            if day.isoformat()!=c['displayedDate'] or day>t.astimezone(ICT).date():raise ValueError('invalid_displayed_date')
            rows=[r for r in p['rows'] if r['discipline']==cat]
            if len(rows)!=c['accepted']:raise ValueError('invalid_count')
            bucket=groups.setdefault((cat,day),{'positions':{},'conflicts':set(),'observations':0,'rejected':0})
            bucket['observations']+=1;bucket['rejected']+=c['rejected']
            seen=set()
            for r in rows:
                rank=r['referenceRank'];points=r['referencePoints'];keys=r.get('sourceProfileKeys',[])
                if r['displayedDate']!=day.isoformat() or r.get('bwfId') is not None or r.get('participantBindingVerified') is not False or type(rank) is not int or not 1<=rank<=100 or rank in seen or type(points) is not int or not 0<=points<=999999999 or not isinstance(keys,list):raise ValueError('invalid_reference_row')
                seen.add(rank)
                if keys and (len(keys)!=(1 if cat in ('MS','WS') else 2) or any(not isinstance(k,str) or P['profile_key']('/'+k+'/')!=k for k in keys) or len(set(keys))!=len(keys)):raise ValueError('invalid_profile_keys')
                # Never use rank position or display name to infer a player ID.
                v=(r['displayName'],r['countryLabel'],points,tuple(sorted(keys)))
                old=bucket['positions'].get(rank)
                if old is not None and old!=v:bucket['conflicts'].add(rank)
                else:bucket['positions'][rank]=v
        if any(r['discipline'] not in p['categories'] for r in p['rows']):raise ValueError('unscoped_row')
    result['captureCount']=len(raw)
    if raw:result['status']='private_reference_history'
    dates=[d for _,d in groups]
    latest=max(dates) if dates else None
    result['latestDisplayedDate']=latest.isoformat() if latest else None
    for cat in CATS:
        days=[];series=[]
        for (c,d),b in sorted(groups.items()):
            if c!=cat:continue
            positions={k:v for k,v in b['positions'].items() if k not in b['conflicts']}
            identities={}
            for rank,v in positions.items():
                if v[3]:identities.setdefault(v[3],[]).append((rank,v[2]))
            unique={k:v[0] for k,v in identities.items() if len(v)==1}
            days.append(dict(displayedDate=d.isoformat(),ageDays=(today-d).days,acceptedPositions=len(positions),
                             conflictingPositions=len(b['conflicts']),sourceProfileKeyCandidates=len(unique),
                             observations=b['observations'],rejectedRows=b['rejected'],
                             targetPositions=100,top100Complete=len(positions)==100 and not b['conflicts']))
            series.append((d,unique))
            if d==latest:result['latestTargetPositions']+=len(positions)
        changes=[]
        for (d0,a),(d1,b) in zip(series,series[1:]):
            same=set(a)&set(b)
            changes.append(dict(fromDate=d0.isoformat(),toDate=d1.isoformat(),elapsedDays=(d1-d0).days,
                                comparableSourceProfileCandidates=len(same),rankImproved=sum(b[k][0]<a[k][0] for k in same),
                                rankDeclined=sum(b[k][0]>a[k][0] for k in same),pointsIncreased=sum(b[k][1]>a[k][1] for k in same),
                                pointsDecreased=sum(b[k][1]<a[k][1] for k in same),
                                notObserved=len(set(a)-set(b)),newlyObserved=len(set(b)-set(a))))
        result['categories'][cat]=dict(dates=days,changes=changes)
    result['latestTargetCoveragePct']=round(100*result['latestTargetPositions']/500,2) if latest else None
    return result
def self_test():
    A=runpy.run_path(str(ROOT/'badmintonpeople-ranking-archive.py'))
    t=dt.datetime(2026,1,8,tzinfo=UTC)
    def page(day,rank,points):
        return f'<div>Men\'s Singles · Top 100 · Updated {day}</div><table><tr>'+''.join('<th>'+x+'</th>' for x in P['HEADER'])+f'</tr><tr><td>{rank}</td><td><a href="/synthetic-player/">Synthetic Name</a></td><td>THA</td><td>20</td><td>{points}</td><td>—</td></tr></table>'
    with tempfile.TemporaryDirectory() as td:
        db=pathlib.Path(td)/'reference.sqlite'
        assert history(db)['status']=='no_captures' and not db.exists()
        A['archive'](db,A['capture'](page('6 January 2026',2,90000),t))
        A['archive'](db,A['capture'](page('6 January 2026',2,90000),t+dt.timedelta(days=1)))
        A['archive'](db,A['capture'](page('13 January 2026',1,91000),t+dt.timedelta(days=7)))
        before=db.read_bytes()
        r=history(db,t+dt.timedelta(days=8))
        assert r['latestTargetPositions']==1 and r['latestTargetCoveragePct']==0.2
        m=r['categories']['MS'];assert len(m['dates'])==2 and m['dates'][0]['observations']==2
        assert m['changes'][0]['rankImproved']==1 and m['changes'][0]['pointsIncreased']==1
        assert 'Synthetic Name' not in json.dumps(r) and 'synthetic-player' not in json.dumps(r) and db.read_bytes()==before
        A['archive'](db,A['capture'](page('13 January 2026',1,92000),t+dt.timedelta(days=8)))
        r=history(db,t+dt.timedelta(days=9))
        assert r['latestTargetPositions']==0 and r['categories']['MS']['dates'][-1]['conflictingPositions']==1
        with sqlite3.connect(db) as conn:conn.execute("UPDATE reference_captures SET digest='bad'")
        try:history(db)
        except ValueError:pass
        else:raise AssertionError('corrupt capture accepted')
    print('PASS: dated reference history, repeated observations, conflicting positions, candidate movements and read-only integrity')
def main():
    p=argparse.ArgumentParser()
    p.add_argument('--db',required=True);p.add_argument('--limit',type=int,default=52)
    p.add_argument('--authorized-private-use',required=True,action='store_true')
    a=p.parse_args()
    W=runpy.run_path(str(ROOT/'badminton-parse-local-worker.py'))
    try:print(json.dumps(history(W['private_path'](a.db),limit=a.limit),sort_keys=True))
    except (ValueError,TypeError,KeyError,OSError,sqlite3.Error):
        print(json.dumps(dict(status='invalid_or_unavailable_private_archive',requestsAttempted=0)))
        return 1
    return 0
if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:sys.exit(main())
