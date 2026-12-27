"""Supplementary public team and individual tournament schedules.

Read only public HTML, including JSON on the TTBL and AiScore tournament
pages. Never execute fetched JavaScript. --backfill seeds past seasons,
--refresh follows current competitions and scheduled rounds.
"""
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
import gzip
import json
from pathlib import Path
import re
import runpy
import time
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'dist/center-feeds'
UTC = timezone.utc
THAI = timezone(timedelta(hours=7))
TTBL = 'https://www.ttbl.de/'
AI = 'https://www.aiscore.com/'
SKIP = (TypeError, ValueError, IndexError, KeyError, AttributeError, OverflowError)
AI_COMP = ('ndkzlszm24agq3z','xvkjds93j1urk93','l6kedsz0drbn75d')

def now():
    return datetime.now(UTC)

def iso(t):
    return t.astimezone(UTC).isoformat(timespec='seconds').replace('+00:00','Z')

def dt(s):
    d = datetime.fromisoformat(s.replace('Z','+00:00'))
    if not d.tzinfo:
        raise ValueError('Timezone required')
    return d.astimezone(UTC)

def clean(v):
    if isinstance(v,str) and len(v)<160 and not re.search(r'[<>\x00-\x1f]|https?://',v):
        return v.strip()
    return ''

def require(condition):
    if not condition:
        raise ValueError('Unconfirmed fixture')

def ident(v):
    require(re.fullmatch('[a-zA-Z0-9_-]{1,64}', str(v or '')))
    return str(v)

def compact(data):
    return {k:v for k,v in data.items() if v not in (None,'',[],{})}

class Feed:
    def __init__(self, sport, full):
        self.full = full
        self.sport = sport
        self.path = OUT / (sport+'-international.json.gz')
        self.doc = json.loads(gzip.decompress(self.path.read_bytes())) if self.path.exists() else {}
        self.rows = {m['id']:m for m in self.doc.get('matches',[])}
        self.teams = self.doc.get('teams',{})
        self.deadline = time.monotonic()+(360 if full else 85)
        self.errors = []
        self.counts = Counter()
        self.defer = dict(self.doc.get('providerBackoff',{}))
        policy = ROOT / 'data/sports-source-backoff.json'
        if policy.exists():
            for name, state in json.loads(policy.read_text()).items():
                if state.get('retryAfter',0)>time.time():
                    self.defer[name] = max(self.defer.get(name,0),state['retryAfter'])

    def read(self, url, parser):
        host = urlsplit(url).hostname
        if self.defer.get(host,0)>time.time() or time.monotonic()>self.deadline:
            return None
        try:
            req = Request(url,headers={'User-Agent':'Rallybook/1.0'})
            with urlopen(req, timeout=12) as response:
                require(response.geturl().startswith('https://'+host+'/'))
                data = response.read(12_000_001)
            require(len(data)<=12_000_000)
            value = parser(data.decode('utf-8'))
            self.counts['successful'] += 1
            return value
        except (OSError,*SKIP) as e:
            if isinstance(e,HTTPError) and e.code in (401,403,429):
                until = time.time()+3600
                raw = e.headers.get('Retry-After','')
                try:
                    until = max(until,time.time()+int(raw) if raw.isdigit() else parsedate_to_datetime(raw).timestamp())
                except SKIP:
                    pass
                self.defer[host] = until
            self.errors.append([url,str(e)[:100]])
            print('Skipped',self.errors[-1],flush=True)
            return None
        finally:
            time.sleep(0.38)

    def add(self, key, provider, url, start, status, score, teams, **fields):
        t = now()
        require(start.tzinfo and fields['competition'] and all(x.get('fullName') for x in teams))
        a,b = teams
        require(a['id']!=b['id'] and a['fullName']!=b['fullName'])
        if status=='completed':
            require(start<=t and score[0]!=score[1] and all(type(n) is int and 0<=n<=4 for n in score))
        elif status=='scheduled':
            require(start>=t-timedelta(minutes=20))
            score = None
        else:
            raise ValueError('Unknown result')
        local = start.astimezone(THAI)
        row = dict(id=key,provider=provider,source=url,start=iso(start),checkedAt=iso(t),
                   date=local.date().isoformat(),time=local.strftime('%H:%M'),status=status,
                   score=score,a=a['fullName'],b=b['fullName'],aId=a['id'],bId=b['id'],**fields)
        old = self.rows.get(key)
        if old:
            require(all(old[k]==row[k] for k in ('aId','bId','provider','competition')))
            if old['status']=='completed':
                require(status=='completed' and old['score']==score)
            if old['start']==row['start']:
                row = {**old,**row}
        self.rows[key] = row
        self.counts['accepted'] += 1
        for team in teams:
            old = self.teams.get(team['fullName'],{})
            if team.get('roster'):
                team = dict(team,rosterSeason=fields['season'])
            if old.get('id')==team['id']:
                if old.get('rosterSeason','')>fields['season']:
                    continue
                team = {**old,**team}
            self.teams[team['fullName']] = team

    def save(self):
        if not self.rows:
            raise RuntimeError('No verified fixtures')
        t = now()
        ids = {}
        for r in self.rows.values():
            for side in ('a','b'):
                ids.setdefault(r[side],set()).add(r[side+'Id'])
            if r['status']=='scheduled' and dt(r['start']) < t-timedelta(minutes=20):
                r['status']='unconfirmed'
        self.doc.update(sport=self.sport, checkedAt=iso(t), matches=sorted(self.rows.values(),key=lambda r:(r['start'],r['id'])),
                        teams={k:v for k,v in self.teams.items() if ids.get(k)=={v['id']}},
                        providerBackoff={k:v for k,v in self.defer.items() if v>time.time()},
                        lastRun=dict(successful=self.counts['successful'],accepted=self.counts['accepted'],
                                     skipped=self.counts['skipped'],errors=self.errors))
        self.path.parent.mkdir(exist_ok=True,parents=True)
        raw = json.dumps(self.doc,ensure_ascii=False,separators=(',',':')).encode()
        tmp = self.path.with_suffix('.tmp')
        tmp.write_bytes(gzip.compress(raw,mtime=0))
        tmp.replace(self.path)
        print(self.sport,len(self.rows),self.counts,Counter(r['status'] for r in self.rows.values()),flush=True)

def german(html):
    raw = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>',html,re.S)
    return json.loads(raw[1])['props']['pageProps']

def roster(obj):
    players = {}
    for team in (obj or {}).get('teams',[]):
        for entry in team.get('players',[]):
            p = entry.get('seasonPlayer') or {}
            if (entry.get('leagueTeamId')!=team['id'] or p.get('seasonTeamId')!=team['seasonTeam']['id']
                    or not clean(p.get('lastName'))):
                continue
            players[entry['id']] = (team['id'],compact(dict(name=(clean(p.get('firstName'))+' '+clean(p['lastName'])).strip(),
                                                            country=clean(p.get('nationality')))))
    return players

def club(m, side, players):
    official = m[side+'Team']
    team = official['seasonTeam']
    require(official['id']==m[side+'TeamId'] and team['id']==official['seasonTeamId'])
    members = [p for k,p in players.values() if k==official['id']]
    title = clean(team['name'])
    info = compact(dict(id=ident(team['teamId']),fullName=title,country='Germany',city=clean(team.get('place')),
                        abbreviation=clean(team.get('shortname')),roster=members))
    year = str(team.get('foundingYear') or '')
    if re.fullmatch(r'(?:18|19|20)\d\d',year) and int(year)<=now().year:
        info['founded']=int(year)
    prefix='home' if side=='home' else 'guest'
    lineup=[]
    for sub in ('','Substitute'):
        for n in ('One','Two','Three'):
            key=m.get(prefix+sub+'Player'+n+'Id')
            if key in players and players[key][0]==official['id']:
                lineup.append(dict(name=players[key][1]['name'],starter=not sub))
    return info,lineup

def official_match(feed,m,players,season,league):
    require(m['league'].lower()==league and m['DBStatus']=='Active' and not m.get('isFlaggedAsBroken'))
    require(not m.get('isTimeToBeDefined') and m.get('timeStamp'))
    require(m['season']['startYear']==int(season[:4]) and m['season']['endYear']==int(season[-4:]))
    require(m['gamedayId']==m['gameday']['id'] and m['leagueId']==m['gameday']['leagueId'])
    status = {'Finished':'completed','Inactive':'scheduled'}[m['matchState']]
    score=[m['homeGames'],m['awayGames']]
    if status=='completed':
        require(max(score)==3)
    start=datetime.fromtimestamp(int(m['timeStamp']),UTC)
    teams,lineups=zip(*(club(m,k,players) for k in ('home','away')))
    venue=m.get('venue') or {}
    extra=compact(dict(stadium=clean(venue.get('name')),venueAddress=', '.join(filter(None,[clean(venue.get('adress')),clean(venue.get('place'))]))))
    if status=='completed':
        if m.get('spectators') and type(m['spectators']) is int:
            extra['attendance']=m['spectators']
        if all(sum(p['starter'] for p in side)==3 for side in lineups):
            extra['lineups']=lineups
        extra['extraStats']={k:[m['home'+k],m['away'+k]] for k in ('Sets','Balls')
                            if all(type(m.get(s+k)) is int and m[s+k]>=0 for s in ('home','away'))}
    slug=ident(m['id'])
    url=TTBL+league+'/gameday/'+season+'/'+str(m['gameday']['index'])+'/'+slug
    feed.add('ttbl-'+slug,'TTBL',url,start,status,score,teams,competition='Tischtennis Bundesliga' if league=='bundesliga' else 'Deutscher Tischtennis-Pokal',
             stage=clean(m['gameday']['name']),country='Germany',gender='Men',discipline='teams',season=season[:4],
             homeAwayVerified=league=='bundesliga',**extra)

def official(feed):
    base=feed.read(TTBL+'bundesliga/gameschedule/current/current/all',german)
    if not base:
        return
    year=base['selectedSeason']['startYear']
    for y in range(year-(2 if feed.full else 0),year+1):
        season=f'{y}-{y+1}'
        board = base if y==year else feed.read(TTBL+'bundesliga/gameschedule/'+season+'/1/all',german)
        pages=[]
        memberships=[]
        if feed.full:
            for team in (board or {}).get('tableTeams',[]):
                key=ident(team['seasonTeamId'])
                obj=feed.read(TTBL+'bundesliga/teams/'+season+'/'+key,german)
                if obj and obj.get('team',{}).get('seasonTeam',{}).get('id')==key:
                    memberships.append(dict(obj['team'],players=obj.get('players',[])))
                    pages.append(obj)
            players=roster({'teams':memberships})
        else:
            players=roster(feed.read(TTBL+'bundesliga/teams',german))
        print('TTBL',season,len(players),'roster entries',flush=True)
        seen=set()
        def page(z, league):
            for m in (z or {}).get('matches',[]):
                if m.get('id') in seen:
                    continue
                try:
                    official_match(feed,m,players,season,league)
                    seen.add(m['id'])
                except SKIP:
                    feed.counts['skipped']+=1
        if y==year:
            page(base,'bundesliga')
        page(feed.read(TTBL+'pokal/gameschedule/'+season+'/current/all',german),'pokal')
        if feed.full:
            for obj in pages:
                page(obj,'bundesliga')
        else:
            index=base['selectedGameday']['index']
            for g in base['gamedays']:
                if abs(g['index']-index)==1:
                    page(feed.read(TTBL+'bundesliga/gameschedule/'+season+'/'+str(g['index'])+'/all',german),'bundesliga')
        print(season,len(seen),'matches',flush=True)

def individual(feed):
    decode=runpy.run_path(str(ROOT/'scripts/nuxt-literal.py'))['decode']
    def table(body):
        raw=re.search(r'<script[^>]*>(window\.__NUXT__=.*?)</script>',body,re.S)
        return decode(raw[1])['data'][0]
    for key in AI_COMP:
        url=AI+'table-tennis/tournament-/'+key
        z=feed.read(url,table)
        if not z:
            continue
        detail=z['compTopData']['compDetail']
        comp=detail['competition']
        if comp['id']!=key or comp['sportId']!=11:
            continue
        league=clean(comp['name'])
        country=clean(comp['country'].get('name'))
        season=next((str(v['year']) for v in detail['seasons'] if v['id']==comp.get('curSeasonId')),'')
        if re.fullmatch(r'\d\d-\d\d',season):
            season='20'+season[:2]
        info=z['resultData']
        lookup={t['id']:t for t in info['teams'] if t.get('sportId')==11}
        for m in info['matches']:
            try:
                require(m['competition']['id']==key and m['sportId']==11)
                start=datetime.fromtimestamp(m['matchTime'],UTC)
                teams=[]
                for side in ('homeTeam','awayTeam'):
                    team=lookup[m[side]['id']]
                    require(m[side+'Detail']['id']==team['id'] and team['name']==m[side+'Detail']['name'])
                    teams.append(dict(id=ident(team['id']),fullName=clean(team['name'])))
                status={(3,100):'completed',(1,1):'scheduled'}[(m['matchStatus'],m['statusId'])]
                score=None
                extra={}
                if status=='completed':
                    results=m['ttScores']
                    score=results['ft']
                    require(len(score)==2 and max(score) in (2,3,4))
                    keys={k for k in results if re.fullmatch(r'p\d+',k)}
                    require(keys=={'p'+str(i+1) for i in range(sum(score))})
                    games=[results['p'+str(i+1)] for i in range(len(keys))]
                    require(all(type(a) is int and type(b) is int and 0<=min(a,b)
                                and max(a,b)==max(11,min(a,b)+2) for a,b in games))
                    require(score==[sum(a>b for a,b in games),sum(b>a for a,b in games)])
                    extra['periods']=games
                feed.add('aiscore-tabletennis-'+ident(m['id']),'AiScore',url,start,status,score,teams,
                         competition=league,country=country,gender='Women' if 'Women' in league else '',
                         discipline='',season=season if re.fullmatch(r'20\d\d',season) else str(start.year),
                         homeAwayVerified=False,**extra)
            except SKIP:
                feed.counts['skipped']+=1
        print(league,len(feed.rows),flush=True)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    mode=p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--refresh',action='store_true')
    mode.add_argument('--backfill',action='store_true')
    p.add_argument('--sport',choices=['TT','BV'])
    args=p.parse_args()
    for sport in ([args.sport] if args.sport else ['TT','BV']):
        feed=Feed(sport,args.backfill)
        for load in ((individual,official) if sport=='TT' else (beach,)):
            try:
                load(feed)
            except (OSError,*SKIP) as error:
                feed.errors.append([load.__name__,str(error)[:80]])
        if feed.counts['successful'] or not feed.rows or feed.defer!=feed.doc.get('providerBackoff',{}):
            feed.save()
        elif feed.errors:
            print(sport,'Keeping prior archive',feed.errors)


# Cited public result boxes for tournaments outside the Volleyball World feed.
# Event clocks are local to the host. Use IANA rules for that event's dates.
BEACH = {
    '2018_Commonwealth_Games':('Australia','Australia/Brisbane'),
    '2022_Commonwealth_Games':('England','Europe/London'),
    '2019_Pan_American_Games':('Peru','America/Lima'),
    '2023_Pan_American_Games':('Chile','America/Santiago'),
}

def boxes(body):
    from html import unescape
    records=[]
    for m in re.finditer(r'''data-mw=(["'])(.*?)\1''',body,re.S):
        for part in json.loads(unescape(m[2])).get('parts',[]):
            if not isinstance(part,dict) or 'template' not in part:
                continue
            t=part['template']
            if t['target']['wt'].strip().lower()=='volleyballbox':
                records.append({k:v.get('wt','') for k,v in t['params'].items()})
    return records

def shortid(value):
    from hashlib import sha256
    return sha256(value.encode()).hexdigest()[:24]

def duo(raw):
    country=re.search(r'\|([A-Z]{3})(?:\||}})',raw)[1]
    names=[clean(re.sub(r' \([^()]+\)$','',name)) for name in re.findall(r'\[\[([^\]|]+)(?:\|[^\]]+)?\]\]',raw)]
    require(len(names)==2 and all(names) and names[0]!=names[1])
    return dict(id=shortid(country+'|'+'|'.join(sorted(names))),country=country,fullName=' / '.join(names),
                roster=[dict(name=name) for name in names])

def beach(feed):
    from zoneinfo import ZoneInfo
    if not feed.full and feed.rows and dt(feed.doc['checkedAt'])>now()-timedelta(days=7):
        return
    for event,(country,zone) in BEACH.items():
        for gender in ('Men','Women'):
            url='https://en.wikipedia.org/wiki/Beach_volleyball_at_the_'+event+'_%E2%80%93_'+gender+'%27s_tournament'
            for item in feed.read(url,boxes) or []:
                try:
                    year=event[:4]
                    form='%B %d, %Y' if ',' in item['date'] else '%d %B %Y'
                    start=datetime.strptime(item['date']+' '+item['time'],form+' %H:%M').replace(tzinfo=ZoneInfo(zone))
                    require(str(start.year)==year and re.search(r'https?://[^ ]+\.pdf',item['report'],re.I))
                    teams=[duo(item[k]) for k in ('team1','team2')]
                    require(teams[0]['country']!=teams[1]['country'])
                    games=[[int(a),int(b)] for a,b in re.findall(r'(\d+)\s*[–-]\s*(\d+)',item['set'])]
                    score=list(map(int,re.fullmatch(r'([012])\s*[–-]\s*([012])',item['score'].strip()).groups()))
                    require(max(score)==2 and len(games)==sum(score))
                    require(all(max(a,b)==max(15 if i==2 else 21,min(a,b)+2) for i,(a,b) in enumerate(games)))
                    require(score==[sum(a>b for a,b in games),sum(b>a for a,b in games)])
                    require(len(games)==2 or (games[0][0]>games[0][1])!=(games[1][0]>games[1][1]))
                    key=shortid(event+gender+item['date']+teams[0]['country']+teams[1]['country'])
                    ref=clean(item.get('referee'))
                    lineup=[[dict(name=p['name'],starter=True) for p in team['roster']] for team in teams]
                    feed.add('wiki-beach-'+key,'Wikipedia',url,start,'completed',score,teams,
                             competition=event[5:].replace('_',' '),season=year,gender=gender,country=country,
                             stadium=clean(item.get('stadium')),ref=ref if not re.search(r'[\[\]{}]',ref) else '',
                             periods=games,discipline='doubles',homeAwayVerified=False,lineups=lineup)
                except SKIP:
                    feed.counts['skipped']+=1
            print(event,gender,len(feed.rows),flush=True)

if __name__=='__main__':
    main()
