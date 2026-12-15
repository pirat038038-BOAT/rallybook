"""Expand men's source archive by six reviewed domestic regular-season feeds."""
import argparse,collections,datetime as dt,gzip,hashlib,json,pathlib,re,runpy,tempfile
ROOT=pathlib.Path(__file__).resolve().parents[1]
P=runpy.run_path(str(ROOT/'scripts/football-openfootball-stage.py'))
SCOPE={
 'FB0011':('pt.1','Portuguese Primeira Liga 2025/26','Portugal'),
 'FB0015':('be.1','Belgium First Division A 2025/26','Belgium'),
 'FB0017':('tr.1','Turkish Süper Lig 2025/26','Turkey'),
 'FB0019':('sco.1','Scottish Premiership 2025/26','Scotland'),
 'FB0025':('at.1','Österr. Bundesliga 2025/26','Austria'),
 'FB0035':('gr.1','Greek Super League 2025/26','Greece'),
}
REGULAR={'FB0011':(18,34),'FB0015':(16,30),'FB0017':(18,34),'FB0019':(12,33),'FB0025':(12,22),'FB0035':(14,26)}
def expand(snapshot,master):
    archive,report=P['parse'](snapshot,master,'2025-26',scope=SCOPE)
    rows=[];summary=[]
    for l in report['leagues']:
        lid=l['leagueId'];expected_teams,maxround=REGULAR[lid]
        cohort=[r for r in archive['matches'] if r['leagueId']==lid]
        counts=collections.Counter((r['sourceDate'],r['a'].casefold(),r['b'].casefold()) for r in cohort)
        regular=[];other=0
        for r in cohort:
            label=r.get('round') or ''
            match=re.fullmatch(r'(?:Matchday ([1-9]\d*)|([1-9]\d*)\. Round)',label)
            n=int(match.group(1) or match.group(2)) if match else None
            if n is None or n>maxround:
                other+=1;continue
            if counts[(r['sourceDate'],r['a'].casefold(),r['b'].casefold())]!=1:raise ValueError('Duplicate source fixture')
            regular.append({**r,'sourcePhase':'regularSeason','roundNumber':n})
        # Same team twice in one round is ambiguous; the same ordered team
        # pair across distinct rounds can be legitimate in Scotland.
        slots=collections.Counter((r['roundNumber'],t.casefold()) for r in regular for t in (r['a'],r['b']))
        accepted=[r for r in regular if all(slots[(r['roundNumber'],t.casefold())]==1 for t in (r['a'],r['b']))]
        teams={t for r in accepted for t in (r['a'],r['b'])}
        if len(teams)>expected_teams:raise ValueError('Unexpected regular-season roster '+lid)
        expected=expected_teams*maxround//2
        if len(accepted)>expected:raise ValueError('Unexpected regular-season match count')
        completed=sum(r['status']=='completed' for r in accepted)
        ht=sum(r['halfTimeScore'] is not None for r in accepted)
        rows.extend(accepted)
        summary.append(dict(leagueId=lid,sourceRows=l['sourceRows'],accepted=len(accepted),expectedRegularFixtures=expected,teams=len(teams),expectedTeams=expected_teams,completed=completed,halfTime=ht,unscored=len(accepted)-completed,otherPhaseOrUnknown=other,quarantined=len(regular)-len(accepted),invalid=l['invalid'],duplicates=l['duplicate'],sourceSchedulePct=round(100*len(accepted)/expected,2),regularResultPct=round(100*completed/expected,2),halfTimePct=round(100*ht/completed,2) if completed else None))
    if len({r['id'] for r in rows})!=len(rows):raise ValueError('Duplicate IDs')
    data={**archive,'mode':'expandedRegularSeasonSource','matches':rows}
    result=dict(leagues=summary,sourceRows=sum(l['sourceRows'] for l in summary),accepted=sum(l['accepted'] for l in summary),expectedRegularFixtures=sum(l['expectedRegularFixtures'] for l in summary),completed=sum(l['completed'] for l in summary),halfTime=sum(l['halfTime'] for l in summary),unscored=sum(l['unscored'] for l in summary),networkRequests=0,canonicalWrites=0,publicationAuthorized=False,note='Pinned regular-season source only. Unscored past fixtures are missing results, not future games. Playoffs and split phases are excluded. No canonical merge or confirmed Bangkok time.')
    return data,result
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--stage',action='store_true');args=p.parse_args()
    s=ROOT/'data/football-openfootball-expansion-2025-26.json';m=ROOT/'dist/football-league-master.json'
    sb,mb=s.read_bytes(),m.read_bytes();a,r=expand(json.loads(sb),json.loads(mb)['competitions'])
    if s.read_bytes()!=sb or m.read_bytes()!=mb:raise ValueError('Input changed')
    if args.stage:
        path=pathlib.Path(tempfile.mkdtemp(prefix='rallybook-openfootball-expansion-'))/'matches.json.gz'
        b=gzip.compress(json.dumps(a,ensure_ascii=False,separators=(',',':')).encode(),mtime=0);path.write_bytes(b)
        if json.loads(gzip.decompress(path.read_bytes()))!=a:raise ValueError('Readback failed')
        r['stagedFile']=str(path);r['sha256']=hashlib.sha256(b).hexdigest()
    print(json.dumps(r,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
