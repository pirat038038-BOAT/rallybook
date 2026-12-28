"""Public handball, cricket and rugby calendars. No credentials or JS runtime.

--backfill seeds tournament archives; --refresh prioritizes current dates and
rotates through season boards. Cricsheet runs and wickets are reductions of
the public ball-by-ball data (ODC-By 1.0), not inferred match outcomes.
"""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
import csv, gzip, html, io, json, re, runpy, time, zipfile

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'dist/center-feeds'
UTC = timezone.utc
THAI = timezone(timedelta(hours=7))
AI = 'https://www.aiscore.com/'
CS = 'https://cricsheet.org/downloads/'
ODC = 'https://opendatacommons.org/licenses/by/1-0/'
SPORTS = ('handball','cricket','rugby')
DECODE = runpy.run_path(str(ROOT/'scripts/nuxt-literal.py'))['decode']
SKIP = (AttributeError,TypeError,KeyError,ValueError,IndexError,OverflowError)
COMP = {
 'handball': ('r8lk23ae6eb0q36','mo07deaj86txknx','w6975da2dvt2q23','9gkl3a0w6wt3kxd','g676navwglh4qry','r8lk23aem1f0q36','g63kvxadgzbz7ez','5wv78yao89ujqrj','zjek3waln6bv7o2','zjek3walnyfv7o2','g63kvxadwzbz7ez'),
 'cricket': ('mo07d0h6y5ixqnx','5wv788hdpnbj7rj','0ndkz1h8zofg73z','w34kg6hy2dh17o9','8vrqwdhox0sjkn2','xo17p2hrmxh3kjw','mo07d0h2oytxqnx','oj7x1hwwx2aekg3','el6ke6heggcnq5d','r8lk22hod9b0k36','4ndqmdhzxyu5qve','8vrqwdh8o0hjkn2'),
}
def now():
    return datetime.now(UTC)
def iso(t):
    return t.astimezone(UTC).isoformat(timespec='seconds').replace('+00:00','Z')
def instant(s):
    d=datetime.fromisoformat(s.replace('Z','+00:00'))
    check(d.tzinfo)
    return d.astimezone(UTC)
def check(value):
    if not value:
        raise ValueError('Unconfirmed data')
def clean(s):
    if isinstance(s,str) and len(s)<180 and not re.search(r'[<>\x00-\x1f]|https?://',s):
        return ' '.join(s.split())
    return ''
def key(s):
    check(re.fullmatch('[A-Za-z0-9_-]{1,80}',str(s or '')))
    return str(s)
def valid(pair,n=200):
    return isinstance(pair,list) and len(pair)==2 and all(type(x) is int and 0<=x<=n for x in pair)
def winner(score):
    return 'a' if score[0]>score[1] else 'b' if score[1]>score[0] else 'draw'
def rotate(items,n):
    i=(int(time.time()//3600)*n)%len(items)
    return (items[i:]+items[:i])[:n]

class Reader:
    def __init__(self,full):
        self.full=full
        self.deadline=time.monotonic()+73
        self.pause={}
        self.last={}
        policy=ROOT/'data/sports-source-backoff.json'
        if policy.exists():
            for host,state in json.loads(policy.read_bytes()).items():
                self.pause[host]=state.get('retryAfter',0)
    def read(self,url,binary=False):
        host=urlsplit(url).hostname
        if url==TV_ZIP and self.pause.get('storage.googleapis.com',0)>time.time():return
        if self.pause.get(host,0)>time.time() or time.monotonic()>self.deadline:
            return
        time.sleep(max(0,self.last.get(host,0)+0.5-time.monotonic()))
        try:
            cap=34000000 if url==TV_ZIP else 24000000 if binary else 11000000
            with urlopen(Request(url,headers={'User-Agent':'Rallybook/1.0'}),timeout=9 if self.full else 7) as r:
                check(r.geturl().startswith('https://'+host+'/') or (url==TV_ZIP and
                      urlsplit(r.geturl()).scheme=='https' and urlsplit(r.geturl()).hostname=='storage.googleapis.com'))
                data=r.read(cap+1)
            check(len(data)<=cap)
            return data if binary else data.decode('utf-8')
        except HTTPError as exc:
            if exc.code in (401,403,429):
                until=time.time()+3600
                v=exc.headers.get('Retry-After','')
                try:
                    until=max(until,time.time()+int(v) if v.isdigit() else parsedate_to_datetime(v).timestamp())
                except SKIP:
                    pass
                self.pause[host]=until
            raise
        finally:
            self.last[host]=time.monotonic()

class Feed:
    def __init__(self,sport,reader):
        self.sport=sport
        self.reader=reader
        self.path=OUT/('EX-'+sport+'.json.gz')
        self.doc=json.loads(gzip.decompress(self.path.read_bytes())) if self.path.exists() else {}
        check(self.doc.get('sport',sport)==sport)
        self.rows={m['id']:m for m in self.doc.get('matches',[])}
        self.count=Counter()
        self.tables={(t['competition'],t['country'],t['season']):t for t in self.doc.get('tables',[])}
        self.errors=[]
        for host,until in self.doc.get('providerBackoff',{}).items():
            reader.pause[host]=max(reader.pause.get(host,0),until)

    def collect(self,url,parser,*args,binary=False):
        try:
            body=self.reader.read(url,binary)
            if body is None:return
            before=self.count['accepted']
            parser(self,url,body,*args)
            self.count['successful']+=1
            print(self.sport,url,self.count['accepted']-before,flush=True)
        except (OSError,zipfile.BadZipFile,EOFError,*SKIP) as exc:
            self.errors.append([url,str(exc)[:100]])
            print('Skipped',self.errors[-1],flush=True)

    def add(self,mid,provider,url,title,country,a,b,start,status,score=None,won=None,date=None,**extra):
        t=now()
        check(title and a and b and a!=b)
        if start:
            check(start.tzinfo)
            date=str(start.astimezone(THAI).date())
            if status=='scheduled':
                check(start>=t-timedelta(minutes=30))
            elif status=='completed':
                check(start<=t)
            elif status=='live':
                check(start-timedelta(minutes=20)<=t<=start+timedelta(hours=12))
        else:
            day=datetime.fromisoformat(date).date()
            today=t.astimezone(THAI).date()
            check(day<=today if status=='completed' else day>=today-timedelta(days=1))
        if status=='completed':
            check(won in ('a','b','draw','nc'))
        else:
            check(won is None)
        old=self.rows.get(mid)
        row=dict(id=mid,provider=provider,source=url,competition=title,country=country or 'World',
                 checkedAt=iso(t),date=date,start=iso(start) if start else None,a=a,b=b,
                 status=status,score=score,winner=won,**{k:v for k,v in extra.items() if v not in ('',[],{},None)})
        if old:
            check(all(old.get(k)==row.get(k) for k in ('a','b','aId','bId','provider')))
            if old['status']=='completed':
                check(status=='completed' and old['score']==score and old.get('winner')==won)
        if old and old.get('quotes'):
            row['quotes']=old['quotes']
        if old and old.get('lineups') and old['provider'] in ('RugbyPass','Rugby League Project'):
            for k in ('lineups','lineupStarters','lineupCheckedAt','officials','periods'):
                if old.get(k):row[k]=old[k]
        self.rows[mid]=row
        self.count['accepted']+=1

    def save(self):
        if not self.rows:
            raise RuntimeError('No published matches for '+self.sport)
        active={k:v for k,v in self.reader.pause.items() if v>time.time()}
        if not self.count['successful'] and not active:return
        t=now()
        for m in self.rows.values():
            if ((m['status']=='live' and instant(m['checkedAt'])<t-timedelta(minutes=20)) or
                (m['status']=='scheduled' and m['start'] and instant(m['start'])<t-timedelta(minutes=30)) or
                (m['status']=='scheduled' and not m['start'] and m['date']<str(t.astimezone(THAI).date()-timedelta(days=1)))):
                m.update(status='unconfirmed',score=None,winner=None)
                for k in ('stats','periods','method','detail'):m.pop(k,None)
        self.doc['tables']=[self.tables[k] for k in sorted(self.tables)]
        self.doc.update(sport=self.sport,matches=sorted(self.rows.values(),key=lambda m:(m['date'],m.get('start') or '',m['id'])),
                        providerBackoff=active,lastRun={**self.count,'errors':self.errors})
        if self.count['successful']:self.doc['checkedAt']=iso(t)
        self.path.parent.mkdir(exist_ok=True,parents=True)
        tmp=self.path.with_suffix('.tmp')
        tmp.write_bytes(gzip.compress(json.dumps(self.doc,ensure_ascii=False,separators=(',',':')).encode(),compresslevel=5,mtime=0))
        tmp.replace(self.path)
        print(self.sport,len(self.rows),Counter(m['status'] for m in self.rows.values()),self.count,flush=True)

def standing(tid,name,rank,played,w,draws,l,points,**extra):
    row=dict(id=key(tid),team=name,seed=int(rank),played=int(played),w=int(w),draws=int(draws),
             l=int(l),points=int(points),**extra)
    check(name and row['seed']>0 and min(row[k] for k in ('w','draws','l'))>=0)
    check(row['played']==row['w']+row['l']+row['draws']+row.get('noResult',0))
    if 'scored' in row:check(min(row['scored'],row['allowed'])>=0)
    return row

def publish_table(feed,provider,url,title,country,year,groups,**extra):
    # Only publish complete source groups. No fabricated positions or inferred
    # points. Require each side to exist in this provider's same competition.
    members={r[k+'Id']:r[k] for r in list(feed.rows.values()) if r['provider']==provider and
             r['competition']==title and r['country']==country and r.get('season')==year
             for k in ('a','b') if r.get(k+'Id')}
    out=[]
    for name,rows in groups:
        if not rows or sorted(r['seed'] for r in rows)!=list(range(1,len(rows)+1)):continue
        if any(members.get(r['id'])!=r['team'] for r in rows):continue
        if len({r['team'] for r in rows})!=len(rows):continue
        if not any(r['played']>0 for r in rows):continue
        out.append(dict(division=name,rows=sorted(rows,key=lambda r:r['seed'])))
    if not out:return
    ids={r['id'] for g in out for r in g['rows']}
    overall=[g for g in out if len(g['rows'])==len(ids)]
    if overall:out=overall[:1]
    if sum(len(g['rows']) for g in out)!=len(ids):
        # Multi-stage competitions use the same teams in preliminary and
        # main-round groups. Keep the source's named preliminary pools.
        pools=[g for g in out if 'main round' not in g['division'].lower()]
        seen=[r['id'] for g in pools for r in g['rows']]
        if len(seen)!=len(ids) or set(seen)!=ids:return
        out=pools
    feed.tables[title,country,year]=dict(competition=title,country=country,season=year,provider=provider,
                                         source=url,checkedAt=iso(now()),groups=out,**extra)

def ai_tables(feed,url,comp,teams,data,year):
    groups=[]
    for group in (data.get('tables') or {}).get('tables',[]):
        try:
            check(group['sportId']==comp['sportId'] and group['season']['id']==comp['curSeasonId'])
            rows=[]
            for item in group['rows']:
                tid=item['team']['id']
                v=item['detail']
                extra={}
                # Published table columns P, W, D, L, Goals/NR, NRR, PTS.
                if comp['sportId']==7:
                    extra.update(scored=int(v['22']),allowed=int(v['25']))
                    check(extra['scored']-extra['allowed']==int(v['28']))
                else:
                    extra['noResult']=int(v.get('100',0))
                    if re.fullmatch(r'-?\d+(?:\.\d+)?',str(v.get('101'))):
                        extra['netRunRate']=float(v['101'])
                rows.append(standing(tid,clean(teams[tid]['name']),v['1'],v['10'],v['13'],v['16'],v['19'],v['7'],**extra))
            groups.append((clean(group['name']),rows))
        except SKIP:
            continue
    publish_table(feed,'AiScore',url,clean(comp['name']),clean(comp['country']['name']) or 'World',
                  year,groups,competitionId=comp['id'])

def tournament(feed,url,body,cid):
    raw=re.search(r'<script[^>]*>(window\.__NUXT__=.*?)</script>',body,re.S)
    obj=DECODE(raw[1])['data'][0]
    top=obj['compTopData']['compDetail']
    comp=top['competition']
    sid={'handball':7,'cricket':5}[feed.sport]
    check(comp['id']==cid and comp['sportId']==sid)
    title=clean(comp['name'])
    season=next((str(s['year']) for s in top['seasons'] if s['id']==comp.get('curSeasonId')),'')
    if re.fullmatch(r'\d\d-\d\d',season):season='20'+season[:2]
    country=clean(comp['country']['name'])
    data=obj['resultData']
    teams={t['id']:t for t in data['teams'] if t.get('sportId')==sid}
    stages={s['id']:clean(s.get('name')) for s in data.get('stages',[])}
    for m in data['matches']:
        try:
            check(m['sportId']==sid and m['competition']['id']==cid)
            start=datetime.fromtimestamp(int(m['matchTime']),UTC)
            sides=[]
            for k in ('homeTeam','awayTeam'):
                club=teams[m[k]['id']]
                check(m[k+'Detail']['id']==club['id'] and m[k+'Detail']['name']==club['name'])
                sides.append(club)
            check(sides[0]['id']!=sides[1]['id'])
            status={(3,100):'completed',(1,1):'scheduled',(4,14):'postponed',(7,16):'cancelled'}.get((m['matchStatus'],m['statusId']))
            if m['matchStatus']==2:status='live'
            check(status)
            score=won=None
            extra={}
            if status in ('completed','live'):
                if sid==7:
                    s=m['commonScore']
                    score=s['ft']
                    check(valid(score) and score==[m['homeScoresT'],m['awayScoresT']])
                    if status=='completed':won=winner(score)
                    parts=[s.get('p1'),s.get('p2')]
                    if all(valid(p) for p in parts) and [sum(x) for x in zip(*parts)]==score:
                        extra['periods']=parts
                else:
                    s=m['ckScores']
                    score=s['ft']
                    check(valid(score,2000))
                    if status=='completed':
                        won={1:'a',2:'b'}[s['winner']]
                    inns=s.get('innings',[])
                    if len(inns)==2 and {i['belong'] for i in inns}=={1,2}:
                        inns=sorted(inns,key=lambda i:i['belong'])
                        if [i['runs'] for i in inns]==score and valid([i.get('wickets') for i in inns],10):
                            extra['stats']={'Wickets lost':[i['wickets'] for i in inns]}
                            extra['detail']=' – '.join(f"{i['runs']}/{i['wickets']}" for i in inns)
            feed.add('aiscore-'+feed.sport+'-'+key(m['id']),'AiScore',url,title,country,
                     clean(sides[0]['name']),clean(sides[1]['name']),start,status,score,won,
                     aId=key(sides[0]['id']),bId=key(sides[1]['id']),competitionId=cid,
                     stage=stages.get((m.get('stage') or {}).get('id')),gender='Women' if 'Women' in title else '',
                     season=season or str(start.year),homeAwayVerified=False,**extra)
        except SKIP:
            feed.count['skipped']+=1

    ai_tables(feed,url,comp,teams,data,season)

UNION={'premiership':'England','top-14':'France','united-rugby-championship':'World',
       'six-nations':'Europe','european-champions-cup':'World','internationals':'World',
       'the-rugby-championship':'World','rugby-world-cup':'World',
       'nations-championship':'World','world-rugby-nations-cup':'World','challenge-cup':'Europe',
       'pro-d2':'France','bunnings-npc':'New Zealand',
       'womens-internationals':'World','world-rugby-u20-championship':'World','super-rugby':'World',
       'japan-rugby-league-one':'Japan','premiership-womens-rugby':'England','currie-cup':'South Africa',
       'major-league-rugby':'United States','womens-six-nations':'Europe','u20-six-nations':'Europe',
       'rugby-europe-championship':'Europe','pacific-nations-cup':'World'}
UNION_TABLES=set(UNION)-{'internationals','womens-internationals','rugby-world-cup','wxv','wxv-challenger'}

def union_table(feed,url,body,slug,title,year):
    raw=re.search(r'id="standings-data"[^>]*>(.*?)</div>',body,re.S)
    data=json.loads(html.unescape(raw[1]))
    check(data['hasStandings'])
    groups=defaultdict(list)
    names={m[k+'Id']:m[k] for m in list(feed.rows.values()) if m['provider']=='RugbyPass'
           and m['competition']==title and m['season']==year for k in ('a','b')}
    for r in data['standingsData']['standings']:
        t=r['team']
        row=standing(t['id'],names[key(t['id'])],r['position'],r['played'],r['won'],r['drawn'],r['lost'],r['points'],
                     scored=int(r['pointsFor']),allowed=int(r['pointsAgainst']),bonus=int(r['bonus'] or 0))
        check(row['scored']-row['allowed']==int(r['pointsDiff']))
        groups[clean(r.get('name')) or title].append(row)
    # Standings page has no season field. Match its played counts against
    # the actual completed schedule before associating it with a season.
    played=Counter(t for r in list(feed.rows.values()) if r['provider']=='RugbyPass' and r['competition']==title
                   and r['season']==year and r['status']=='completed' for t in [r['aId'],r['bId']])
    if not played or any(played[r['id']]<r['played'] for rows in groups.values() for r in rows):
        return
    publish_table(feed,'RugbyPass',url,title,UNION[slug],year,list(groups.items()))


def union(feed,url,body,slug):
    raw=re.search(r'id="current-game-days"[^>]*>(.*?)</div>',body,re.S)
    games=[m for day in json.loads(html.unescape(raw[1])) for group in day['tournaments'] for m in group['games']
           if m.get('tournamentUri')==slug]
    check(games)
    year=min(str(m['dateId'])[:4] for m in games)
    for m in games:
        try:
            start=datetime.fromtimestamp(m['epoch'],UTC)
            check(abs((start.date()-datetime.strptime(m['dateId'],'%Y%m%d').date()).days)<=1)
            sides=[m['homeTeam'],m['awayTeam']]
            names=[clean(t['name']) for t in sides]
            check(sides[0]['id']!=sides[1]['id'] and all(v not in ('TBC','TBD','Winner','Runner-up') for v in names))
            score=won=None
            if m['postponed']:status='postponed'
            elif m['canceled']:status='cancelled'
            elif m['status']=='result' and m['played'] and not m['live']:
                status='completed'
                score=[m['homeScore'],m['awayScore']]
                check(valid(score,250))
                won=winner(score)
            elif m['upcoming'] and m['status']=='fixture':
                status='scheduled'
            elif m['live'] and not m['played']:
                status='live'
                score=[m.get('homeScore'),m.get('awayScore')]
                check(valid(score))
            else:continue
            src=m.get('url','')
            if not re.fullmatch(r'https://www\.rugbypass\.com/live/[a-z0-9-]+/\?g='+key(m['id']),src):
                src=url
            feed.add('rugbypass-'+key(m['id']),'RugbyPass',src,clean(m['tournamentTitle']),
                     UNION[slug],*names,start,status,score,won,aId=key(sides[0]['id']),bId=key(sides[1]['id']),
                     season=year,round=clean(m.get('round')),venue=clean(m.get('venue')),division='Rugby Union',
                     gender='Women' if ('women' in slug or slug in ('wxv','wxv-challenger','pacific-four-series')) else '',
                     homeAwayVerified=slug in ('premiership','top-14','united-rugby-championship'))
        except SKIP:
            feed.count['skipped']+=1

    titles={clean(m['tournamentTitle']) for m in games}
    if slug in UNION_TABLES and len(titles)==1:
        feed.collect('https://www.rugbypass.com/'+slug+'/standings/',union_table,slug,next(iter(titles)),year)

CUPS=('icc_mens_t20_world_cup','icc_womens_t20_world_cup','icc_mens_cricket_world_cup','icc_womens_cricket_world_cup')
DOMESTIC={
    'ipl':'India','wpl':'India','wbb':'Australia','bbl':'Australia','cpl':'West Indies','wcl':'West Indies',
    'bpl':'Bangladesh','psl':'Pakistan','ctc':'South Africa','sat':'South Africa','msl':'South Africa',
    'ssm':'New Zealand','hnd':'England','ntb':'England','wsl':'England','wtb':'England','cec':'England',
    'sma':'India','wtc':'India','lpl':'Sri Lanka','mct':'Sri Lanka','npl':'Nepal','mlc':'United States',
    'ilt':'United Arab Emirates','ipt':'Ireland','blz':'West Indies','etpl':'Europe','frb':'World',
    'odc':'Australia','ipo':'Ireland','rhf':'England','wod':'England'
}
ARCHIVES=CUPS+tuple(DOMESTIC)
# Limit historical imports where a separate dated board covers the current season.
HISTORIC_ONLY={'bbl':'2026-07-01','ssm':'2026-07-01','bpl':'2025-11-01','psl':'2026-01-01'}

def breakdown(teams,players,innings):
    # Scorecard statistics follow the batting and fielding sides on each ball.
    # Retired hurt, run-outs, etc. are not wickets credited to the bowler.
    records=[]
    for side in players:
        records.append({name:dict(name=name,runs=0,balls=0,fours=0,sixes=0,wickets=0,
                                  ballsBowled=0,runsConceded=0,catches=0) for name in side})
    extra=[0,0]
    for inn in innings:
        a=teams.index(inn['team'])
        bat,bowl=records[a],records[1-a]
        extra[a]+=sum((inn.get('penalty_runs') or {}).get(k,0) for k in ('pre','post'))
        for over in inn['overs']:
            for ball in over['deliveries']:
                runs=ball['runs']
                add=ball.get('extras') or {}
                extra[a]+=runs['extras']
                who=bat[clean(ball['batter'])]
                who['balls']+=int('wides' not in add)
                who['runs']+=runs['batter']
                if not runs.get('non_boundary'):
                    who['fours']+=int(runs['batter']==4)
                    who['sixes']+=int(runs['batter']==6)
                bowler=bowl[clean(ball['bowler'])]
                bowler['ballsBowled']+=int('noballs' not in add and 'wides' not in add)
                bowler['runsConceded']+=runs['batter']+add.get('noballs',0)+add.get('wides',0)
                for w in ball.get('wickets',[]):
                    kind=w['kind']
                    if kind in ('bowled','caught','caught and bowled','lbw','stumped','hit wicket'):
                        bowler['wickets']+=1
                    if kind=='caught and bowled':
                        bowler['catches']+=1
                    if kind=='caught':
                        for person in w.get('fielders',[]):
                            fielder=bowl.get(clean(person.get('name')))
                            if fielder:fielder['catches']+=1
    return [list(side.values()) for side in records],extra

def inning(i):
    runs=sum((i.get('penalty_runs') or {}).get(x,0) for x in ('pre','post'))
    wickets=0
    for over in i['overs']:
        for ball in over['deliveries']:
            runs+=ball['runs']['total']
            wickets+=sum(w['kind'] not in ('retired hurt','absent hurt') for w in ball.get('wickets',[]))
    check(0<=runs<=1000 and 0<=wickets<=10)
    return runs,wickets

def archive(feed,url,body,code):
    with zipfile.ZipFile(io.BytesIO(body)) as z:
        check(len(z.infolist())<4000 and sum(f.file_size for f in z.infolist())<800000000)
        check(b'ODC-By' in z.read('LICENSE.txt'))
        for f in z.infolist():
            if not re.fullmatch(r'\d+\.json',f.filename) or f.file_size>1500000:
                continue
            try:
                obj=json.loads(z.read(f))
                d=obj['info']
                if code in HISTORIC_ONLY and d['dates'][0]>=HISTORIC_ONLY[code]:
                    continue
                check(d['match_type'] in ('T20','ODI','MDM','ODM','IT20'))

                teams=d['teams']
                check(len(teams)==2 and all(clean(t) for t in teams))
                out=d['outcome']
                victorious=out.get('winner') or out.get('eliminator') or out.get('bowl_out')
                won=('a','b')[teams.index(victorious)] if victorious else {'tie':'draw','no result':'nc','draw':'draw'}[out['result']]
                title=clean(d['event']['name'])
                gender={'male':'Men','female':'Women'}[d['gender']]
                inns=[s for s in obj['innings'] if not s.get('super_over')]
                extra={}
                score=None
                if len(inns)==2 and {s['team'] for s in inns}==set(teams):
                    by={s['team']:inning(s) for s in inns}
                    score=[by[t][0] for t in teams]
                    extra['stats']={'Wickets lost':[by[t][1] for t in teams]}
                    extra['detail']=' – '.join('%s/%s'%by[t] for t in teams)
                else:check(won=='nc')
                players=[[clean(p) for p in (d.get('players') or {}).get(team,[])] for team in teams]
                if all(v and all(v) for v in players):
                    extra['lineups']=players
                    if score and all(len(set(side))==len(side) for side in players):
                        try:
                            cards,extras=breakdown(teams,players,inns)
                            check([sum(p['runs'] for p in side)+e for side,e in zip(cards,extras)]==score)
                            extra['playerStats']=cards
                            extra['stats'].update(Extras=extras,Fours=[sum(p['fours'] for p in side) for side in cards],
                                                 Sixes=[sum(p['sixes'] for p in side) for side in cards])
                        except SKIP:
                            pass
                awards=[clean(n) for n in d.get('player_of_match',[]) if clean(n)]
                if awards:extra['playerOfMatch']=awards
                officials=d.get('officials',{})
                names=[clean(n) for duty in ('umpires','tv_umpires','match_referees') for n in officials.get(duty,[]) if clean(n)]
                if names:extra['officials']=names

                method=clean(out.get('method')) or ('Super Over' if out.get('eliminator') else '')
                if out.get('by'):
                    method=' · '.join(filter(None,[method,' '.join(f'{n} {k}' for k,n in out['by'].items())]))
                feed.add('cricsheet-'+f.filename[:-5],'Cricsheet',url,title,DOMESTIC.get(code,'World'),
                         *teams,None,'completed',score,won,date=d['dates'][0],season=str(d['season']),gender=gender,
                         venue=clean(d.get('venue')),round=str(d['event'].get('match_number') or ''),
                         stage=clean(d['event'].get('stage')),method=method,homeAwayVerified=False,**extra)
            except SKIP:
                feed.count['skipped']+=1
    feed.doc['attribution']={'provider':'Cricsheet','source':'https://cricsheet.org/','license':ODC,
                             'note':'Adapted match facts and aggregated delivery totals.'}
    feed.doc.setdefault('archives',{})[code]=iso(now())


HANDBALL_CODES=dict(z.split(':') for z in """
ALG:Algeria|ANG:Angola|ARG:Argentina|AUS:Australia|AUT:Austria|BEL:Belgium|BLR:Belarus|BRA:Brazil|BRN:Bahrain|BHR:Bahrain|BIH:Bosnia and Herzegovina|CAN:Canada|CHI:Chile|CHN:China|CIV:Ivory Coast|CMR:Cameroon|COD:DR Congo|CGO:Congo|CRO:Croatia|CPV:Cape Verde|CUB:Cuba|CZE:Czech Republic|DEN:Denmark|DOM:Dominican Republic|EGY:Egypt|ESP:Spain|FRA:France|FAR:Faroe Islands|GAB:Gabon|GBR:Great Britain|GEO:Georgia|GER:Germany|GRE:Greece|GRL:Greenland|GUI:Guinea|HUN:Hungary|IRI:Iran|ISL:Iceland|ISR:Israel|ITA:Italy|JPN:Japan|KAZ:Kazakhstan|KOR:South Korea|KSA:Saudi Arabia|KUW:Kuwait|LAT:Latvia|LTU:Lithuania|LUX:Luxembourg|MAR:Morocco|MEX:Mexico|MKD:North Macedonia|MNE:Montenegro|NED:Netherlands|NOR:Norway|NZL:New Zealand|PAR:Paraguay|POL:Poland|POR:Portugal|PUR:Puerto Rico|QAT:Qatar|ROU:Romania|RUS:Russia|RHF:Russian Handball Federation|ROC:ROC|SEN:Senegal|SLO:Slovenia|SRB:Serbia|SVK:Slovakia|SUI:Switzerland|SWE:Sweden|TUN:Tunisia|TUR:Turkey|UAE:United Arab Emirates|UKR:Ukraine|URU:Uruguay|USA:United States|UZB:Uzbekistan|PRK:North Korea|CYP:Cyprus|BUL:Bulgaria|THA:Thailand|KOS:Kosovo|CAF:Central African Republic|MGL:Mongolia|LBA:Libya|MDA:Moldova|VIE:Vietnam
""".strip().split('|'))

def wikiclean(value):
    value=re.sub(r'<ref.*','',value)
    value=re.sub(r'\[\[(?:[^|\]]*\|)?([^|\]]+)\]\]',r'\1',value)
    return clean(value) if not re.search(r'[\[\]{}]',value) else ''

def handball_history(feed,url,body,year,title,gender,country):
    # Published match boxes with a linked report. The source date remains
    # local because the host venues can be in different time zones.
    known=0
    for hit in re.finditer(r"""data-mw=(["'])(.*?)\1""",body,re.S):
        if 'handballbox' not in hit[2].lower():
            continue
        for p in json.loads(html.unescape(hit[2])).get('parts',[]):
            if not isinstance(p,dict) or 'template' not in p:continue
            t=p['template']
            if t['target']['wt'].strip().lower()!='handballbox':continue
            try:
                fields={k.strip().lower():v.get('wt','').strip() for k,v in t['params'].items()}
                check(re.search(r'https?://[a-zA-Z0-9.-]+/',fields.get('report','')))
                day=datetime.strptime(wikiclean(fields['date']),'%d %B %Y').date()
                check(day.year==year and day<now().date())
                sides=[]
                for k in ('team1','team2'):
                    code=re.search(r'\{\{(?:hb|hbw)(?:-rt)?\s*\|\s*([A-Z]{3})\b',fields[k],re.I)[1]
                    sides.append((code,HANDBALL_CODES[code]))
                score=list(map(int,re.fullmatch(r"(\d+)\s*[-–:]\s*(\d+)",fields['score']).groups()))
                check(valid(score,99) and sum(score)>0)
                mid='wiki-hb-'+gender[0]+'-'+day.strftime('%Y%m%d')+'-'+sides[0][0]+'-'+sides[1][0]
                extra={}
                half=re.fullmatch(r"(\d+)\s*[-–:]\s*(\d+)",fields.get('ht',''))
                if half and not fields.get('ot') and not fields.get('et') and not fields.get('penalties'):
                    ht=list(map(int,half.groups()))
                    if all(a<=b for a,b in zip(ht,score)):
                        extra['periods']=[ht,[b-a for a,b in zip(ht,score)]]
                stats={}
                for key,label in (('twomin','2 min'),('yellow','Yellow cards'),('red','Red cards')):
                    pair=[fields.get(key+side,'') for side in ('1','2')]
                    if all(x.isdigit() for x in pair):
                        stats[label]=list(map(int,pair))
                crowd=fields.get('attendance','').replace(',','')
                if crowd.isdigit():extra['attendance']=int(crowd)
                ref=wikiclean(fields.get('referee',''))
                if ref:extra['officials']=[ref]
                feed.add(mid,'Wikipedia',url,title,country,sides[0][1],sides[1][1],None,'completed',
                         score,winner(score),date=str(day),season=str(year),aId=sides[0][0],bId=sides[1][0],
                         venue=wikiclean(fields.get('stadium','')),gender=gender,stats=stats,
                         homeAwayVerified=False,**extra)
                known+=1
            except SKIP:
                feed.count['skipped']+=1
    if known:
        feed.doc.setdefault('history',{})[url]=iso(now())

def handball_archive(feed):
    pages=[]
    for series in ('World','European'):
        for gender in ('Men','Women'):
            for year in (range(2025,2014,-2) if series=='World' else range(2026,2015,-2)):
                if series=='European' and gender=='Men' and year==2026:continue
                url=f'https://en.wikipedia.org/wiki/{year}_{series}_{gender}%27s_Handball_Championship'
                pages.append((url,year,f"{series} {gender}'s Handball Championship",gender,
                              'World' if series=='World' else 'Europe'))
    for url,*args in sorted(pages,key=lambda p:-p[1]):
        seen=feed.doc.get('history',{}).get(url)
        if seen and instant(seen)>now()-timedelta(days=60):continue
        feed.collect(url,handball_history,*args)
        if not feed.reader.full:break

def squad_page(feed,url,body,title,country,season,teams):
    # Named event squads and match lineups have different scopes. Only
    # player names are copied, never the biographical fields on these pages.
    check('Handball Championship' in body and season in body)
    squads={(r['competition'],r['country'],r['season'],r['team']):r for r in feed.doc.get('rosters',[])}
    added=0
    for h in re.finditer(r'<h3\b[^>]*>(.*?)</h3>(.*?)(?=<h[23]\b|$)',body,re.S):
        name=visible(h[1])
        if name not in teams:continue
        players=[]
        start=end=False
        for hit in re.finditer(r"""data-mw=(["'])(.*?)\1""",h[2],re.S):
            if 'nat hs' not in hit[2].lower():continue
            for item in json.loads(html.unescape(hit[2])).get('parts',[]):
                if not isinstance(item,dict) or 'template' not in item:continue
                t=item['template']
                kind=t['target']['wt'].strip().lower()
                if kind=='nat hs start':start=True
                if kind=='nat hs end':end=True
                if kind!='nat hs player':continue
                player=wikiclean(t['params']['name']['wt'])
                player=re.sub(r'\s*\((?:handballer|handball player|handball)\)$','',player,flags=re.I)
                if player and player not in players:players.append(player)
        if start and end and 12<=len(players)<=30:
            squads[title,country,season,name]=dict(team=name,competition=title,country=country,season=season,
                provider='Wikipedia',source=url,checkedAt=iso(now()),players=players)
            added+=1
    if added:
        feed.doc['rosters']=list(squads.values())
        feed.doc.setdefault('squadChecks',{})[url]=iso(now())
        feed.count['squads']+=added

def handball_squads(feed):
    events=defaultdict(set)
    for r in list(feed.rows.values()):
        if r['provider']=='Wikipedia' and r['source'].startswith('https://en.wikipedia.org/wiki/'):
            url=r['source']+'_squads'
        elif r.get('competitionId')=='g63kvxadgzbz7ez' and r.get('season')=='2026':
            url='https://en.wikipedia.org/wiki/2026_European_Men%27s_Handball_Championship_squads'
        else:continue
        events[url,r['competition'],r['country'],r['season']].update((r['a'],r['b']))
    for (url,title,country,year),teams in sorted(events.items(),reverse=True):
        stamp=feed.doc.get('squadChecks',{}).get(url)
        if stamp and instant(stamp)>now()-timedelta(days=60):continue
        feed.collect(url,squad_page,title,country,year,teams)
        if not feed.reader.full:break

def handball_history_and_squads(feed):
    handball_archive(feed)
    handball_squads(feed)

def visible(body):
    return clean(' '.join(html.unescape(re.sub(r'<[^>]+>',' ',body)).split()))

RLP={
    'super-league':('Super League','England'),
    'women-s-super-league':("Women's Super League",'England'),
    'championship':('Championship','England'),
    'qld-cup':('QLD Cup','Australia'),
    'nsw-cup':('NSW Cup','Australia')
}
RLP_HOST='https://www.rugbyleagueproject.org/seasons/'

def league_table(feed,url,body,year,slug):
    title,country=RLP[slug]
    table=re.search(r'<table class="ladder">(.*?)</table>',body,re.S)
    if not table:return
    block=table[1]
    header=re.findall(r'<th\b[^>]*>(.*?)</th>',block,re.S)
    if not re.search(r'P (?:W)? L D F A Pts PD FPG APG$', ' '.join(visible(h) for h in header)):return
    names={m[k+'Id']:m[k] for m in list(feed.rows.values()) if m['provider']=='Rugby League Project'
           and m['competition']==title and m['season']==str(year) for k in ('a','b')}
    rows=[]
    for tr in re.findall(r'<tr\b[^>]*>(.*?)</tr>',block,re.S):
        cols=re.findall(r'<td\b[^>]*>(.*?)</td>',tr,re.S)
        if len(cols)<12 or 'class="rank"' not in tr:continue
        team=re.search('/seasons/'+slug+'-'+str(year)+r'/([a-z0-9-]+)/summary.html',cols[1])[1]
        rank=visible(cols[0]).rstrip('.')
        p,w,l,d,sc,ag,pts,diff=[0 if visible(x)=='-' else int(visible(x).replace(',','').lstrip('* ')) for x in cols[-10:-2]]
        check(sc-ag==diff)
        rows.append(standing(team,names[team],rank,p,w,d,l,pts,scored=sc,allowed=ag))
    if rows:
        publish_table(feed,'Rugby League Project',url,title,country,str(year),[(title,rows)])

def league(feed,url,body,year,slug='super-league'):
    # Rugby League Project lists local dates and venue times without a zone.
    # Keep the host date rather than assigning all matches to a British clock.
    check('/seasons/'+slug+'-'+str(year)+'/' in body)
    title,country=RLP[slug]
    month=None
    stage=''
    for tr in re.findall(r'<tr\b[^>]*>(.*?)</tr>',body,re.S):
        head=re.search(r'<th colspan="1[01]">(.*?)</th>',tr,re.S)
        if head:
            value=visible(head[1])
            if re.fullmatch(r'[A-Za-z]+ \d{4}',value):
                month=datetime.strptime(value,'%B %Y')
            else:stage=value
            continue
        cols=re.findall(r'<td\b[^>]*>(.*?)</td>',tr,re.S)
        if len(cols)==11:cols=cols[1:]
        if len(cols)!=10 or '/matches/' not in cols[-1]:
            continue
        try:
            day,clock,a,x,b,y,ref,venue,crowd,_=map(visible,cols)
            if day[:3].isalpha():month=datetime.strptime(day[:3]+' '+str(year),'%b %Y')
            check(month)
            date=month.replace(day=int(day.split()[-1])).date()
            check(date.year==year and (not clock or clock[:3]==date.strftime('%a')))
            if day[0].isalpha():check(day[:3]==date.strftime('%b'))
            ids=[re.search('/seasons/'+slug+'-'+str(year)+r'/([a-z0-9-]+)/summary.html',cols[i])[1] for i in (2,4)]
            mid=re.search(r'href="/matches/(\d+)"',cols[-1])[1]
            if x.isdigit() and y.isdigit():
                score=[int(x),int(y)]
                check(valid(score))
                status,won='completed',winner(score)
            elif not x and not y:
                status,score,won='scheduled',None,None
            else:continue
            feed.add('rlp-'+mid,'Rugby League Project','https://www.rugbyleagueproject.org/matches/'+mid,
                     title,country,a,b,None,status,score,won,date=str(date),season=str(year),
                     gender='Women' if slug.startswith('women') else 'Men',
                     attendance=int(crowd.replace(',','')) if crowd.replace(',','').isdigit() else None,
                     officials=[ref] if ref else [],
                     division='Rugby League',round=stage,venue=venue,aId=ids[0],bId=ids[1],homeAwayVerified=False)
        except SKIP:
            feed.count['skipped']+=1

    if year<=now().year:
        feed.collect(RLP_HOST+slug+'-'+str(year)+'/summary.html',league_table,year,slug)
    feed.doc.setdefault('history',{})[url]=iso(now())

def union_sheet(feed,url,body,row):
    # Read the public match-centre JSON literal only, never execute scripts.
    i=body.index('game:{"comp":')+5
    game=json.JSONDecoder().raw_decode(body,i)[0]
    check(row['id']=='rugbypass-'+key(game['id']) and game['finished'] and game['hasTeamSheets'])
    check(instant(game['date'])==instant(row['start']))
    lineups=[]
    for j,side in enumerate(('home','away')):
        team=game[side+'Team']
        check(key(team['id'])==row[('aId','bId')[j]] and team['score']==row['score'][j])
        players=game[side+'Players']
        check(15<=len(players)<=25 and len({p['id'] for p in players})==len(players))
        check([p['pos_id'] for p in players[:15]]==list(range(1,16)))
        names=[clean(p['fname']) for p in players]
        check(all(names))
        lineups.append(names)
    if clean(game.get('referee')):row['officials']=[clean(game['referee'])]
    row.update(lineups=lineups,lineupStarters=[15,15],lineupCheckedAt=iso(now()))

def league_sheet(feed,url,body,row):
    # Require the official displayed pair and full-time score as well as the
    # match URL before associating any players, substitutes or officials.
    raw=re.search(r'<tbody id="match_info">(.*?)</tbody>',body,re.S)[1]
    match_info=' '.join(html.unescape(re.sub(r'<[^>]*>',' ',raw)).split())
    check(url[8:] in match_info and 'Status Completed' in match_info)
    date=datetime.fromisoformat(row['date'])
    check(re.search(r'\b'+str(date.day)+r'(?:th|st|nd|rd) '+date.strftime('%B, %Y'),match_info))
    head=body.split('data-section="match_info"',1)[0][-1800:]
    text=' '.join(html.unescape(re.sub(r'<[^>]+>',' ',head)).split()).casefold()
    expected=(row['a']+' '+str(row['score'][0])+' – '+str(row['score'][1])+' '+row['b']).casefold()
    check(expected in text)
    sides=[[],[]]
    table=re.search(r'<tbody id="match_teams">(.*?)</tbody>',body,re.S)[1]
    starters=0
    for tr in re.findall(r'<tr[^>]*>(.*?)</tr>',table,re.S):
        if '/players/' not in tr:continue
        cols=re.findall(r'<td\b[^>]*>(.*?)</td>',tr,re.S)
        check(len(cols)==4)
        for j,col in enumerate([cols[0],cols[-1]]):
            if '/players/' in col:
                name=visible(re.search(r'<a href="/players/\d+">(.*?)</a>',col,re.S)[1])
                check(name and name not in sides[j])
                sides[j].append(name)
        if 'title="Bench"' not in tr:
            starters+=1
    check(starters==13 and all(13<=len(team)<=20 for team in sides))
    row.update(lineups=sides,lineupStarters=[13,13],lineupCheckedAt=iso(now()))

def match_sheets(feed,provider,count):
    todo=[]
    for m in list(feed.rows.values()):
        if m['provider']!=provider or m['status']!='completed' or m.get('lineups'):continue
        if m.get('lineupTried') and instant(m['lineupTried'])>now()-timedelta(days=14):continue
        if provider=='RugbyPass' and not re.fullmatch(r'https://www\.rugbypass\.com/live/[a-z0-9-]+/\?g=\d+',m['source']):continue
        if provider=='Rugby League Project' and not re.fullmatch(r'https://www\.rugbyleagueproject\.org/matches/\d+',m['source']):continue
        todo.append(m)
    todo.sort(key=lambda m:(m['date'],m['id']),reverse=True)
    for m in todo[:count]:
        if time.monotonic()>feed.reader.deadline:return
        if feed.reader.pause.get(urlsplit(m['source']).hostname,0)>time.time():return
        feed.collect(m['source'],union_sheet if provider=='RugbyPass' else league_sheet,m)
        if not m.get('lineups'):m['lineupTried']=iso(now())

def rugby_league(f,full):
    year=now().year
    jobs=[]
    for y in range(year+int(now().month>=11),year-8,-1):
        for slug in RLP:
            if y>year and slug not in ('super-league','championship'):continue
            if y<year-3 and slug!='super-league':continue
            if slug=='women-s-super-league' and y<2024:continue
            jobs.append((slug,y))
    if not full:jobs=rotate([j for j in jobs if j[1]>=year-1],2)
    for slug,y in jobs:
        url=RLP_HOST+slug+'-'+str(y)+'/results-league.html'
        last=f.doc.get('history',{}).get(url)
        if last and instant(last)>now()-timedelta(hours=6 if y>=year else 30*24):continue
        f.collect(url,league,y,slug)
    match_sheets(f,'Rugby League Project',8 if full else 2)

def rugby_union(f,full):
    for slug in UNION if full else rotate(list(UNION),5):
        f.collect('https://www.rugbypass.com/'+slug+'/fixtures-results/',union,slug)
    match_sheets(f,'RugbyPass',8 if full else 2)

def daily_board(feed,url,body):
    # Public daily listings include additional leagues without a season page.
    # Require a visible sport-specific link, a matching fixture ID, and a
    # reconciled score for finals. Keep the existing tournament source.
    sport=feed.sport
    sid={'handball':7,'cricket':5}[sport]
    obj=DECODE(re.search(r'<script[^>]*>(window\.__NUXT__=.*?)</script>',body,re.S)[1])['data'][0]['matchesData']
    teams={t['id']:t for t in obj['teams'] if t.get('sportId')==sid and t.get('id')}
    countries={c['id']:clean(c.get('name')) for c in obj['countries'] if c.get('id')}
    comps={c['id']:c for c in obj['competitions'] if c.get('sportId')==sid and c.get('id')}
    links={k.split('/')[-1]:AI+k[1:] for k in re.findall(r'href="(/'+sport+r'/match-[a-zA-Z0-9-]+/[a-z0-9]+)"',body)}
    check(comps and teams and links)
    for m in obj['matches']:
        try:
            cid=m['competition']['id']
            comp=comps[cid]
            check(m['sportId']==sid and m['id'] in links)
            mid='aiscore-'+sport+'-'+key(m['id'])
            old=feed.rows.get(mid)
            if old and old['status']=='completed':continue
            a,b=[teams[m[k]['id']] for k in ('homeTeam','awayTeam')]
            check(a['id']!=b['id'])
            start=datetime.fromtimestamp(m['matchTime'],UTC)
            check(abs((start-now()).total_seconds())<=48*3600)
            name=clean(comp['name'])
            # Other domestic cricket archives can cover the same match on
            # a local date. Only add new bilateral series from a daily list.
            if sid==5 and cid not in COMP[sport] and not re.search(r'\bvs\b',name,re.I):continue
            country=countries.get((comp.get('country') or {}).get('id')) or 'World'
            score=won=None
            info={}
            if (m['matchStatus'],m['statusId'])==(1,1):
                if old:continue
                status='scheduled'
            elif (m['matchStatus'],m['statusId'])==(3,100) or m['matchStatus']==2:
                status='completed' if m['matchStatus']==3 else 'live'
                if sid==7:
                    sc=m['commonScore']
                    score=sc['ft']
                    check(valid(score))
                    if status=='completed':
                        check(valid(sc['p1']) and valid(sc['p2']) and [sum(v) for v in zip(sc['p1'],sc['p2'])]==score)
                        info['periods']=[sc['p1'],sc['p2']]
                        won=winner(score)
                else:
                    score=m['ckScores']['ft']
                    check(valid(score,2000))
                    if status=='completed':won={1:'a',2:'b'}[m['ckScores']['winner']]
            else:continue
            feed.add(mid,'AiScore',links[m['id']],name,country,clean(a['name']),clean(b['name']),start,status,score,won,
                     aId=key(a['id']),bId=key(b['id']),competitionId=cid,gender='Women' if 'Women' in name else '',
                     season=(old or {}).get('season',str(start.year)),homeAwayVerified=False,**info)
        except SKIP:
            feed.count['skipped']+=1

def boards(feeds,full):
    today=now().astimezone(THAI).date()
    ranks={str(today+timedelta(days=n)):i for i,n in enumerate((0,1,-1))}
    jobs=[]
    for sport,keys in COMP.items():
        if sport not in feeds:continue
        f=feeds[sport]
        if full:
            for cid in keys:f.collect(AI+sport+'/tournament-/'+cid,tournament,cid)
        f.collect(AI+'en/today-matches/'+sport,daily_board)
        if full:continue
        # Include competitions discovered by the daily board. Both sports
        # share a deadline, so finish near dates before rotating either one.
        priority={}
        for m in list(f.rows.values()):
            cid=m.get('competitionId')
            if cid in keys and m['date'] in ranks:
                priority[cid]=min(priority.get(cid,3),ranks[m['date']])
        candidates=dict.fromkeys([*rotate(keys,3),*priority])
        selected=sorted(candidates,key=lambda cid:priority.get(cid,3))[:7]
        jobs.extend((priority.get(cid,3),sport,cid) for cid in selected)
    for _,sport,cid in sorted(jobs,key=lambda job:job[0]):
        feeds[sport].collect(AI+sport+'/tournament-/'+cid,tournament,cid)

def ball_by_ball(f,full):
    # Fetch missing tournaments first, then the oldest eligible archives.
    for code in sorted(ARCHIVES,key=lambda c:f.doc.get('archives',{}).get(c,'')):
        stamp=f.doc.get('archives',{}).get(code)
        if stamp and instant(stamp)>now()-timedelta(days=2):continue
        f.collect(CS+code+'_json.zip',archive,code,binary=True)
        if not full:break


# 2026 global sports matches, TVEvents.org / Live2Sport LLC, CC BY 4.0.
# A closing market consensus. Neither the opening price nor the observation
# timestamp are published. Never substitute kickoff for the price time.
TV_PROVIDER='TVEvents.org / Live2Sport LLC'
TV_SLUG='nazarini/2026-global-multi-sport-results-odds-and-tv-rights'
TV_ZIP='https://www.kaggle.com/api/v1/datasets/download/'+TV_SLUG
TV_DATA='https://www.kaggle.com/datasets/'+TV_SLUG
TV_ATTR={'provider':TV_PROVIDER,'source':'https://tvevents.org/sports-api.php',
         'license':'https://creativecommons.org/licenses/by/4.0/','archive':TV_DATA,
         'note':'Filtered, matched and reformatted results and closing market consensus, 2026.'}

def tv_records(blob,sports):
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        name='tvevents_global_sports_matches_2026.csv'
        check(z.namelist()==[name] and z.getinfo(name).file_size<=140000000)
        with io.TextIOWrapper(z.open(name),encoding='utf-8-sig',newline='') as data:
            reader=csv.DictReader(data)
            check({'sport','match_id','league','kickoff_utc','odds_home','odds_draw','odds_away'}<=set(reader.fieldnames))
            for item in reader:
                if item['sport'] in sports:yield item

def tv_quote(row,checked):
    keys=['odds_home','odds_away']
    if row['odds_draw']:keys.insert(1,'odds_draw')
    if len(keys)==2 and row['sport'] in ('handball','soccer','futsal'):return
    try:prices=[float(row[k]) for k in keys]
    except (ValueError,TypeError):return
    if not all(1<p<=10000 for p in prices):return
    if not .95<=sum(1/p for p in prices)<=1.4:return
    return dict(provider=TV_PROVIDER,book='TVEvents · รวม',market='1x2' if len(keys)==3 else 'ha',
                prices=prices,phase='close',at=None,checkedAt=checked,source=TV_DATA,matchId=row['match_id'])

def tv_team(name):
    return re.sub(r'[^\w]+','',name.casefold())


def tv_add(f,r,days,checked):
    mid='tvevents-'+key(r['match_id'])
    check(r['match_id'].isdigit())
    a,b=[clean(r[k+'_team']) for k in ('home','away')]
    title,country=clean(r['league']),clean(r['country']) or 'World'
    check(title and a and b and a!=b)
    start=instant(r['kickoff_utc'])
    check(start.year==2026 and start<now())
    score=[int(r[k+'_score']) for k in ('home','away')]
    check(valid(score,2000 if f.sport=='cricket' else 200) and sum(score)>0)
    check(r['final_score']==':'.join(map(str,score)))
    won={'H':'a','A':'b','D':'draw'}[r['outcome']]
    check(won==winner(score))
    q=tv_quote(r,checked)
    # Match by both names in order, final scores and the published time or
    # local match day. Reject ambiguous fixtures and probable duplicates.
    names=(tv_team(a),tv_team(b))
    check(all(names) and names[0]!=names[1])
    other=[]
    uncertain=False
    for day in {str((start+timedelta(hours=h)).date()) for h in (-12,0,7,14)}:
        for m,ordered in days.get(day,()):
            if m.get('score') in [score,score[::-1]] or ordered in (names,names[::-1]):
                uncertain=True
                if (ordered==names and m['score']==score and m['winner']==won and
                    (instant(m['start'])==start if m.get('start') else day in (str(start.date()),str(start.astimezone(THAI).date())))):
                    other.append(m)
    if len(other)==1:
        m=other[0]
    elif uncertain:
        return
    else:
        extra={}
        parts=r['score_breakdown']
        if f.sport=='cricket':
            # Require an explicit winner for DLS, Super Over or multi-day play.
            actual=re.search(r'<strong>([^<>]+?) won by ',parts)
            check(won in ('a','b') and actual and tv_team(actual[1])==tv_team(a if won=='a' else b))
        else:
            halves=re.fullmatch(r'\((\d+):(\d+), (\d+):(\d+)\)',parts)
            if halves:
                x,y,z,w=map(int,halves.groups())
                if [x+z,y+w]==score:extra['periods']=[[x,y],[z,w]]
        if f.sport=='rugby':extra['division']=r['sport'].title()
        if re.search(r'\bWomen\b',title):extra['gender']='Women'
        f.add(mid,TV_PROVIDER,TV_DATA,title,country,a,b,start,'completed',score,won,
              season=str(start.year),homeAwayVerified=False,**extra)
        m=f.rows[mid]
    if q and not any(v.get('provider')==TV_PROVIDER for v in m.get('quotes',[])):
        m.setdefault('quotes',[]).append(q)
        f.count['closingQuotes']+=1

def tv_archive(feeds,blob=None):
    pending={s:f for s,f in feeds.items() if f.doc.get('tvEvents',{}).get('archive')!=TV_DATA}
    if not pending:return
    lookup={s:pending[s.split()[0]] for s in ('handball','cricket','rugby union','rugby league') if s.split()[0] in pending}
    try:
        if blob is None:blob=next(iter(pending.values())).reader.read(TV_ZIP,True)
        if not blob:return
        checked=iso(now())
        dates=defaultdict(lambda:defaultdict(list))
        for sport,f in pending.items():
            for m in f.rows.values():
                if m['provider']!=TV_PROVIDER and m['date'].startswith('2026-'):
                    dates[sport][m['date']].append((m,(tv_team(m['a']),tv_team(m['b']))))
        seen=set()
        for r in tv_records(blob,lookup):
            f=lookup[r['sport']]
            try:
                tv_add(f,r,dates[f.sport],checked)
                seen.add(f.sport)
            except SKIP:continue
        for sport in seen:
            f=pending[sport]
            f.doc['tvEvents']=dict(TV_ATTR,checkedAt=checked)
            f.count['successful']+=1
    except (OSError,zipfile.BadZipFile,EOFError,csv.Error,*SKIP) as exc:
        print('TVEvents archive skipped',str(exc)[:100],flush=True)

def run(full,sports=SPORTS):
    reader=Reader(full)
    feeds={sport:Feed(sport,reader) for sport in sports}
    full=full or not all(f.rows for f in feeds.values())
    # Parallelize across origins only. Each origin remains sequential and
    # respects its own request interval and any Retry-After deadline.
    with ThreadPoolExecutor(6) as pool:
        # A dated, licensed archive is downloaded only on the first backfill.
        # Fetch concurrently and join only once all native boards are complete.
        seed=full and any(f.doc.get('tvEvents',{}).get('archive')!=TV_DATA for f in feeds.values())
        archive_job=pool.submit(reader.read,TV_ZIP,True) if seed else None
        jobs=[pool.submit(boards,feeds,full)]
        if 'handball' in feeds:jobs.append(pool.submit(handball_history_and_squads,feeds['handball']))
        if 'rugby' in feeds:
            jobs.append(pool.submit(rugby_union,feeds['rugby'],full))
            jobs.append(pool.submit(rugby_league,feeds['rugby'],full))
        if 'cricket' in feeds:jobs.append(pool.submit(ball_by_ball,feeds['cricket'],full))
        for job in jobs:job.result()
    if archive_job:
        try:tv_archive(feeds,archive_job.result() or b'')
        except (OSError,*SKIP) as exc:print('TVEvents download skipped',str(exc)[:100],flush=True)
    errors=[]
    for f in feeds.values():
        try:f.save()
        except RuntimeError as e:errors.append(str(e))
    if errors:raise RuntimeError(', '.join(errors))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    mode=p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--refresh',action='store_true')
    mode.add_argument('--backfill',action='store_true')
    p.add_argument('--sport',choices=SPORTS)
    args=p.parse_args()
    run(args.backfill,[args.sport] if args.sport else SPORTS)
