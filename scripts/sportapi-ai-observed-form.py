"""Private football form from observed SportAPI.ai final scores only.
No network requests, no canonical merge, no assumed full historical coverage.
"""
import datetime as dt
import pathlib
import runpy
from collections import Counter, defaultdict
ROOT=pathlib.Path(__file__).resolve().parents[1]
M=runpy.run_path(str(ROOT/'scripts/sportapi-ai-private-fixtures.py'))
OUT=ROOT/'data/sportapi-ai-observed-form.json'
WINDOWS=(5,10,15,20,25)

def instant(raw):
    try:
        value=dt.datetime.fromisoformat(raw)
        return value if value.utcoffset() is not None else None
    except (TypeError,ValueError):
        return None

def eligible_results(history,stamp):
    candidates=[]
    counts=Counter()
    # Count all observed IDs before filtering, so ambiguous identities never
    # become unique just because a conflicting row fails a later check.
    for date,doc in history.get('days',{}).items():
        if not isinstance(doc,dict):continue
        checked=instant(doc.get('checkedAt'))
        for row in doc.get('matches',[]):
            if not isinstance(row,dict):continue
            mid=row.get('id')
            if isinstance(mid,str):counts[mid]+=1
            candidates.append((date,checked,row))
    valid=[]
    for date,checked,r in candidates:
        mid=r.get('id');teams=r.get('sourceTeamIds');lid=r.get('sourceLeagueId')
        kickoff=instant(r.get('start'));score=r.get('score')
        if not isinstance(mid,str) or counts[mid]!=1 or r.get('provider')!='SportAPI.ai':continue
        if r.get('sourceDate')!=date or r.get('status')!='completed' or r.get('sourceStatus')!='FT':continue
        # Exclude extra time and penalties because regulation-time W/D/L
        # cannot safely be inferred from the retained final-score fields.
        if not checked or not kickoff or not kickoff<=checked<=stamp:continue
        if kickoff.astimezone(M['ZoneInfo']('Europe/Berlin')).date().isoformat()!=date:continue
        if type(lid) is not int or lid<=0 or not isinstance(teams,list) or len(teams)!=2:continue
        if not all(type(x) is int and x>0 for x in teams) or teams[0]==teams[1]:continue
        if not isinstance(score,list) or len(score)!=2 or not all(type(x) is int and 0<=x<=100 for x in score):continue
        if not all(isinstance(r.get(k),str) and r[k].strip() for k in ('competition','a','b')):continue
        valid.append((kickoff,r))
    return sorted(valid,key=lambda v:(v[0],v[1]['id']),reverse=True)

def summarize(rows,requested):
    chosen=rows[:requested]
    n=len(chosen)
    w=sum(a>b for _,a,b in chosen)
    d=sum(a==b for _,a,b in chosen)
    gf=sum(a for _,a,b in chosen);ga=sum(b for _,a,b in chosen)
    return {'requested':requested,'observed':n,'sampleFull':n==requested,
            'wins':w if n else None,'draws':d if n else None,'losses':n-w-d if n else None,
            'goalsFor':gf if n else None,'goalsAgainst':ga if n else None,
            'goalDifference':gf-ga if n else None,'winPct':round(100*w/n,2) if n else None,
            'latestKickoff':chosen[0][0].isoformat() if n else None,
            'earliestKickoff':chosen[-1][0].isoformat() if n else None}

def head_to_head(results):
    """Same league, unordered source team pair, explicit venue orientation."""
    pairs=defaultdict(lambda: {'all':[],'aHome':[],'bHome':[]})
    labels={}
    for start,r in results:
        home,away=r['sourceTeamIds']
        a,b=sorted((home,away))
        key=(r['sourceLeagueId'],a,b)
        flip=home!=a
        labels.setdefault(key,{'competition':r['competition'],
            'a':r['b'] if flip else r['a'],'b':r['a'] if flip else r['b']})
        ga,gb=(r['score'][1],r['score'][0]) if flip else r['score']
        pairs[key]['all'].append((start,ga,gb))
        pairs[key]['bHome' if flip else 'aHome'].append((start,ga,gb))
    out=[]
    for (lid,a,b),scopes in sorted(pairs.items()):
        out.append({'sourceLeagueId':lid,'sourceTeamIds':[a,b],**labels[(lid,a,b)],
                    'perspective':'first sourceTeamId (A); not necessarily current home team',
                    'scopes':{scope:{str(n):summarize(rows,n) for n in WINDOWS}
                              for scope,rows in scopes.items()}})
    return out

def build(history,stamp):
    teams=defaultdict(lambda: {'all':[],'home':[],'away':[]})
    labels={}
    results=eligible_results(history,stamp)
    for start,r in results:
        lid=r['sourceLeagueId']
        for i,tid in enumerate(r['sourceTeamIds']):
            key=(lid,tid)
            labels.setdefault(key,{'competition':r['competition'],'team':r['a' if i==0 else 'b']})
            v=(start,r['score'][i],r['score'][1-i])
            teams[key]['all'].append(v)
            teams[key]['home' if i==0 else 'away'].append(v)
    out=[]
    for (lid,tid),scopes in sorted(teams.items()):
        out.append({'sourceLeagueId':lid,'sourceTeamId':tid,**labels[(lid,tid)],
                    'scopes':{scope:{str(n):summarize(rows,n) for n in WINDOWS} for scope,rows in scopes.items()}})
    return {'provider':'SportAPI.ai','computedAt':stamp.isoformat(),
            'scope':'observed regulation-time final scores only; incomplete history, not necessarily consecutive matches',
            'sourceDays':len(history.get('days',{})),'eligibleMatches':len(results),'teams':out,
            'headToHead':head_to_head(results)}

def main():
    if not M['enabled']():return
    stamp=dt.datetime.now(dt.timezone.utc)
    history=M['read'](M['RESULTS'],{'days':{}})
    # Retention applied locally; do not alter source archive here.
    M['prune_results'](history,stamp)
    M['save'](OUT,build(history,stamp))
    print('SportAPI.ai private observed form regenerated',flush=True)

if __name__=='__main__':main()
