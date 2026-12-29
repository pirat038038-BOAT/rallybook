"""Small aggregate research supplement. Credit Hudl StatsBomb Open Data in every view."""
from pathlib import Path
import gzip,json,re,urllib.request,time,concurrent.futures
from urllib.error import HTTPError
ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/'data/football-profiles'
URL="https://raw.githubusercontent.com/statsbomb/open-data/master/data/"
ALIASES={'FC Heidenheim':'1. FC Heidenheim 1846','FC Köln':'FC Cologne','FSV Mainz 05':'Mainz','Union Berlin':'1. FC Union Berlin',
         'Darmstadt 98':'SV Darmstadt 98','Wolfsburg':'VfL Wolfsburg','Augsburg':'FC Augsburg',
         'Bochum':'VfL Bochum','Hoffenheim':'TSG Hoffenheim','Heidenheim':'1. FC Heidenheim 1846',
         'Freiburg':'SC Freiburg','Stuttgart':'VfB Stuttgart','Köln':'FC Cologne'}


def fetch(path):
    req=urllib.request.Request(URL+path,headers={'User-Agent':'Rallybook football research'})
    with urllib.request.urlopen(req,timeout=22) as r:
        return json.loads(r.read(12_000_000))


def vectors(events,teams,score):
    """xA uses shot-linked passes. PPDA excludes pressures and keeper actions."""
    values=[dict(xg=0,xa=0,p=0,d=0) for _ in teams]
    shots={}
    goals=[0,0]
    if len(set(teams))!=2 or not events or events[-1].get('type',{}).get('name')!='Half End':
        return
    if not any(e['period']>=2 and e.get('type',{}).get('name')=='Half End' for e in events):return
    for e in events:
        if e['period']>4:continue
        tid=e['team']['id']
        i=teams.index(tid)
        kind=e['type']['name']
        b=e.get('shot') or {}
        if kind=='Shot':
            x=b.get('statsbomb_xg')
            if type(x) not in (float,int) or not 0<=x<=1:return
            if e['id'] in shots:return
            shots[e['id']]=(i,x)
            values[i]['xg']+=x
            if b.get('outcome',{}).get('name')=='Goal':goals[i]+=1
        if kind=='Own Goal For':goals[i]+=1
        if not e.get('location'):continue
        x=e['location'][0]
        if kind=='Pass' and x<=72:values[1-i]['p']+=1
        if x>=48 and (kind in ('Interception','Foul Committed') or
                kind=='Duel' and e.get('duel',{}).get('type',{}).get('name')=='Tackle'):
            values[i]['d']+=1
    if goals!=score or not shots:return
    credited=set()
    for e in events:
        if e['period']>4:continue
        sid=(e.get('pass') or {}).get('assisted_shot_id')
        if sid in shots and sid not in credited:
            i,x=shots[sid]
            if e['team']['id']==teams[i]:
                values[i]['xa']+=x
                credited.add(sid)
    return [dict(xg=round(v['xg'],3),xa=round(v['xa'],3),xga=round(values[1-i]['xg'],3),
                 ppda=round(v['p']/v['d'],2) if v['d'] else None) for i,v in enumerate(values)]


def read_match(pair):
    feed,g=pair
    n=g['match_id']
    if type(n)!=int:return
    names=[re.sub(' (Women|WFC|LFC|W|FCW)$','',g[k+'_team'][k+'_team_name']) for k in ('home','away')]
    teams=[g[k+'_team'][k+'_team_id'] for k in ('home','away')]
    score=[g['home_score'],g['away_score']]
    try:
        time.sleep(.4)
        v=vectors(fetch('events/'+str(n)+'.json'),teams,score)
        if v:return [n,feed,g['match_date'],*[ALIASES.get(x,x) for x in names],score,v]
    except HTTPError as e:
        if e.code in (401,403,429):raise
    except (ValueError,KeyError,IndexError,OSError):pass


def collect():
    result=[]
    for feed,route in [('eng.w.1','37/281'),('ger.1','9/281'),('eng.1','2/27')]:
        games=fetch('matches/'+route+'.json')
        with concurrent.futures.ThreadPoolExecutor(3) as pool:
            result.extend(x for x in pool.map(read_match,[(feed,g) for g in games]) if x)
        print(feed,len(games),len(result),flush=True)
    path=DATA/'event-metrics.json.gz'
    if result and (not path.exists() or len(result)>=len(json.load(gzip.open(path)))):
        path.write_bytes(gzip.compress(json.dumps(result,ensure_ascii=False,separators=(',',':')).encode(),mtime=0))


if __name__=='__main__':collect()
