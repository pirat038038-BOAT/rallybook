"""Read-only team/player appearance directory from retained football archives."""
import argparse,datetime as dt,gzip,json,pathlib,re,runpy
from collections import Counter,defaultdict
ROOT=pathlib.Path(__file__).resolve().parents[1]
S=runpy.run_path(str(ROOT/'scripts/refresh-football-summaries.py'))
H=runpy.run_path(str(ROOT/'scripts/football-history-windows.py'))
def identifier(v):return isinstance(v,str) and bool(re.fullmatch(r'[1-9][0-9]*',v))
def label(v):return isinstance(v,str) and bool(v.strip())
def directory(rows,now):
    ids=Counter(r.get('id') for r in rows if isinstance(r,dict) and isinstance(r.get('id'),str))
    teams={};players={};stats=Counter()
    for r in rows:
        if not isinstance(r,dict) or not isinstance(r.get('id'),str) or ids[r['id']]!=1 or r.get('sourceConflicts') or r.get('supplemental') or r.get('kickoffConfirmed') is False:
            stats['excludedIdentity']+=1;continue
        bound=S['binding'](r)
        if not bound or H['start_time'](r) is None or not all(label(r.get(k)) for k in ('a','b')):
            stats['excludedNonESPNOrFinal']+=1;continue
        kick=S['timestamp'](r['start'])
        if kick>=now.timestamp():stats['excludedFuture']+=1;continue
        gender=r.get('gender') if r.get('gender') in ('men','women','mixed') else 'unknown'
        # Do not combine unknown gender IDs with confirmed gender IDs.
        for i,tid in enumerate(bound['teamIds']):
            key='ESPN|'+gender+'|'+tid
            t=teams.setdefault(key,{'provider':'ESPN','teamId':tid,'gender':gender,'names':set(),'leagues':set(),'observedMatches':0})
            t['names'].add(r[('a','b')[i]]);t['observedMatches']+=1
            if label(r.get('competition')):t['leagues'].add(r['competition'])
        stats['teamBoundMatches']+=1
        m=r.get('matchMetadata')
        if not isinstance(m,dict) or m.get('provider')!='ESPN' or m.get('eventId')!=bound['id'].removeprefix('espn-football-') or m.get('teamIds')!=bound['teamIds'] or m.get('start')!=bound['start'] or m.get('homeAwayVerified') is not True:continue
        checked=S['timestamp'](m.get('lineupCheckedAt',m.get('checkedAt')))
        source=m.get('lineupSource',m.get('source'))
        if checked is None or not kick<=checked<=now.timestamp() or not isinstance(source,str) or not source.startswith(('https://site.api.espn.com/','https://www.espn.com/')):continue
        groups=m.get('lineups')
        if not isinstance(groups,list) or not groups or not all(isinstance(g,dict) and g.get('teamId') in bound['teamIds'] and isinstance(g.get('players'),list) for g in groups):continue
        groupids=[g['teamId'] for g in groups]
        if len(set(groupids))!=len(groupids):continue
        seen=set();observations=[];valid=True
        for g in groups:
            for p in g['players']:
                if not isinstance(p,dict) or not identifier(p.get('id')) or not label(p.get('name')) or p['id'] in seen:
                    valid=False;break
                seen.add(p['id']);observations.append((g['teamId'],p))
            if not valid:break
        if not valid or not observations:stats['invalidLineups']+=1;continue
        stats['lineupBoundMatches']+=1
        for tid,p in observations:
            key='ESPN|'+gender+'|'+p['id']
            entry=players.setdefault(key,{'provider':'ESPN','playerId':p['id'],'gender':gender,'names':set(),'observedTeamIds':set(),'rosterObservations':0,'confirmedStarts':0,'firstObservedDate':r['date'],'lastObservedDate':r['date']})
            entry['names'].add(p['name']);entry['observedTeamIds'].add(tid);entry['rosterObservations']+=1;entry['confirmedStarts']+=int(p.get('starter') is True)
            entry['firstObservedDate']=min(entry['firstObservedDate'],r['date']);entry['lastObservedDate']=max(entry['lastObservedDate'],r['date'])
    def clean(d):return {k:{f:sorted(v) if isinstance(v,set) else v for f,v in x.items()} for k,x in sorted(d.items())}
    return {'checkedAt':now.isoformat(),'archiveRows':len(rows),'stats':dict(stats),'teamCount':len(teams),'playerCount':len(players),'teams':clean(teams),'players':clean(players),'networkRequests':0,'basis':'ESPN native IDs and exact match-bound final roster observations; roster membership is not proof of minutes played or current club. Unknown gender remains separate. No cross-provider aliases or inferred biographical fields.'}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--summary',action='store_true');a=p.parse_args()
    doc=json.loads(gzip.decompress((ROOT/'dist/sports-detail/football/history.json.gz').read_bytes()))
    if doc.get('sport')!='football' or not isinstance(doc.get('matches'),list):raise ValueError('invalid archive')
    r=directory(doc['matches'],dt.datetime.now(dt.timezone.utc))
    if a.summary:r={k:v for k,v in r.items() if k not in ('teams','players')}
    print(json.dumps(r,ensure_ascii=False))
if __name__=='__main__':main()
