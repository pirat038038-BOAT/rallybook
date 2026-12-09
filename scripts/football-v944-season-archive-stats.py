"""Season-specific observed football archive statistics, not official league standings."""
import argparse,datetime as dt,gzip,json,pathlib,re,runpy
from collections import Counter
ROOT=pathlib.Path(__file__).resolve().parents[1]
H=runpy.run_path(str(ROOT/'scripts/football-history-windows.py'))
# Only explicitly reviewed ESPN domestic league feeds. Season year comes
# from the stored source context, not a guessed calendar-year boundary.
FEEDS={'soccer/eng.1':'English Premier League','soccer/eng.2':'English League Championship','soccer/eng.3':'English League One','soccer/eng.4':'English League Two','soccer/esp.1':'Spanish La Liga','soccer/esp.2':'Spanish La Liga 2','soccer/ger.1':'German Bundesliga','soccer/ger.2':'German 2. Bundesliga','soccer/ita.1':'Italian Serie A','soccer/ita.2':'Italian Serie B','soccer/fra.1':'French Ligue 1','soccer/fra.2':'French Ligue 2','soccer/ned.1':'Dutch Eredivisie','soccer/ned.2':'Dutch Eerste Divisie','soccer/por.1':'Portuguese Primeira Liga','soccer/tur.1':'Turkish Super Lig','soccer/bra.1':'Brazilian Serie A','soccer/jpn.1':'Japanese J1 League'}
def season_scope(r):
    if r.get('provider')!='ESPN' or r.get('gender') not in ('men','',None):return None
    keys=r.get('tableKeys')
    if not isinstance(keys,list) or not keys:return None
    valid=set()
    for k in keys:
        if not isinstance(k,str):return None
        m=re.fullmatch(r'ESPN\|(soccer/[a-z0-9._-]+)\|([0-9]{4})',k)
        if not m or m[1] not in FEEDS:return None
        year=int(m[2]);day=H['day'](r.get('date'))
        if not day or year not in (day.year,day.year-1):return None
        valid.add((m[1],year))
    if len(valid)!=1:return None
    feed,year=next(iter(valid))
    # Exact native team IDs stay separate from inferred cross-source IDs.
    if not all(re.fullmatch(r'[1-9][0-9]*',str(r.get(k))) for k in ('aId','bId')) or str(r['aId'])==str(r['bId']):return None
    return feed,year
def build(rows,before):
    a=H['Archive'](rows)
    stats=Counter();teams={}
    def add(feed,year,gender,tid,name,scope,winner,goals,against):
        key=(feed,year,gender,tid)
        t=teams.setdefault(key,{'provider':'ESPN','feed':feed,'league':FEEDS[feed],'seasonYear':year,'gender':gender,'teamId':tid,'names':set(),'scopes':{}})
        if isinstance(name,str) and name.strip():t['names'].add(name)
        s=t['scopes'].setdefault(scope,dict(played=0,wins=0,draws=0,losses=0,goalsFor=0,goalsAgainst=0))
        s['played']+=1;s[winner]+=1;s['goalsFor']+=goals;s['goalsAgainst']+=against
    for r in rows:
        if not isinstance(r,dict) or r.get('id') not in a.accepted_ids:continue
        if H['day'](r['date'])>=before:stats['excludedCutoff']+=1;continue
        scope=season_scope(r)
        if not scope:stats['excludedUnverifiedSeasonScope']+=1;continue
        # Exclude inconsistent score/winner (e.g. penalties or administrative
        # outcomes). Observed goals are stored final scores, not official GF.
        g,h=map(int,r['score']);winner=1 if g>h else 2 if h>g else 'draw'
        if r['winner']!=winner:stats['excludedScoreWinnerMismatch']+=1;continue
        feed,year=scope;gender=r.get('gender') or 'unknown'
        for i,(gf,ga) in enumerate(((g,h),(h,g))):
            outcome='wins' if gf>ga else 'losses' if gf<ga else 'draws'
            tid=str(r[('aId','bId')[i]]);name=r.get(('a','b')[i])
            for view in ('overall',('home','away')[i]):add(feed,year,gender,tid,name,view,outcome,gf,ga)
        stats['acceptedSeasonMatches']+=1
    out=[]
    for _,t in sorted(teams.items()):
        t['names']=sorted(t['names'])
        for scope in ('overall','home','away'):
            s=t['scopes'].setdefault(scope,dict(played=0,wins=0,draws=0,losses=0,goalsFor=0,goalsAgainst=0))
            s['goalDifference']=s['goalsFor']-s['goalsAgainst']
        out.append(t)
    return {'beforeDate':before.isoformat(),'archiveRows':len(rows),'archiveIntegrity':dict(a.integrity),'stats':dict(stats),'teamSeasonRows':len(out),'leagueSeasonCount':len({(t['feed'],t['seasonYear']) for t in out}),'teams':out,'networkRequests':0,'basis':'Observed archive only, explicit ESPN league/season keys and native team IDs, matches strictly before Bangkok cutoff date. Not official full-season standings; designated home/away, not venue location; unknown gender separate.'}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--before',required=True);p.add_argument('--summary',action='store_true');args=p.parse_args()
    doc=json.loads(gzip.decompress((ROOT/'dist/sports-detail/football/history.json.gz').read_bytes()))
    if doc.get('sport')!='football' or not isinstance(doc.get('matches'),list):raise ValueError('invalid archive')
    r=build(doc['matches'],dt.date.fromisoformat(args.before))
    if args.summary:r.pop('teams')
    print(json.dumps(r,ensure_ascii=False))
if __name__=='__main__':main()
