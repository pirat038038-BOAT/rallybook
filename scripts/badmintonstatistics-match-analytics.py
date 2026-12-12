"""Private source-order match statistics, not verified official match history."""
import argparse
import collections
import datetime as dt
import json
import pathlib
import re
import runpy
import sqlite3
import tempfile

ROOT=pathlib.Path(__file__).resolve().parent
T=runpy.run_path(str(ROOT/'badmintonstatistics-ranking-timeline.py'))
H=T['H']
P=H['P']
UTC=dt.timezone.utc

def counts():
    return dict(eligibleCandidates=0,wins=0,losses=0,unresolved=0,ambiguousRows=0,
                gamesWon=0,gamesLost=0,pointsWon=0,pointsLost=0,
                perGame=[dict(game=i,eligible=0,wins=0,losses=0,pointsWon=0,pointsLost=0,
                              closeGames=0,closeWins=0,extendedGames=0,extendedWins=0,
                              largestWinMargin=None,largestLossMargin=None) for i in (1,2,3)],
                matchScoreCounts={k:0 for k in ('2:0','2:1','0:2','1:2')},
                firstGameWonMatchWon=0,firstGameWonMatchLost=0,
                firstGameLostMatchWon=0,firstGameLostMatchLost=0)

def add(c,result):
    c['eligibleCandidates']+=1
    if result is None:
        c['unresolved']+=1
        return
    own,opp=result
    won=sum(a>b for a,b in zip(own,opp))
    lost=len(own)-won
    c['wins' if won>lost else 'losses']+=1
    c['gamesWon']+=won;c['gamesLost']+=lost
    c['pointsWon']+=sum(own);c['pointsLost']+=sum(opp)
    c['matchScoreCounts'][f'{won}:{lost}']+=1
    for i,(a,b) in enumerate(zip(own,opp)):
        g=c['perGame'][i];g['eligible']+=1
        g['wins' if a>b else 'losses']+=1
        g['pointsWon']+=a;g['pointsLost']+=b
        margin=abs(a-b)
        if margin<=2:
            g['closeGames']+=1;g['closeWins']+=int(a>b)
        if max(a,b)>21:
            g['extendedGames']+=1;g['extendedWins']+=int(a>b)
        key='largestWinMargin' if a>b else 'largestLossMargin'
        g[key]=max(g[key] or 0,margin)
    first='Won' if own[0]>opp[0] else 'Lost'
    final='Won' if won>lost else 'Lost'
    c['firstGame'+first+'Match'+final]+=1

def finish(c):
    decided=c['wins']+c['losses']
    def pct(a,b):return round(100*a/b,2) if b else None
    def avg(a,b):return round(a/b,2) if b else None
    def game_summary(g):
        return dict(g,winPct=pct(g['wins'],g['eligible']),
                    pointMargin=g['pointsWon']-g['pointsLost'],
                    avgPointsWon=avg(g['pointsWon'],g['eligible']),
                    avgPointsLost=avg(g['pointsLost'],g['eligible']),
                    avgPointMargin=avg(g['pointsWon']-g['pointsLost'],g['eligible']),
                    closeWinPct=pct(g['closeWins'],g['closeGames']),
                    extendedWinPct=pct(g['extendedWins'],g['extendedGames']))
    first_w=c['firstGameWonMatchWon']+c['firstGameWonMatchLost']
    first_l=c['firstGameLostMatchWon']+c['firstGameLostMatchLost']
    return dict(c,decidedCandidates=decided,winPct=pct(c['wins'],decided),
                pointMargin=c['pointsWon']-c['pointsLost'],
                avgPointsWonPerMatch=avg(c['pointsWon'],decided),
                avgPointsLostPerMatch=avg(c['pointsLost'],decided),
                avgPointMarginPerMatch=avg(c['pointsWon']-c['pointsLost'],decided),
                perGame=[game_summary(g) for g in c['perGame']],
                firstGameWonMatchWinPct=pct(c['firstGameWonMatchWon'],first_w),
                firstGameLostMatchWinPct=pct(c['firstGameLostMatchWon'],first_l))

RANK_BANDS=('1–10','11–20','21–50','51–100','101–200','201–500','501+','unknown')
RANK_RELATIONS=('higher_ranked','same_rank','lower_ranked','unknown')

def candidate_rank(value):
    # Only a single literal positive integer. Annotated, blank, or compound
    # rank cells are not interpreted, and no ranking date is inferred.
    if not isinstance(value,str) or not re.fullmatch(r'[1-9][0-9]{0,5}',value.strip()):
        return None
    return int(value.strip())

def rank_band(rank):
    if rank is None:return 'unknown'
    for limit,band in zip((10,20,50,100,200,500),RANK_BANDS):
        if rank<=limit:return band
    return '501+'

def rank_relation(own,other):
    if own is None or other is None:return 'unknown'
    return 'higher_ranked' if other<own else 'lower_ranked' if other>own else 'same_rank'

def report(db,category,member_ids,opponent_ids=None,now=None,*,include_matches=False):
    target=T['identity'](category,member_ids)[1]
    opponent=T['identity'](category,opponent_ids)[1] if opponent_ids is not None else None
    if opponent is not None and set(target)&set(opponent):raise ValueError('overlapping_members')
    now=now or dt.datetime.now(UTC)
    if now.tzinfo is None:raise ValueError('invalid_time')
    con=sqlite3.connect(pathlib.Path(db).resolve().as_uri()+'?mode=ro',uri=True,timeout=10)
    try:
        con.execute('BEGIN')
        if con.execute("""SELECT 1 FROM bstats_snapshots s WHERE s.kind IN ('matches','tournaments') AND s.row_count!=(
            SELECT COUNT(*) FROM bstats_candidates r WHERE r.scope=s.scope AND r.observed_at=s.observed_at) LIMIT 1""").fetchone():
            raise ValueError('inconsistent_archive')
        if con.execute("""SELECT 1 FROM bstats_candidates r WHERE (r.scope LIKE 'matches:%' OR r.scope='tournaments')
            AND NOT EXISTS(SELECT 1 FROM bstats_snapshots s WHERE s.scope=r.scope AND s.observed_at=r.observed_at) LIMIT 1""").fetchone():
            raise ValueError('orphan_candidates')
        latest={}
        for scope,stamp,kind,n in con.execute("SELECT scope,observed_at,kind,row_count FROM bstats_snapshots WHERE kind IN ('matches','tournaments') ORDER BY observed_at"):
            t=dt.datetime.fromisoformat(stamp)
            if t.tzinfo is None or t>now or t.utcoffset()!=dt.timedelta(0) or t.isoformat(timespec='microseconds')!=stamp or n<1:
                raise ValueError('invalid_observation')
            if kind=='matches':
                native=scope.removeprefix('matches:')
                if scope!='matches:'+native or P['source_id'](P['BASE']+'Tournament?tournamentid='+native,'/Tournament','tournamentid')!=native:
                    raise ValueError('invalid_match_scope')
            elif scope!='tournaments':raise ValueError('invalid_catalog_scope')
            latest[scope]=(stamp,kind)
        catalog={}
        if 'tournaments' in latest:
            for (raw,) in con.execute("SELECT payload FROM bstats_candidates WHERE scope='tournaments' AND observed_at=?",(latest['tournaments'][0],)):
                r=json.loads(raw)
                k=r['tournamentSourceId']
                if k in catalog:raise ValueError('duplicate_catalog_identity')
                catalog[k]=r
        overall=counts()
        by_grade=collections.defaultdict(counts)
        by_round=collections.defaultdict(counts)
        by_opponent=collections.defaultdict(counts)
        by_rank_band={k:counts() for k in RANK_BANDS}
        by_rank_relation={k:counts() for k in RANK_RELATIONS}
        matched_scopes=0
        matches=[]
        for scope,(stamp,kind) in sorted(latest.items()):
            if kind!='matches':continue
            native=scope.removeprefix('matches:')
            groups=collections.defaultdict(list)
            for (raw,) in con.execute('SELECT payload FROM bstats_candidates WHERE scope=? AND observed_at=?',(scope,stamp)):
                r=json.loads(raw)
                if r.get('tournamentSourceId')!=native or r.get('matchDate') is not None:raise ValueError('invalid_match_candidate')
                cat=r['category']
                a=T['identity'](cat,r['sourceMemberIdsA'])[1]
                b=T['identity'](cat,r['sourceMemberIdsB'])[1]
                if set(a)&set(b):raise ValueError('overlapping_match_members')
                rnd=r['round']
                if not isinstance(rnd,str) or not rnd.strip():raise ValueError('invalid_round')
                if cat!=category or target not in (a,b):continue
                other=b if a==target else a
                if opponent is not None and other!=opponent:continue
                # Without a native match ID, repeated same-round pairings are
                # ambiguous, even if scores agree. Do not collapse or count them.
                groups[(rnd.casefold().strip(),other)].append((r,a==target))
            if groups:matched_scopes+=1
            grade=catalog.get(native,{}).get('grade') or 'unknown'
            if not isinstance(grade,str):raise ValueError('invalid_grade')
            for (rnd,other),items in groups.items():
                buckets=[overall,by_grade[grade],by_round[rnd],by_opponent[other]]
                if len(items)!=1:
                    for c in buckets:c['ambiguousRows']+=len(items)
                    continue
                r,first=items[0]
                games=P['games'](r['scoreText'])
                # Require independently re-parsed full regular 21-point
                # scores and exact stored source-side agreement.
                if games is None or games!=r.get('gameScoreCandidate'):
                    result=None
                else:result=(games[0],games[1]) if first else (games[1],games[0])
                own=candidate_rank(r.get('rankTextA' if first else 'rankTextB'))
                opp=candidate_rank(r.get('rankTextB' if first else 'rankTextA'))
                buckets.extend((by_rank_band[rank_band(opp)],by_rank_relation[rank_relation(own,opp)]))
                for c in buckets:add(c,result)
                if include_matches:
                    event=catalog.get(native,{})
                    matches.append(dict(tournamentSourceId=native,tournament=event.get('name'),
                        tournamentDateFrom=event.get('dateFrom'),tournamentDateTo=event.get('dateTo'),
                        observedAt=stamp,round=r['round'],playerA=r['playerA'],playerB=r['playerB'],
                        selectedSide='A' if first else 'B',scoreText=r['scoreText']))
        data=dict(status='private_match_candidate_analytics',category=category,
                    basis='latest_snapshot_per_native_tournament_source_order_only',
                    tournamentScopesExamined=sum(k=='matches' for _,k in latest.values()),
                    matchedTournamentScopes=matched_scopes,
                    overall=finish(overall),
                    byGrade=[dict(grade=k,**finish(c)) for k,c in sorted(by_grade.items())],
                    byRound=[dict(round=k,**finish(c)) for k,c in sorted(by_round.items())],
                    byOpponent=[dict(sourceMemberIds=list(k),**finish(c)) for k,c in sorted(by_opponent.items())],
                    byOpponentRankBand=[dict(rankBand=k,**finish(v)) for k,v in by_rank_band.items()],
                    byOpponentRankRelation=[dict(relation=k,**finish(v)) for k,v in by_rank_relation.items()],
                    rankGroupingBasis='unverified_literal_source_rank_cells',
                    rankAtMatchVerified=False,rankPublicationDateVerified=False,
                    rankGroupingExcludesAmbiguousRows=True,
                    officialResultsVerified=False,scoreOrientationVerified=False,matchDateVerified=False,
                    careerCoverageVerified=False,publicationEnabled=False,requestsAttempted=0)
        if include_matches:data['matches']=matches
        return data
    finally:con.close()

def self_test():
    now=dt.datetime(2026,12,8,tzinfo=UTC)
    base=P['BASE']
    def row(a,b,score,rnd='Final'):
        link=lambda i:f'<a href="/Player?playerid={i}">Synthetic {i}</a>'
        return '<tr>'+''.join('<td>'+x+'</td>' for x in (rnd,'-',link(a),score,link(b),'-','45'))+'</tr>'
    def board(*rows):
        return '<table><tr>'+''.join('<th>'+v+'</th>' for v in P['MATCH_HEADER'])+'</tr><tr><td>MS</td></tr>'+''.join(rows)+'</table>'
    with tempfile.TemporaryDirectory() as td:
        db=pathlib.Path(td)/'history.sqlite'
        url=lambda i:base+'Tournament?tournamentid='+i
        assert H['ingest'](db,board(row('1','2','21-19 / 21-18')),'matches',url('A'),now,now)['inserted']==1
        later=now+dt.timedelta(days=1)
        assert H['ingest'](db,board(row('1','2','21-19 / 21-18'),row('3','1','21-19 / 21-18','Semi-final')),'matches',url('A'),later,later)['inserted']==2
        assert H['ingest'](db,board(row('1','2','W.O.'),row('1','4','21-18 / 21-16','Quarter-final'),row('4','1','18-21 / 16-21','Quarter-final')),'matches',url('B'),now,now)['inserted']==3
        catalog='<table><tr><th>Tournament</th><th>Dates</th><th>Place</th><th>Grade</th></tr><tr><td><a href="/Tournament?tournamentid=A">Synthetic Event</a></td><td>1/5/2026-3/5/2026</td><td>Test</td><td>Grade A</td></tr></table>'
        assert H['ingest'](db,catalog,'tournaments',base+'Tournament',now,now)['inserted']==1
        before=db.read_bytes()
        r=report(db,'MS',['1'],now=later)
        c=r['overall']
        assert c['wins']==1 and c['losses']==1 and c['unresolved']==1 and c['ambiguousRows']==2
        assert c['winPct']==50 and c['gamesWon']==2 and c['gamesLost']==2
        assert r['matchedTournamentScopes']==2 and not r['officialResultsVerified']
        assert db.read_bytes()==before and 'Synthetic' not in json.dumps(r)
        h2h=report(db,'MS',['1'],['2'],later)['overall']
        assert h2h['wins']==1 and h2h['losses']==0 and h2h['unresolved']==1
        assert report(db,'MS',['9'],now=later)['overall']['winPct'] is None
    c=counts()
    add(c,([21,21],[19,18]))
    add(c,([18,21,21],[21,19,17]))
    add(c,([21,18,19],[18,21,21]))
    add(c,([19,18],[21,21]))
    add(c,None)
    r=finish(c)
    assert r['eligibleCandidates']==5 and r['decidedCandidates']==4
    assert r['matchScoreCounts']=={'2:0':1,'2:1':1,'0:2':1,'1:2':1}
    assert [g['eligible'] for g in r['perGame']]==[4,4,2]
    assert [g['wins'] for g in r['perGame']]==[2,2,1]
    assert sum(g['pointsWon'] for g in r['perGame'])==r['pointsWon']
    assert r['firstGameWonMatchWinPct']==50 and r['firstGameLostMatchWinPct']==50
    assert finish(counts())['perGame'][2]['winPct'] is None
    margins=counts()
    add(margins,([22,21],[20,10]))
    add(margins,([30,19,18],[29,21,21]))
    add(margins,None)
    m=finish(margins)
    assert m['pointMargin']==9 and m['avgPointMarginPerMatch']==4.5
    g=m['perGame'][0]
    assert g['avgPointsWon']==26 and g['avgPointsLost']==24.5 and g['avgPointMargin']==1.5
    assert g['closeGames']==2 and g['closeWinPct']==100 and g['extendedGames']==2 and g['extendedWinPct']==100
    assert g['largestWinMargin']==2 and g['largestLossMargin'] is None
    assert m['perGame'][1]['largestWinMargin']==11 and m['perGame'][1]['largestLossMargin']==2
    assert m['perGame'][2]['avgPointMargin']==-3
    assert finish(counts())['perGame'][0]['avgPointsWon'] is None
    assert finish(counts())['perGame'][0]['closeWinPct'] is None
    assert [rank_band(i) for i in (1,10,11,20,21,50,51,100,101,200,201,500,501,None)]==['1–10','1–10','11–20','11–20','21–50','21–50','51–100','51–100','101–200','101–200','201–500','201–500','501+','unknown']
    assert all(candidate_rank(v) is None for v in ('','-','0','1*','12/14','1,000','1.0','+5',5,None))
    assert candidate_rank(' 12 ')==12
    assert rank_relation(20,10)=='higher_ranked' and rank_relation(20,30)=='lower_ranked'
    assert rank_relation(20,20)=='same_rank' and rank_relation(None,10)=='unknown'
    with tempfile.TemporaryDirectory() as td:
        db=pathlib.Path(td)/'history.sqlite'
        def ranked(a,b,score,ra,rb,rnd):
            return row(a,b,score,rnd).replace('<td>-</td>',f'<td>{ra}</td>',1).replace('<td>-</td>',f'<td>{rb}</td>',1)
        html=board(ranked('1','2','21-19 / 21-18','20','10','Final'),
                   ranked('3','1','21-19 / 21-18','51','20','Semi-final'),
                   ranked('1','4','W.O.','20','20','Quarter-final'),
                   ranked('1','5','21-19 / 21-18','20','12*','R16'),
                   ranked('1','6','21-19 / 21-18','20','30','R32'),
                   ranked('6','1','18-21 / 19-21','30','20','R32'))
        assert H['ingest'](db,html,'matches',base+'Tournament?tournamentid=RANK',now,now)['inserted']==6
        r=report(db,'MS',['1'],now=now)
        bands={b['rankBand']:b for b in r['byOpponentRankBand']}
        rel={b['relation']:b for b in r['byOpponentRankRelation']}
        assert bands['1–10']['wins']==1 and bands['51–100']['losses']==1
        assert bands['11–20']['unresolved']==1 and bands['unknown']['wins']==1
        assert rel['higher_ranked']['wins']==1 and rel['lower_ranked']['losses']==1
        assert rel['same_rank']['unresolved']==1 and rel['unknown']['wins']==1
        assert sum(b['eligibleCandidates'] for b in bands.values())==r['overall']['eligibleCandidates']==4
        assert sum(b['eligibleCandidates'] for b in rel.values())==4
        assert r['overall']['ambiguousRows']==2 and not r['rankAtMatchVerified']
    print('PASS: latest-only candidate statistics, exact H2H, ambiguous match quarantine, unresolved special results, read-only archive')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--db',required=True)
    p.add_argument('--category',choices=sorted(T['CATS']),required=True)
    p.add_argument('--member-id',action='append',required=True)
    p.add_argument('--opponent-id',action='append')
    p.add_argument('--authorized-private-use',action='store_true',required=True)
    a=p.parse_args()
    try:
        print(json.dumps(report(P['private_path'](a.db),a.category,a.member_id,a.opponent_id),sort_keys=True))
        return 0
    except (OSError,ValueError,KeyError,TypeError,sqlite3.Error):
        print('Private match analytics unavailable or invalid')
        return 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:sys.exit(main())
