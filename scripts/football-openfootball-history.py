"""Separate multi-season OpenFootball history and date-only form analysis."""
import argparse,collections,datetime as dt,gzip,hashlib,json,pathlib,runpy,tempfile
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1]
P=runpy.run_path(str(ROOT/'scripts/football-openfootball-stage.py'))
SEASONS=('2024-25','2025-26','2026-27')
WINDOWS=(5,10,15,20,25)
def build(snapshots,master,cutoff):
    if type(cutoff) is not dt.date or set(snapshots)!=set(SEASONS):raise ValueError('Invalid history scope')
    rows=[];reports=[]
    for season in SEASONS:
        archive,report=P['parse'](snapshots[season],master,season)
        # A result on the cutoff date cannot be assumed to precede a fixture.
        selected=[r for r in archive['matches'] if r['sourceDate']<cutoff.isoformat() and r['status']=='completed']
        # Quarantine all repeated ordered team pairs within one league season.
        counts=collections.Counter((r['leagueId'],r['a'].casefold(),r['b'].casefold()) for r in selected)
        accepted=[r for r in selected if counts[(r['leagueId'],r['a'].casefold(),r['b'].casefold())]==1]
        rows.extend(accepted)
        reports.append(dict(season=season,sourceRows=sum(x['sourceRows'] for x in report['leagues']),parsedRows=report['totalRows'],completedBeforeCutoff=len(selected),accepted=len(accepted),quarantined=len(selected)-len(accepted),halfTime=sum(r['halfTimeScore'] is not None for r in accepted),invalid=sum(x['invalid'] for x in report['leagues']),sourceCommit=archive['sourceCommit']))
    if len({r['id'] for r in rows})!=len(rows):raise ValueError('Duplicate source IDs')
    rows.sort(key=lambda r:(r['sourceDate'],r['leagueId'],r['id']),reverse=True)
    return dict(schema=1,sport='football',provider='OpenFootball',mode='dateOnlyHistoricalSource',cutoffExclusive=cutoff.isoformat(),seasons=list(SEASONS),matches=rows,publicationAuthorized=False),dict(seasons=reports,totalRows=len(rows),halfTime=sum(r['halfTimeScore'] is not None for r in rows),cutoffExclusive=cutoff.isoformat(),networkRequests=0,canonicalWrites=0,publicationAuthorized=False)
def form(archive,league,season,team,cutoff,opponent=None):
    if archive.get('mode')!='dateOnlyHistoricalSource' or league not in P['SCOPE'] or season not in SEASONS or not isinstance(team,str) or not team.strip() or type(cutoff) is not dt.date or cutoff.isoformat()>archive['cutoffExclusive'] or opponent==team:raise ValueError('Invalid form selection')
    # Scope by exact recorded name, not inferred cross-season team IDs.
    rows=[r for r in archive['matches'] if r['leagueId']==league and r['season']==season and r['sourceDate']<cutoff.isoformat() and team in (r['a'],r['b']) and r['status']=='completed']
    # Same-day multiple results for a team cannot be ordered without a verified kickoff.
    counts=collections.Counter(r['sourceDate'] for r in rows)
    rows=sorted((r for r in rows if counts[r['sourceDate']]==1),key=lambda r:r['sourceDate'],reverse=True)
    scopes={'overall':rows,'home':[r for r in rows if r['a']==team],'away':[r for r in rows if r['b']==team]}
    if opponent is not None:scopes['h2h']=[r for r in rows if opponent in (r['a'],r['b'])]
    def summarize(rs,n):
        picks=rs[:n];w=d=l=gf=ga=0
        for r in picks:
            a,b=r['score'] if r['a']==team else r['score'][::-1]
            gf+=a;ga+=b;w+=a>b;d+=a==b;l+=a<b
        return dict(requested=n,played=len(picks),wins=w,draws=d,losses=l,goalsFor=gf,goalsAgainst=ga,matchIds=[r['id'] for r in picks],fullWindow=len(picks)==n)
    return {k:{str(n):summarize(rs,n) for n in WINDOWS} for k,rs in scopes.items()}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--cutoff',type=dt.date.fromisoformat,default=dt.datetime.now(ZoneInfo('Asia/Bangkok')).date());p.add_argument('--stage',action='store_true');args=p.parse_args()
    paths={s:ROOT/f'data/football-openfootball-{s}.json' for s in SEASONS}
    paths['master']=ROOT/'dist/football-league-master.json';inputs={k:v.read_bytes() for k,v in paths.items()}
    a,r=build({s:json.loads(inputs[s]) for s in SEASONS},json.loads(inputs['master'])['competitions'],args.cutoff)
    for k,path in paths.items():
        if path.read_bytes()!=inputs[k]:raise ValueError('Input changed')
    r['inputFilesVerified']=len(inputs)
    r['exampleForm']=form(a,'FB0001','2025-26','Arsenal FC',args.cutoff,'Chelsea FC')
    if args.stage:
        path=pathlib.Path(tempfile.mkdtemp(prefix='rallybook-openfootball-history-'))/'matches.json.gz'
        data=gzip.compress(json.dumps(a,ensure_ascii=False,separators=(',',':')).encode(),mtime=0);path.write_bytes(data)
        if json.loads(gzip.decompress(path.read_bytes()))!=a:raise ValueError('Readback failed')
        r['stagedFile']=str(path);r['sha256']=hashlib.sha256(data).hexdigest()
    print(json.dumps(r,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
