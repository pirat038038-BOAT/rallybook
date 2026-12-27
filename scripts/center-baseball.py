"""Read public Stats API schedules and season participants outside MLB.
Retain provider IDs through postponements. Season players are not starters.
"""
from collections import defaultdict
from datetime import datetime,timezone,timedelta
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.error import HTTPError
import argparse,gzip,json,os,time,re

ROOT=Path(__file__).resolve().parents[1]
PATH=ROOT/'dist/center-feeds/BS-minors.json.gz'
BASE='https://statsapi.mlb.com/api/v1/'
TZ=timezone(timedelta(hours=7))
UTC=timezone.utc
SPORTS=(17,51,11,12,13,14,16,23,22,31,509,6005)
EXCLUDE={103,104,107,5468,587,6044,6079,590}
COUNTRY={119:'USA',130:'Dominican Republic',131:'Dominican Republic',132:'Mexico',133:'Puerto Rico',
         135:'Venezuela',162:'World',595:'Australia',160:'World',508:'World',420:'Japan',
         125:'Mexico',442:'USA / Canada',6045:'USA / Canada',126:'USA / Canada',117:'USA / Canada'}
NAMES={131:'LIDOM',133:'LBPRC',595:'ABL',132:'Liga Mexicana del Pacifico'}
FIELDS='dates,games,gameDate,gameType,gamePk,season,gameNumber,seriesDescription,status,abstractGameState,detailedState,startTimeTBD,teams,home,away,score,team,id,name,venue,linescore,innings,num,runs,hits,errors,league,sport,location,city,country,state,address1,address2,postalCode,currentInning,inningState'
def now():return datetime.now(UTC)
def iso(d):return d.astimezone(UTC).isoformat(timespec='seconds').replace('+00:00','Z')
def safe(v):
    return v.strip() if isinstance(v,str) and not re.search('[<>\\x00-\\x1f]',v) and len(v)<180 else ''
def nat(v):
    if type(v) is int and 0<=v<1000:return v

class Reader:
    def __init__(self,seconds):
        self.end=time.monotonic()+seconds
        self.blocked=False
    def read(self,path):
        if self.blocked or time.monotonic()>=self.end:return {}
        try:
            with urlopen(Request(BASE+path,headers={'User-Agent':'Rallybook/1.0','Accept':'application/json'}),timeout=15) as r:
                if not r.geturl().startswith(BASE):raise ValueError('redirect')
                raw=r.read(36_000_001)
            if len(raw)>36_000_000:raise ValueError('too large')
            data=json.loads(raw)
            if not isinstance(data,dict):raise ValueError('wrong format')
            return data
        except (OSError,ValueError,HTTPError) as err:
            if isinstance(err,HTTPError) and err.code in (401,403,429):self.blocked=True
            print('Stats API deferred',path[:68],str(err)[:75],flush=True)
            return {}
        finally:time.sleep(.28)

def club(t):
    if not isinstance(t.get('id'),int):return
    name=safe(t.get('name'))
    if not name or name.upper() in ('TBA','TBD','UNKNOWN','WINNER','LOSER') or re.match(r'^(?:Winner|Loser) (?:of |Game |Pool )',name,re.I):return
    v=t.get('venue') or {}
    loc=v.get('location') or {}
    address=', '.join(filter(None,(safe(loc.get(k)) for k in ('address1','address2','city','state','postalCode'))))
    facts=dict(id=str(t['id']),fullName=name,city=safe(loc.get('city')),country=safe(loc.get('country')),stadium=safe(v.get('name')),venueAddress=address)
    return {k:x for k,x in facts.items() if x}

def decode(g,stamp):
    sides=[g['teams'][side] for side in ('home','away')]
    teams=[r['team'] for r in sides]
    profiles=[club(t) for t in teams]
    if not all(profiles) or profiles[0]['id']==profiles[1]['id']:return
    league=teams[0]['league']
    lid=league['id']
    sid=teams[0]['sport']['id']
    if lid!=teams[1]['league']['id'] or sid not in SPORTS or lid in EXCLUDE:return
    name=NAMES.get(lid,safe(league['name']))
    if not name or not str(g.get('gamePk','')).isdigit():return
    kind=g['gameType']
    if kind not in ('R','F','D','L','W','C','P'):return
    start=datetime.fromisoformat(g['gameDate'].replace('Z','+00:00'))
    season=str(g['season'])
    if not start.tzinfo or not season.isdigit() or abs(int(season)-start.year)>1:return
    state=g['status']
    what=state.get('detailedState')
    score=None
    status='unconfirmed'
    if what in ('Postponed','Suspended','Cancelled','Canceled'):
        status='cancelled' if what.startswith('Cancel') else 'postponed'
    elif state['abstractGameState']=='Final' and what in ('Final','Game Over','Completed Early','Completed Early: Rain','Final: Tied') and start<=stamp:
        status='completed'
    elif state['abstractGameState']=='Live' and start<=stamp<start+timedelta(hours=10):status='live'
    elif state['abstractGameState']=='Preview' and start>stamp and not state.get('startTimeTBD'):status='scheduled'
    if status in ('completed','live'):
        score=[nat(r.get('score')) for r in sides]
        if None in score:status='unconfirmed';score=None
    home,away=profiles
    location=COUNTRY.get(lid) or ('World' if sid in (51,509,6005) else 'Japan' if sid==31 else 'USA')
    row=dict(id='mlbstats-'+str(g['gamePk']),a=home['fullName'],b=away['fullName'],aId=home['id'],bId=away['id'],
             date=start.astimezone(TZ).date().isoformat(),start=iso(start),checkedAt=iso(stamp),status=status,
             competition=name,country=location,season=season,provider='MLB Stats API',
             source=BASE+'game/'+str(g['gamePk'])+'/boxscore',score=score,leagueId=str(lid),
             stage=safe(g.get('seriesDescription')),homeAwayVerified=sid not in (51,509,6005) and lid!=162,
             sportId=sid,stadium=safe((g.get('venue') or {}).get('name')))
    if sid not in (51,509,6005) and lid!=162 and kind in ('D','L','W','P'):row['knockout']=True
    game=g.get('linescore') or {}
    ps=[]
    for i,inning in enumerate(game.get('innings') or []):
        if inning.get('num')!=i+1:ps=[];break
        runs=[nat(inning.get(k,{}).get('runs')) for k in ('home','away')]
        if None in runs:ps=[];break
        ps.append(runs)
    if score is not None and ps and [sum(p[i] for p in ps) for i in (0,1)]==score:row['periods']=ps
    if score is not None:
        for key in ('hits','errors'):
            pair=[nat((game.get('teams',{}).get(k) or {}).get(key)) for k in ('home','away')]
            if None not in pair:row.setdefault('stats',{})[key]=pair
    return row,profiles

def store(path,data):
    payload=gzip.compress(json.dumps(data,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode(),compresslevel=6,mtime=0)
    if len(payload)>17_000_000:raise ValueError('Stats API feed full')
    path.parent.mkdir(exist_ok=True,parents=True)
    tmp=path.with_suffix('.tmp')
    tmp.write_bytes(payload)
    os.replace(tmp,path)

def collect(full):
    reader=Reader(480 if full else 82)
    old=json.loads(gzip.decompress(PATH.read_bytes())) if PATH.exists() else {}
    games={g['id']:g for g in old.get('matches',[])}
    clubs=old.get('teams',{})
    t=now()
    today=t.astimezone(TZ).date()
    year=today.year
    step=t.toordinal()*24+t.hour
    observed=set()
    def schedule(query):
        path='schedule?'+query+'&hydrate=team,linescore&fields='+FIELDS
        data=reader.read(path)
        stamp=now()
        n=0
        for date in data.get('dates',[]):
            for g in date.get('games',[]):
                try:parsed=decode(g,stamp)
                except (KeyError,TypeError,ValueError,AttributeError,IndexError):continue
                if not parsed:continue
                m,teams=parsed
                saved=games.get(m['id'])
                if saved:
                    if any(m[k]!=saved[k] for k in ('aId','bId','leagueId','season')):continue
                    if saved['status']=='completed' and (m['status']!='completed' or m['score']!=saved['score']):continue
                    if m['score']==saved['score']:
                        for k in ('stats','periods'):
                            if k in saved and k not in m:m[k]=saved[k]
                games[m['id']]=m
                for f in teams:
                    key=f['fullName']
                    if key not in clubs or clubs[key]['id']==f['id']:clubs[key]={**clubs.get(key,{}),**f}
                n+=1;observed.add(m['id'])
        print(query,n,flush=True)
    plan=[(sid,year)for sid in SPORTS]
    if full:
        plan.extend((sid,year+1)for sid in (11,12,13,14,16,17,23))
        plan.extend((sid,year-1)for sid in (17,51,23))
    else:
        schedule('sportId='+','.join(map(str,SPORTS))+'&startDate='+str(today-timedelta(days=3))+'&endDate='+str(today+timedelta(days=15)))
        sid=SPORTS[step%len(SPORTS)]
        plan=[(sid,year),(sid,year+1 if today.month>8 and (step//len(SPORTS))%2 else year-1)]
    for sid,yr in plan:
        if reader.blocked or time.monotonic()>reader.end:break
        schedule('sportId='+str(sid)+'&season='+str(yr))
        scoped={g[k+'Id']:g[k] for g in games.values() if g.get('sportId')==sid and g['season']==str(yr) for k in ('a','b')}
        if not scoped or yr!=year:continue
        people=reader.read('sports/'+str(sid)+'/players?season='+str(yr)+'&fields=people,id,fullName,currentTeam,primaryNumber,primaryPosition,abbreviation')
        group=defaultdict(dict)
        for p in people.get('people') or []:
            tid=str((p.get('currentTeam') or {}).get('id'))
            if tid not in scoped or not safe(p.get('fullName')) or not p.get('id'):continue
            group[tid][p['id']]=dict(id=str(p['id']),name=safe(p['fullName']),number=safe(p.get('primaryNumber')),position=safe((p.get('primaryPosition') or {}).get('abbreviation')))
        for tid,players in group.items():
            c=clubs.get(scoped[tid])
            if c and c['id']==tid and len(players)>=5:
                c.update(rosterSeason=str(yr),roster=list(players.values()))
    if not observed:
        if games:return
        raise ValueError('No records')
    retained=sorted(games.values(),key=lambda g:(g['start'],g['id']))
    store(PATH,dict(sport='BS',checkedAt=iso(now()),matches=retained,teams=clubs))
    print('Stats API',len(retained),'games',len(clubs),'teams',sum(len(t.get('roster',[])) for t in clubs.values()),'player entries')
if __name__=='__main__':
    cli=argparse.ArgumentParser()
    mode=cli.add_mutually_exclusive_group(required=True)
    mode.add_argument('--refresh',action='store_true')
    mode.add_argument('--backfill',action='store_true')
    collect(cli.parse_args().backfill)
