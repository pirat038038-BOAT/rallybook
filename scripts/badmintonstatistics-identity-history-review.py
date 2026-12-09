"""Review name candidates against archived native match identities; never approve."""
import argparse
import collections
import datetime as dt
import json
import pathlib
import runpy
import sqlite3
import tempfile

ROOT=pathlib.Path(__file__).resolve().parent
I=runpy.run_path(str(ROOT/'badmintonstatistics-identity-candidates.py'))
M=I['M']
P=I['P']
T=I['T']
UTC=dt.timezone.utc

def review(db,board,registry,day,now=None,*,collect=None):
    now=now or dt.datetime.now(UTC)
    candidates=[]
    initial=I['suggest'](db,board,registry,day,now,collect=candidates)
    # Only compare existing exact-name candidates. Historical source records
    # provide corroborating native-ID/name evidence, not cross-provider proof.
    wanted={(r['provider'],r['discipline'],r['sideId']):r for r in candidates}
    labels=collections.defaultdict(set)
    for row in board['matches']:
        if row.get('sourceConflicts') or row.get('supplemental'):continue
        cat=M['O']['Q']['Q']['game_category'](row)
        for field,label in (('aId','a'),('bId','b')):
            key=(row.get('provider'),cat,row.get(field))
            if key in wanted:labels[key].add(I['name_key'](row.get(label)))
    db=P['private_path'](db)
    con=sqlite3.connect(db.as_uri()+'?mode=ro',uri=True,timeout=10)
    try:
        con.execute('BEGIN')
        if con.execute("""SELECT 1 FROM bstats_snapshots s WHERE s.kind='matches' AND s.row_count!=
            (SELECT COUNT(*) FROM bstats_candidates r WHERE r.scope=s.scope AND r.observed_at=s.observed_at) LIMIT 1""").fetchone():
            raise ValueError('inconsistent_match_archive')
        if con.execute("""SELECT 1 FROM bstats_candidates r WHERE r.scope LIKE 'matches:%' AND NOT EXISTS
            (SELECT 1 FROM bstats_snapshots s WHERE s.scope=r.scope AND s.observed_at=r.observed_at AND s.kind='matches') LIMIT 1""").fetchone():
            raise ValueError('orphan_match_candidates')
        latest={}
        for scope,stamp,kind,n in con.execute("SELECT scope,observed_at,kind,row_count FROM bstats_snapshots WHERE kind='matches' OR scope LIKE 'matches:%' ORDER BY observed_at"):
            observed=I['M']['O']['A']['aware'](stamp)
            native=scope.removeprefix('matches:')
            if kind!='matches' or not scope.startswith('matches:') or P['source_id'](P['BASE']+'Tournament?tournamentid='+native,'/Tournament','tournamentid')!=native or observed>now or observed.utcoffset()!=dt.timedelta(0) or observed.isoformat(timespec='microseconds')!=stamp or type(n) is not int or n<1:
                raise ValueError('invalid_match_snapshot')
            latest[scope]=(native,stamp)
        # Use only the latest observation per native edition; count editions,
        # not repeated captures or rows as independent evidence.
        by_identity=collections.defaultdict(lambda:collections.defaultdict(set))
        by_name=collections.defaultdict(set)
        for scope,(native,stamp) in latest.items():
            for (raw,) in con.execute('SELECT payload FROM bstats_candidates WHERE scope=? AND observed_at=?',(scope,stamp)):
                row=json.loads(raw)
                if row.get('tournamentSourceId')!=native:raise ValueError('wrong_match_scope')
                cat,a=T['identity'](row['category'],row['sourceMemberIdsA'])
                _,b=T['identity'](cat,row['sourceMemberIdsB'])
                if set(a)&set(b):raise ValueError('overlapping_match_members')
                for ids,field in ((a,'playerA'),(b,'playerB')):
                    label=I['name_key'](row.get(field))
                    if label is None:continue
                    by_identity[cat,ids][label].add(native)
                    by_name[cat,label].add(ids)
        outcomes=collections.Counter()
        for key,r in wanted.items():
            _,cat,_=key
            _,ids=T['identity'](cat,r['sourceMemberIds'])
            names=labels[key]
            if len(names)!=1 or None in names:raise ValueError('candidate_name_changed')
            label=next(iter(names))
            evidence=by_identity[cat,ids]
            same=evidence.get(label,set())
            alternate=set().union(*(v for k,v in evidence.items() if k!=label)) if evidence else set()
            other=by_name[cat,label]-{ids}
            if other:status='history_name_identity_conflict'
            elif alternate:status='history_display_name_variant_review'
            elif same:status='history_name_and_members_agree'
            else:status='no_matching_history'
            outcomes[status]+=1
            if collect is not None:
                collect.append(dict(r,historyStatus=status,matchingEditionCount=len(same),
                    alternateNameEditionCount=len(alternate),otherIdentityCount=len(other),
                    approved=False,requiresIndependentReview=True))
        return dict(status='private_identity_history_review',date=day.isoformat(),nameReview=initial,
            archivedEditionScopes=len(latest),candidateCount=len(candidates),historyOutcomes=dict(outcomes),
            identityIndependentlyVerified=False,matchDatesVerified=False,automaticApprovalEnabled=False,
            publicationEnabled=False,requestsAttempted=0,sourceWrites=0)
    finally:con.close()

def self_test():
    now=dt.datetime(2026,12,8,8,tzinfo=UTC)
    day=now.date()
    row=dict(id='fixture',date=day.isoformat(),provider='Scores24',aId='side-a',bId='side-b',
        a='Test A',b='Test B',start='2026-12-08T20:00:00+07:00',gender='men',discipline='singles')
    board=dict(sport='badminton',date=day.isoformat(),matches=[row])
    registry=dict(profile='reviewed-bstats-side-registry-v1',bindings=[])
    def link(i,name):return f'<a href="/Player?playerid={i}">{name}</a>'
    def match(i,name):
        return '<table><tr>'+''.join('<th>'+h+'</th>' for h in P['MATCH_HEADER'])+'</tr><tr><td>MS</td></tr><tr>'+''.join('<td>'+v+'</td>' for v in ('Final','-',link(i,name),'21-19 / 21-18',link('202','Test B'),'-','45'))+'</tr></table>'
    with tempfile.TemporaryDirectory() as td:
        db=pathlib.Path(td)/'archive.sqlite'
        H=T['H']
        ranking='<table><tr><th>Players</th><th>Rk</th><th>Category</th><th>Points</th></tr>'+''.join('<tr><td>'+link(i,n)+'</td><td>1</td><td>MS</td><td>100</td></tr>' for i,n in (('101','Test A'),('202','Test B')))+'</table>'
        H['ingest'](db,ranking,'ranking',P['BASE']+'Rankings',now,now)
        assert review(db,board,registry,day,now)['historyOutcomes']=={'no_matching_history':2}
        H['ingest'](db,match('101','Test A'),'matches',P['BASE']+'Tournament?tournamentid=ONE',now,now)
        before=db.read_bytes()
        records=[]
        r=review(db,board,registry,day,now,collect=records)
        assert r['historyOutcomes']=={'history_name_and_members_agree':2}
        assert all(x['matchingEditionCount']==1 and x['approved'] is False for x in records)
        assert db.read_bytes()==before and 'side-a' not in json.dumps(r)
        H['ingest'](db,match('303','Test A'),'matches',P['BASE']+'Tournament?tournamentid=TWO',now,now)
        assert review(db,board,registry,day,now)['historyOutcomes']=={'history_name_identity_conflict':1,'history_name_and_members_agree':1}
        later=now+dt.timedelta(minutes=1)
        H['ingest'](db,match('101','Test A variant'),'matches',P['BASE']+'Tournament?tournamentid=TWO',later,later)
        assert review(db,board,registry,day,later)['historyOutcomes']=={'history_display_name_variant_review':1,'history_name_and_members_agree':1}
        with sqlite3.connect(db) as c:c.execute("UPDATE bstats_snapshots SET row_count=999 WHERE kind='matches'")
        try:review(db,board,registry,day,later)
        except ValueError:pass
        else:raise AssertionError('corrupt history accepted')
    print('PASS: latest edition evidence, exact member sets, conflicts and unapproved review only')

def main():
    p=argparse.ArgumentParser()
    for k in ('db','board','registry'):p.add_argument('--'+k,required=True)
    p.add_argument('--date',type=dt.date.fromisoformat,required=True)
    p.add_argument('--output-review')
    p.add_argument('--authorized-private-use',action='store_true',required=True)
    a=p.parse_args()
    try:
        with P['private_path'](a.registry).open('rb') as f:raw=f.read(P['LIMIT']+1)
        if len(raw)>P['LIMIT']:raise ValueError('input_limit')
        records=[]
        r=review(a.db,M['O']['Q']['read'](pathlib.Path(a.board)),json.loads(raw),a.date,collect=records)
        if a.output_review:
            with P['private_path'](a.output_review).open('x',encoding='utf-8') as f:
                json.dump(dict(profile='bstats-history-identity-review-v1',date=a.date.isoformat(),candidates=records),f,sort_keys=True)
        print(json.dumps(r,sort_keys=True))
        return 0
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error,OverflowError):
        print('Private identity history review unavailable')
        return 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:sys.exit(main())
