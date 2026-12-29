"""Season-scoped football roster totals. No career dates inferred from rosters."""
import argparse, datetime as dt, gzip, json, re, time, runpy
from pathlib import Path
from urllib.request import Request,urlopen
from concurrent.futures import ThreadPoolExecutor
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'data/football-profiles/rosters.json.gz'
FIELDS='appearances subIns totalGoals goalAssists totalShots shotsOnTarget yellowCards redCards saves goalsConceded ownGoals'.split()
def read(f):
    with gzip.open(f) as z:return json.load(z)
def parse(doc,team,year):
    meta=doc['team']
    if str(meta['id'])!=team or doc['season']['year']!=year:raise ValueError('Team/season mismatch')
    label=str(meta.get('seasonSummary') or year)
    if not re.fullmatch(str(year)+r'(?:[-/]\d{2,4})?',label):raise ValueError('Team season does not match requested season')
    roster={}
    for p in doc['athletes']:
        pid=str(p['id'])
        if not pid.isdigit() or pid in roster:raise ValueError('invalid or duplicate id')
        stats={s['name']:int(s['value']) for c in p.get('statistics',{}).get('splits',{}).get('categories',[]) for s in c.get('stats',[])
               if s.get('name') in FIELDS and type(s.get('value')) in (int,float) and 0<=s['value']<=1000 and int(s['value'])==s['value']}
        if 'appearances' in stats and stats.get('subIns',0)>stats['appearances']:stats={}
        vals=[stats.get(k) for k in FIELDS] if stats else []
        photo=p.get('headshot',{}).get('href','')
        if not re.fullmatch(r'https://a\.espncdn\.com/i/headshots/soccer/players/full/'+pid+r'\.png',photo):photo=''
        height=p.get('height') or 0
        weight=p.get('weight') or 0
        roster[pid]=[p['displayName'],(p.get('dateOfBirth') or '')[:10],p.get('citizenship'),(p.get('birthPlace') or {}).get('country'),
                     p.get('position',{}).get('abbreviation'),p.get('jersey'), round(height*2.54) if 45<height<90 else None,
                     round(weight*0.453592) if 75<weight<315 else None,photo,vals]
    if len(roster)<11:raise ValueError('incomplete')
    return dict(name=meta['displayName'],season=label,league=doc['season']['displayName'],players=roster)
def collect(depth,limit):
    prev=read(OUT) if OUT.exists() else {}
    keys=read(ROOT/'data/athletes/rosters.json.gz')
    teams=[(k.split('/')[1],k.split('/')[-1],int(v[1])) for k,v in keys.items() if k.startswith('soccer/') and str(v[1]).isdigit()]
    now=dt.date.today()
    jobs=[]
    for step in range(depth):
        for feed,team,yr in sorted(teams,key=lambda t:t[0]!='eng.1'):
            key=f'{feed}/{team}/{yr-step}'
            if key not in prev or (step==0 and (now-dt.date.fromisoformat(prev[key]['checked'])).days>=7):jobs.append(key)
    def fetch(key):
        feed,team,year=key.split('/')
        src=f'https://site.api.espn.com/apis/site/v2/sports/soccer/{feed}/teams/{team}/roster?season={year}'
        try:
            with urlopen(Request(src,headers={'User-Agent':'Rallybook sports archive/1.0'}),timeout=12)as r:d=json.load(r)
            return key,parse(d,team,int(year))|dict(checked=str(now),source=src)
        except Exception as e:print(key,str(e)[:85],flush=True);return key,None
        finally:time.sleep(.18)
    def save():
        OUT.parent.mkdir(parents=True,exist_ok=True)
        OUT.write_bytes(gzip.compress(json.dumps(prev,separators=(',',':'),ensure_ascii=False).encode(),compresslevel=5,mtime=0))
    updates=0
    with ThreadPoolExecutor(max_workers=4)as pool:
        for k,r in pool.map(fetch,jobs[:limit]):
            if r:
                prev[k]=r
                updates+=1
                if updates%120==0:save();print('saved',updates,flush=True)
    if updates:save()
    print('Total',len(prev),'rosters, updated',updates,'of',len(jobs[:limit]),'players',len({p for v in prev.values() for p in v['players']}))
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--depth',type=int,default=1);p.add_argument('--limit',type=int,default=24)
    args=p.parse_args()
    collect(args.depth,args.limit)


def refresh(read_committed):
    """Rotate stale season totals, retaining the entire last good snapshot on failure."""
    key='data/football-profiles/rosters.json.gz'
    raw=read_committed(key)
    if not raw:return {}
    old=json.loads(gzip.decompress(raw))
    policy=json.loads(read_committed('data/sports-source-backoff.json') or b'{}')
    if policy.get('site.api.espn.com',{}).get('retryAfter',0)>time.time():return {}
    teams=json.loads(gzip.decompress(read_committed('data/athletes/rosters.json.gz')))
    now=dt.datetime.now(dt.timezone.utc).date()
    keys=[f"{k.split('/')[1]}/{k.split('/')[-1]}/{v[1]}" for k,v in teams.items()
          if re.fullmatch(r'soccer/[a-z0-9._-]+/teams/[1-9]\d*',k) and str(v[1]).isdigit()]
    career=runpy.run_path(str(ROOT/'scripts/football-career-games.py'))
    marker='data/football-profiles/roster-checkpoint.json'
    prior=career['read'](read_committed,marker)
    if prior.get('next',0)>time.time():return {}
    # Include clubs outside the seven core feeds and activate a new season at rollover.
    archive=career['HISTORY']
    _,clubs=archive['targets'](old,career['read'](read_committed,archive['CLUB_INDEX']),now,career['calendar'])
    for feed,tid in clubs:
        year=now.year-int(not career['calendar'](feed,now.year) and now.month<7)
        keys.append(f'{feed}/{tid}/{year}')
    keys=sorted(set(keys))
    if not keys:return {}
    start=prior.get('cursor',0)%len(keys)
    changed=False
    attempt=0
    until=int(time.time())+3600
    # Advance even when one provider permanently lacks a particular roster.
    for n in range(len(keys)):
        k=keys[(start+n)%len(keys)]
        if k in old and (now-dt.date.fromisoformat(old[k]['checked'])).days<2:continue
        attempt+=1
        feed,tid,year=k.split('/')
        src=f'https://site.api.espn.com/apis/site/v2/sports/soccer/{feed}/teams/{tid}/roster?season={year}'
        try:
            with urlopen(Request(src,headers={'User-Agent':'Rallybook sports archive/1.0'}),timeout=9)as r:doc=json.load(r)
            item=parse(doc,tid,int(year))
            previous=old.get(k,{}).get('players',{})
            if previous:
                # An incomplete snapshot cannot erase a previously confirmed player.
                if any(p[-1] and p[-1][0] and (pid not in item['players'] or
                       not item['players'][pid][-1] or item['players'][pid][-1][0] is None)
                       for pid,p in previous.items()):
                    raise ValueError('unconfirmed removal')
            old[k]=item|dict(source=src,checked=str(now));changed=True
        except Exception as exc:
            if getattr(exc,'code',0) in (401,403,429,503):
                until=career['backoff'](exc,int(time.time()))
                break
        if attempt>=5:break
    if not attempt:return {}
    result={marker:json.dumps({'cursor':(start+n+1)%len(keys),'next':until},sort_keys=True).encode()}
    if changed:result[key]=gzip.compress(json.dumps(old,separators=(',',':'),ensure_ascii=False).encode(),compresslevel=5,mtime=0)
    return result
