"""Compute source-only standings and pre-match-day rank snapshots, never official ranks."""
import argparse,collections,datetime as dt,gzip,hashlib,json,pathlib,runpy,tempfile
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1]
H=runpy.run_path(str(ROOT/'scripts/football-openfootball-history.py'))
P=H['P'];SEASONS=H['SEASONS']
def table(stats):
    # Shared competition rank if points, goal difference and goals scored tie.
    # Do not apply unverified league-specific tie breaks or deductions.
    rows=sorted((dict(team=k,**v,goalDifference=v['goalsFor']-v['goalsAgainst'],points=3*v['wins']+v['draws']) for k,v in stats.items()),
                key=lambda r:(-r['points'],-r['goalDifference'],-r['goalsFor'],r['team']))
    prior=None;rank=0
    for i,r in enumerate(rows,1):
        signature=(r['points'],r['goalDifference'],r['goalsFor'])
        if signature!=prior:rank=i
        r['rank']=rank;prior=signature
    return rows
def empty():
    return dict(played=0,wins=0,draws=0,losses=0,goalsFor=0,goalsAgainst=0)
def update(stats,r):
    for team,score in ((r['a'],r['score']),(r['b'],r['score'][::-1])):
        v=stats[team];gf,ga=score
        v['played']+=1;v['wins']+=int(gf>ga);v['draws']+=int(gf==ga);v['losses']+=int(gf<ga);v['goalsFor']+=gf;v['goalsAgainst']+=ga
def scope(rows,cutoff,invalid=0):
    # Team roster comes from the whole pinned season, including unplayed fixtures.
    roster=sorted({n for r in rows for n in (r['a'],r['b'])})
    stats={t:empty() for t in roster};home={t:empty() for t in roster};away={t:empty() for t in roster}
    pairs=collections.Counter((r['a'].casefold(),r['b'].casefold()) for r in rows)
    groups=collections.defaultdict(list)
    for r in rows:
        if r['sourceDate']<cutoff:groups[r['sourceDate']].append(r)
    missing=0;ambiguous=0;completed=0;snapshots=[]
    for day,rs in sorted(groups.items()):
        # Every match on one local calendar date uses the identical pre-day table.
        before=table(stats);by={r['team']:r for r in before}
        day_teams=collections.Counter(t for r in rs for t in (r['a'],r['b']))
        for r in rs:
            if r['status']!='completed':continue
            if pairs[(r['a'].casefold(),r['b'].casefold())]!=1 or day_teams[r['a']]!=1 or day_teams[r['b']]!=1:continue
            a,b=by[r['a']],by[r['b']]
            # No ranks before a team's first observed result; not official standings.
            known=a['played']>0 and b['played']>0
            clean=not (missing or ambiguous or invalid)
            ar=a['rank'] if known and clean else None;br=b['rank'] if known and clean else None
            snapshots.append(dict(sourceMatchId=r['id'],sourceDate=day,teamA=r['a'],teamB=r['b'],rankA=ar,rankB=br,rankDifference=br-ar if ar is not None else None,priorMissingResults=missing,priorAmbiguousRows=ambiguous,sourceInvalidRows=invalid,officialRank=False,basis='calculated_before_source_calendar_day'))
        for r in rs:
            if pairs[(r['a'].casefold(),r['b'].casefold())]!=1 or day_teams[r['a']]!=1 or day_teams[r['b']]!=1:ambiguous+=1;continue
            if r['status']!='completed':missing+=1;continue
            update(stats,r)
            gf,ga=r['score']
            for v,f,g in ((home[r['a']],gf,ga),(away[r['b']],ga,gf)):
                v['played']+=1;v['wins']+=int(f>g);v['draws']+=int(f==g);v['losses']+=int(f<g);v['goalsFor']+=f;v['goalsAgainst']+=g
            completed+=1
    overall=table(stats)
    if sum(r['played'] for r in overall)!=2*completed or sum(r['goalsFor'] for r in overall)!=sum(r['goalsAgainst'] for r in overall):raise ValueError('Standings integrity failure')
    return dict(teams=len(roster),completed=completed,missingPriorResults=missing,ambiguousRows=ambiguous,invalidSourceRows=invalid,sourceResultsComplete=not(missing or ambiguous or invalid),overall=overall,home=table(home),away=table(away),rankSnapshots=snapshots)
def build(snapshots,master,cutoff):
    if type(cutoff) is not dt.date or set(snapshots)!=set(SEASONS):raise ValueError('Invalid scope')
    tables=[];ranks=[];summary=[]
    for season in SEASONS:
        archive,report=P['parse'](snapshots[season],master,season)
        for l in report['leagues']:
            lid=l['leagueId'];rows=[r for r in archive['matches'] if r['leagueId']==lid]
            result=scope(rows,cutoff.isoformat(),l['invalid']+l['duplicate'])
            rs=result.pop('rankSnapshots')
            for r in rs:r.update(leagueId=lid,season=season)
            ranks.extend(rs)
            summary.append(dict(leagueId=lid,season=season,teams=result['teams'],completed=result['completed'],missingPriorResults=result['missingPriorResults'],ambiguousRows=result['ambiguousRows'],invalidSourceRows=result['invalidSourceRows'],rankSnapshots=len(rs),knownRankPairs=sum(r['rankA'] is not None for r in rs)))
            tables.append(dict(leagueId=lid,season=season,cutoffExclusive=cutoff.isoformat(),official=False,sourceCommit=archive['sourceCommit'],**result))
    if len({r['sourceMatchId'] for r in ranks})!=len(ranks):raise ValueError('Duplicate snapshots')
    data=dict(schema=1,sport='football',provider='OpenFootball',mode='calculatedSourceStandings',cutoffExclusive=cutoff.isoformat(),tables=tables,rankSnapshots=ranks,publicationAuthorized=False)
    report=dict(leagueSeasons=len(tables),completed=sum(t['completed'] for t in tables),rankSnapshots=len(ranks),knownRankPairs=sum(r['rankA'] is not None for r in ranks),summary=summary,cutoffExclusive=cutoff.isoformat(),networkRequests=0,canonicalWrites=0,publicationAuthorized=False,note='Calculated standings only. 3/1/0 points, GD/GF shared ranks, no deductions or official tiebreak evidence. All same-day results excluded from pre-day ranks; missing earlier results suppress ranks. No canonical team IDs or verified kickoff.')
    return data,report
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--cutoff',type=dt.date.fromisoformat,default=dt.datetime.now(ZoneInfo('Asia/Bangkok')).date());p.add_argument('--stage',action='store_true');args=p.parse_args()
    paths={s:ROOT/f'data/football-openfootball-{s}.json' for s in SEASONS};paths['master']=ROOT/'dist/football-league-master.json'
    inputs={k:v.read_bytes() for k,v in paths.items()}
    a,r=build({s:json.loads(inputs[s]) for s in SEASONS},json.loads(inputs['master'])['competitions'],args.cutoff)
    for k,path in paths.items():
        if path.read_bytes()!=inputs[k]:raise ValueError('Input changed')
    if args.stage:
        path=pathlib.Path(tempfile.mkdtemp(prefix='rallybook-openfootball-standings-'))/'standings.json.gz'
        data=gzip.compress(json.dumps(a,ensure_ascii=False,separators=(',',':')).encode(),mtime=0);path.write_bytes(data)
        if json.loads(gzip.decompress(path.read_bytes()))!=a:raise ValueError('Readback failed')
        r['stagedFile']=str(path);r['sha256']=hashlib.sha256(data).hexdigest()
    r['inputFilesVerified']=len(inputs)
    print(json.dumps(r,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
