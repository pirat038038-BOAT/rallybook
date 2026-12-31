"""American Soccer Analysis public MLS game, shot model and minutes tables.
Only accredited match data is stored. Identify players by exact normalized
name, date of birth and club, never assign XI positions from minutes.
"""
from collections import Counter,defaultdict
from datetime import datetime,timedelta,timezone
import gzip,json,math,re,time,unicodedata,urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT=Path(__file__).resolve().parents[1]
DIR='data/football-profiles/'
FILE=DIR+'asa.json.gz'
CHECK=DIR+'asa-check.json'
BASE='https://app.americansocceranalysis.com/api/v1/mls/'
UTC=timezone.utc
ALIASES={'Los Angeles FC':'LAFC','Portland Timbers FC':'Portland Timbers',
         'Vancouver Whitecaps FC':'Vancouver Whitecaps','New York Red Bulls':'Red Bull New York'}
def norm(s):
    return ''.join(x for x in unicodedata.normalize('NFKD',s or '').casefold() if x.isalnum())
def pack(rows):
    return gzip.compress(json.dumps(rows,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode(),mtime=0)
def number(v):
    return type(v) in (int,float) and math.isfinite(v) and 0<=v<=40

def read_season(load,y,teams,players):
    games=load('games',y)
    stats=load('teams/xgoals',y)
    detail=[]
    for pos in (0,10000,20000):
        chunk=load('players/xgoals',y,pos)
        detail.extend(chunk)
        if len(chunk)<10000:break
    else:raise ValueError('Truncated player data')
    reports=defaultdict(dict)
    seen=set()
    for p in stats:
        k=p['game_id'],p['team_id']
        if k in seen:raise ValueError('Duplicate match stats')
        seen.add(k)
        reports[k[0]][k[1]]=p
    people=defaultdict(list)
    seen=set()
    for p in detail:
        k=p['game_id'],p['player_id']
        if k in seen:raise ValueError('Overlapping player pages')
        seen.add(k)
        if p['player_id'] in players:people[k[0]].append(p)
    rows={}
    for game in games:
        gid=game['game_id']
        if game['status']!='FullTime' or str(game['season_name'])!=str(y):continue
        if not re.fullmatch('[A-Za-z0-9]+',gid) or gid in rows:raise ValueError('Invalid event ID')
        dt=datetime.strptime(game['date_time_utc'],'%Y-%m-%d %H:%M:%S UTC').replace(tzinfo=UTC)
        if dt>=datetime.now(UTC):continue
        sides=[game['home_team_id'],game['away_team_id']]
        scores=[game['home_score'],game['away_score']]
        if len(set(sides))!=2 or set(sides)!=set(reports[gid]) or not all(t in teams for t in sides):continue
        if not all(type(n)is int and 0<=n<=30 for n in scores):continue
        pair=[reports[gid][s] for s in sides]
        if any(p['goals_for']!=scores[i] or p['goals_against']!=scores[1-i] or
               not number(p['xgoals_for']) or p['xgoals_against']!=pair[1-i]['xgoals_for'] for i,p in enumerate(pair)):continue
        team_stats=[round(p['xgoals_for'],3)for p in pair]
        lineup=[]
        for p in people[gid]:
            minutes=p.get('minutes_played')
            if p['team_id'] not in sides or type(minutes)is not int or not 0<minutes<=160:continue
            xg,xa=p.get('xgoals'),p.get('xassists')
            lineup.append([p['player_id'],sides.index(p['team_id']),minutes,
                           round(xg,3) if number(xg)else None,round(xa,3)if number(xa)else None])
        rows[gid]=[dt.isoformat(),[teams[s]for s in sides],scores,team_stats,lineup]
    return rows

def fetch(endpoint,year=None,pos=0):
    time.sleep(.45)
    query='' if not year else '?season_name='+str(year)
    if endpoint.endswith('xgoals'):query+='&split_by_games=true'
    if pos:query+='&offset='+str(pos)+'&limit=10000'
    req=urllib.request.Request(BASE+endpoint+query,headers={'User-Agent':'Rallybook football analytics'})
    with urllib.request.urlopen(req,timeout=18)as r:
        data=json.loads(r.read(12_000_000))
    if not isinstance(data,list):raise ValueError('Expected a list')
    return data

def merge(old,load,years):
    names={t['team_id']:t['team_name'] for t in load('teams')}
    players={p['player_id']:[p['player_name'],p['birth_date']] for p in load('players') if p.get('birth_date') and p.get('player_name')}
    if len(players)<500 or len(names)<20:raise ValueError('Missing ASA registry')
    for aid,prior in old.get('players',{}).items():
        if aid in players and (norm(prior[0])!=norm(players[aid][0]) or prior[1]!=players[aid][1]):
            raise ValueError('Changed player identity')
    seasons=dict(old.get('seasons',{}))
    changed=False
    for y in years:
        data=read_season(load,y,names,players)
        previous=seasons.get(str(y),{})
        if not data or not set(previous)<=set(data):continue
        if any(row[:3]!=data[k][:3] or
               not {(p[0],p[1]) for p in row[4]} <= {(p[0],p[1]) for p in data[k][4]}
               for k,row in previous.items()):continue
        if any(data.keys() & rows.keys() for key,rows in seasons.items() if key!=str(y)):continue
        if data!=previous:seasons[str(y)]=data;changed=True
    if not changed:return old
    return dict(players={**old.get('players',{}),**players},seasons=seasons)
def refresh(read_committed):
    now=datetime.now(UTC)
    def read(key):
        try:return read_committed(key)
        except (KeyError,FileNotFoundError):return None
    c=json.loads(read(CHECK)or b'{}')
    day=now.date().isoformat()
    if c.get('day','')>=day:return {}
    y=now.year
    years=[y, y-1-(int(c.get('index',0))%max(1,y-2013))]
    old=json.loads(gzip.decompress(read(FILE)or pack({})))
    out={CHECK:json.dumps(dict(day=day,index=int(c.get('index',0))+1)).encode()}
    try:new=merge(old,fetch,years)
    except (ValueError,OSError,TypeError,KeyError):
        print('Keeping previous ASA match records')
        return out
    if new!=old:out[FILE]=pack(new)
    return out

def apply(reg,data=None):
    if data is None:data=json.load(gzip.open(ROOT/FILE))
    clubs=defaultdict(set)
    for tid,t in reg.teams.items():
        if 'usa.1' in t['feeds'] and tid.isdigit():
            for name in [t['name'],*t.get('aliases',[])]:clubs[norm(name)].add(tid)
    identities=defaultdict(set)
    for pid,person in reg.people.items():
        if not pid.isdigit() or len(reg.births.get(pid,()))!=1:continue
        for t in person['teams']:
            identities[t,norm(person['name']),person.get('dob')].add(pid)
    player_days=defaultdict(set)
    logs={}
    existing_names=set()
    starters=Counter()
    for pid,rows in reg.logs.items():
        for gi,side,stat in rows:
            g=reg.games[gi]
            player_days[pid].add(g['day'])
            if g.get('feed')=='usa.1':
                logs[gi,pid]=(side,stat)
                existing_names.add((gi,side,norm(reg.people[pid]['name'])))
                if stat['role']=='starter':starters[gi,side]+=1
    nearby=defaultdict(set)
    for gi,g in enumerate(reg.games):
        for t in (g['aId'],g['bId']):
            nearby[t,g['day']].add(gi)
    counts=Counter()
    for season,rows in sorted(data.get('seasons',{}).items()):
        for gid,(stamp,names,score,rates,players) in rows.items():
            tids=[clubs[norm(ALIASES.get(n,n))] for n in names]
            if any(len(t)!=1 for t in tids):continue
            tids=[next(iter(t))for t in tids]
            if tids[0]==tids[1]:continue
            start=datetime.fromisoformat(stamp)
            day=start.astimezone(ZoneInfo('Asia/Bangkok')).date()
            days={(day+timedelta(days=i)).isoformat()for i in (-1,0,1)}
            near=set().union(*(nearby.get((t,d),set())for t in tids for d in days))
            if len(near)>1:continue
            if near:
                gi=next(iter(near));g=reg.games[gi]
                if (g.get('feed')!='usa.1' or g.get('season')!=season or [g['aId'],g['bId']]!=tids
                    or g['score']!=score or (g.get('start') and abs((datetime.fromisoformat(g['start'].replace('Z','+00:00'))-start).total_seconds())>5400)):continue
            else:
                gi=len(reg.games)
                g=dict(id='asa-'+gid,day=day.isoformat(),start=stamp,aId=tids[0],bId=tids[1],a=names[0],b=names[1],
                       season=season,feed='usa.1',league='Major League Soccer',score=score,players=[],source=BASE+'games?game_id='+gid)
                if g['id'] in reg.seen:continue
                reg.add(g)
                for t in tids:nearby[t,g['day']].add(gi)
                counts['new']+=1
            stats=g.setdefault('stats',[{},{}])
            if not any('xg' in s for s in stats):
                for i,s in enumerate(stats):s['xg']=rates[i]
                g.setdefault('statsSources',[]).append(['American Soccer Analysis',BASE+'teams/xgoals?game_id='+gid+'&split_by_games=true',['xg']])
                counts['xg']+=1
            g['asa']=gid
            approved=[]
            for aid,side,minutes,xg,xa in players:
                name,birth=data['players'][aid]
                choices=identities.get((tids[side],norm(name),birth),set())
                if len(choices)==1:approved.append((next(iter(choices)),side,minutes,xg,xa))
            unique=Counter(q[0] for q in approved)
            for pid,side,minutes,xg,xa in approved:
                if unique[pid]!=1:continue
                if (gi,pid) in logs:
                    i,s=logs[gi,pid]
                    if side!=i or s['role'] not in ('starter','sub','played'):continue
                else:
                    if not player_days[pid].isdisjoint(days) or starters[gi,side]>=11:continue
                    if (gi,side,norm(reg.people[pid]['name'])) in existing_names:continue
                    s={'role':'played','asaPlayed':True}
                    reg.logs[pid].append([gi,side,s]);player_days[pid].add(g['day'])
                    counts['extra']+=1
                s['asaMinutes']=minutes
                if xg is not None:s['xg']=xg
                if xa is not None:s['xa']=xa
                counts['individual']+=1
    print('American Soccer Analysis',dict(counts),flush=True)
    return counts
