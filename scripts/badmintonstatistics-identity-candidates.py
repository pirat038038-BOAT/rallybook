"""Private exact display-name suggestions for unresolved side identities; never approve automatically."""
import argparse
import collections
import datetime as dt
import json
import pathlib
import runpy
import sqlite3
import tempfile
import unicodedata

ROOT=pathlib.Path(__file__).resolve().parent
M=runpy.run_path(str(ROOT/'badmintonstatistics-daily-map-builder.py'))
P=M['P']
T=M['T']
UTC=dt.timezone.utc

def name_key(value):
    if not isinstance(value,str) or len(value)>300:return None
    # Retain accents, punctuation, initials, and member order. No fuzzy names.
    value=' '.join(unicodedata.normalize('NFC',value).casefold().split())
    return value or None

def suggest(db,board,registry,day,now=None,*,collect=None):
    now=now or dt.datetime.now(UTC)
    unresolved=[]
    mapping_report,_=M['build'](board,registry,day,now,collect_unmapped=unresolved)
    wanted={(r['provider'],r['discipline'],r['sideId']):r for r in unresolved if r['reason']=='unmapped_side'}
    names=collections.defaultdict(set)
    for r in board['matches']:
        if r.get('sourceConflicts') or r.get('supplemental'):continue
        cat=M['O']['Q']['Q']['game_category'](r)
        for ident,label in (('aId','a'),('bId','b')):
            key=(r.get('provider'),cat,r.get(ident))
            if key in wanted:names[key].add(name_key(r.get(label)))
    db=P['private_path'](db)
    conn=sqlite3.connect(db.as_uri()+'?mode=ro',uri=True,timeout=10)
    try:
        conn.execute('BEGIN')
        if conn.execute("""SELECT 1 FROM bstats_snapshots s WHERE scope='ranking' AND row_count!=
            (SELECT COUNT(*) FROM bstats_candidates r WHERE r.scope=s.scope AND r.observed_at=s.observed_at) LIMIT 1""").fetchone():
            raise ValueError('inconsistent_archive')
        if conn.execute("""SELECT 1 FROM bstats_candidates r WHERE scope='ranking' AND NOT EXISTS
            (SELECT 1 FROM bstats_snapshots s WHERE s.scope=r.scope AND s.observed_at=r.observed_at) LIMIT 1""").fetchone():
            raise ValueError('orphan_candidates')
        stamps=[]
        for stamp,kind,n in conn.execute("SELECT observed_at,kind,row_count FROM bstats_snapshots WHERE scope='ranking' ORDER BY observed_at"):
            t=M['O']['A']['aware'](stamp)
            if t>now or t.utcoffset()!=dt.timedelta(0) or t.isoformat(timespec='microseconds')!=stamp or kind!='ranking' or type(n) is not int or n<1:raise ValueError('invalid_snapshot')
            stamps.append((t,stamp))
        chosen=stamps[-1] if stamps else None
        index=collections.defaultdict(set)
        identities=collections.Counter()
        if chosen:
            for (raw,) in conn.execute("SELECT payload FROM bstats_candidates WHERE scope='ranking' AND observed_at=?",(chosen[1],)):
                r=json.loads(raw)
                cat,ids=T['identity'](r['category'],r['sourceMemberIds'])
                identities[cat,ids]+=1
                key=name_key(r.get('name'))
                if key:index[cat,key].add(ids)
        claimed=collections.defaultdict(set)
        for r in registry['bindings']:
            cat,ids=T['identity'](r['discipline'],r['sourceMemberIds'])
            claimed[r['provider'],cat,ids].add(r['sideId'])
        outcomes=collections.Counter()
        pending=[]
        for key,item in sorted(wanted.items()):
            provider,cat,side=key
            labels=names[key]
            if len(labels)!=1 or None in labels:why='missing_or_conflicting_display_name'
            elif not chosen:why='no_ranking_snapshot'
            elif now-chosen[0]>dt.timedelta(days=7):why='stale_ranking_snapshot'
            else:
                label=next(iter(labels))
                matches=index.get((cat,label),set())
                if not matches:why='no_exact_name_match'
                elif len(matches)!=1:why='ambiguous_exact_name'
                else:
                    ids=next(iter(matches))
                    if identities[cat,ids]!=1:why='duplicate_source_identity'
                    elif claimed.get((provider,cat,ids),set())-{side}:why='already_bound_to_other_side'
                    else:
                        pending.append((key,ids,item['affectedSideOccurrences']))
                        continue
            outcomes[why]+=1
        # Multiple unbound board IDs competing for the same source identity remain blocked.
        reverse=collections.Counter((k[0],k[1],ids) for k,ids,_ in pending)
        for key,ids,n in pending:
            provider,cat,side=key
            if reverse[provider,cat,ids]!=1:
                outcomes['competing_board_identities']+=1;continue
            outcomes['exact_name_review_candidate']+=1
            if collect is not None:
                collect.append(dict(provider=provider,discipline=cat,sideId=side,sourceMemberIds=list(ids),
                    observedAt=chosen[1],affectedSideOccurrences=n,approved=False,requiresIndependentReview=True,
                    evidenceType='exact_display_name_only'))
        return dict(status='private_identity_candidate_review',date=day.isoformat(),mappingReport=mapping_report,
            unmappedDistinctKeys=len(wanted),outcomes=dict(outcomes),candidateCount=outcomes['exact_name_review_candidate'],
            rankingObservedAt=chosen[1] if chosen else None,automaticApprovalEnabled=False,
            mappingIndependentlyVerified=False,publicationEnabled=False,requestsAttempted=0,sourceWrites=0)
    finally:conn.close()

def self_test():
    now=dt.datetime(2026,12,8,8,tzinfo=UTC)
    day=now.date()
    row=dict(id='fixture',date=day.isoformat(),provider='Scores24',aId='side-a',bId='side-b',
        a=' Test   A ',b='Test B',start='2026-12-08T20:00:00+07:00',gender='men',discipline='singles')
    board=dict(sport='badminton',date=day.isoformat(),matches=[row])
    registry=dict(profile='reviewed-bstats-side-registry-v1',bindings=[])
    def ranking(i,name,cat='MS'):
        return f'<tr><td><a href="/Player?playerid={i}">{name}</a></td><td>1</td><td>{cat}</td><td>100</td></tr>'
    def html(*rows):
        return '<table><tr><th>Players</th><th>Rk</th><th>Category</th><th>Points</th></tr>'+''.join(rows)+'</table>'
    with tempfile.TemporaryDirectory() as td:
        db=pathlib.Path(td)/'archive.sqlite'
        H=T['H']
        H['ingest'](db,html(ranking('101','test a'),ranking('202','Test B'),ranking('303','Test B')),'ranking',P['BASE']+'Rankings',now,now)
        before=db.read_bytes()
        records=[]
        r=suggest(db,board,registry,day,now,collect=records)
        assert r['outcomes']=={'ambiguous_exact_name':1,'exact_name_review_candidate':1}
        assert records[0]['sourceMemberIds']==['101'] and records[0]['approved'] is False
        assert 'side-a' not in json.dumps(r) and db.read_bytes()==before
        changed=dict(board,matches=[row,dict(row,id='other',aId='other-a')])
        assert suggest(db,changed,registry,day,now)['outcomes']['competing_board_identities']==2
        assert suggest(db,board,registry,day,now+dt.timedelta(days=8))['outcomes']=={'stale_ranking_snapshot':2}
        existing=dict(registry,bindings=[dict(provider='Scores24',discipline='MS',sideId='existing',
            sourceMemberIds=['101'],approved=True,reviewedAt=now.isoformat(),evidence='synthetic review')])
        assert suggest(db,board,existing,day,now)['outcomes']['already_bound_to_other_side']==1
        assert name_key('José')!=name_key('Jose') and name_key('A / B')!=name_key('B / A')
    print('PASS: private exact-name review candidates, ambiguity, existing bindings and stale snapshot guards')

def main():
    p=argparse.ArgumentParser()
    for k in ('db','board','registry'):p.add_argument('--'+k,required=True)
    p.add_argument('--date',type=dt.date.fromisoformat,required=True)
    p.add_argument('--output-review',help='Optional new private unapproved candidate file')
    p.add_argument('--authorized-private-use',action='store_true',required=True)
    a=p.parse_args()
    try:
        with P['private_path'](a.registry).open('rb') as f:raw=f.read(P['LIMIT']+1)
        if len(raw)>P['LIMIT']:raise ValueError('input_limit')
        records=[]
        r=suggest(a.db,M['O']['Q']['read'](pathlib.Path(a.board)),json.loads(raw),a.date,collect=records)
        if a.output_review:
            with P['private_path'](a.output_review).open('x',encoding='utf-8') as f:
                json.dump(dict(profile='bstats-identity-candidates-v1',date=a.date.isoformat(),candidates=records),f,sort_keys=True)
        print(json.dumps(r,sort_keys=True))
        return 0
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error,OverflowError):
        print('Private identity candidate review unavailable')
        return 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:sys.exit(main())
