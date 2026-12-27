"""Public handball, cricket and rugby calendars. No credentials or JS runtime.

--backfill seeds tournament archives; --refresh prioritizes current dates and
rotates through season boards. Cricsheet runs and wickets are reductions of
the public ball-by-ball data (ODC-By 1.0), not inferred match outcomes.
"""
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
import gzip, html, io, json, re, runpy, time, zipfile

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
        self.deadline=time.monotonic()+(370 if full else 80)
        self.pause={}
        self.last={}
        policy=ROOT/'data/sports-source-backoff.json'
        if policy.exists():
            for host,state in json.loads(policy.read_bytes()).items():
                self.pause[host]=state.get('retryAfter',0)
    def read(self,url,binary=False):
        host=urlsplit(url).hostname
        if self.pause.get(host,0)>time.time() or time.monotonic()>self.deadline:
            return
        time.sleep(max(0,self.last.get(host,0)+0.5-time.monotonic()))
        try:
            cap=24000000 if binary else 11000000
            with urlopen(Request(url,headers={'User-Agent':'Rallybook/1.0'}),timeout=13 if self.full else 7) as r:
                check(r.geturl().startswith('https://'+host+'/'))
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
        self.doc.update(sport=self.sport,matches=sorted(self.rows.values(),key=lambda m:(m['date'],m.get('start') or '',m['id'])),
                        providerBackoff=active,lastRun={**self.count,'errors':self.errors})
        if self.count['successful']:self.doc['checkedAt']=iso(t)
        self.path.parent.mkdir(exist_ok=True,parents=True)
        tmp=self.path.with_suffix('.tmp')
        tmp.write_bytes(gzip.compress(json.dumps(self.doc,ensure_ascii=False,separators=(',',':')).encode(),mtime=0))
        tmp.replace(self.path)
        print(self.sport,len(self.rows),Counter(m['status'] for m in self.rows.values()),self.count,flush=True)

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

UNION={'premiership':'England','top-14':'France','united-rugby-championship':'World',
       'six-nations':'Europe','european-champions-cup':'World','internationals':'World',
       'the-rugby-championship':'World','rugby-world-cup':'World'}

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
                     homeAwayVerified=slug in ('premiership','top-14','united-rugby-championship'))
        except SKIP:
            feed.count['skipped']+=1

ARCHIVES=('icc_mens_t20_world_cup','icc_womens_t20_world_cup','icc_mens_cricket_world_cup',
          'icc_womens_cricket_world_cup','ipl','wpl')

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
                check(d['match_type'] in ('T20','ODI'))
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
                method=clean(out.get('method')) or ('Super Over' if out.get('eliminator') else '')
                if out.get('by'):
                    method=' · '.join(filter(None,[method,' '.join(f'{n} {k}' for k,n in out['by'].items())]))
                feed.add('cricsheet-'+f.filename[:-5],'Cricsheet',url,title,'India' if code in ('ipl','wpl') else 'World',
                         *teams,None,'completed',score,won,date=d['dates'][0],season=str(d['season']),gender=gender,
                         venue=clean(d.get('venue')),round=str(d['event'].get('match_number') or ''),
                         stage=clean(d['event'].get('stage')),method=method,homeAwayVerified=False,**extra)
            except SKIP:
                feed.count['skipped']+=1
    feed.doc['attribution']={'provider':'Cricsheet','source':'https://cricsheet.org/','license':ODC,
                             'note':'Adapted match facts and aggregated delivery totals.'}
    feed.doc.setdefault('archives',{})[code]=iso(now())

def visible(body):
    return clean(' '.join(html.unescape(re.sub(r'<[^>]+>',' ',body)).split()))

def league(feed,url,body,year):
    # Rugby League Project lists local dates and venue times without a zone.
    # Keep the host date rather than assigning all matches to a British clock.
    check('Super League' in body and '/seasons/super-league-'+str(year)+'/' in body)
    month=None
    stage=''
    for tr in re.findall(r'<tr\b[^>]*>(.*?)</tr>',body,re.S):
        head=re.search(r'<th colspan="10">(.*?)</th>',tr,re.S)
        if head:
            value=visible(head[1])
            if re.fullmatch(r'[A-Za-z]+ \d{4}',value):
                month=datetime.strptime(value,'%B %Y')
            else:stage=value
            continue
        cols=re.findall(r'<td\b[^>]*>(.*?)</td>',tr,re.S)
        if not month or len(cols)!=10 or '/matches/' not in cols[-1]:
            continue
        try:
            day,clock,a,x,b,y,_,venue,_,_=map(visible,cols)
            date=month.replace(day=int(day.split()[-1])).date()
            check(date.year==year and (not clock or clock[:3]==date.strftime('%a')))
            if day[0].isalpha():check(day[:3]==date.strftime('%b'))
            ids=[re.search('/seasons/super-league-'+str(year)+r'/([a-z0-9-]+)/summary.html',cols[i])[1] for i in (2,4)]
            mid=re.search(r'href="/matches/(\d+)"',cols[-1])[1]
            if x.isdigit() and y.isdigit():
                score=[int(x),int(y)]
                check(valid(score))
                status,won='completed',winner(score)
            elif not x and not y:
                status,score,won='scheduled',None,None
            else:continue
            feed.add('rlp-'+mid,'Rugby League Project','https://www.rugbyleagueproject.org/matches/'+mid,
                     'Super League','England',a,b,None,status,score,won,date=str(date),season=str(year),
                     division='Rugby League',round=stage,venue=venue,aId=ids[0],bId=ids[1],homeAwayVerified=False)
        except SKIP:
            feed.count['skipped']+=1

def run(full,sports=SPORTS):
    reader=Reader(full)
    feeds={sport:Feed(sport,reader) for sport in sports}
    full_list=full or not all(f.rows for f in feeds.values())
    if 'rugby' in feeds:
        f=feeds['rugby']
        current=now().year
        years=list(range(current,current-3,-1)) if full_list else [current]
        if now().month>=11:
            years.insert(0,current+1)
        for year in years:
            f.collect(f'https://www.rugbyleagueproject.org/seasons/super-league-{year}/results-league.html',league,year)
        for slug in UNION if full_list else rotate(list(UNION),4):
            f.collect('https://www.rugbypass.com/'+slug+'/fixtures-results/',union,slug)
    for sport,keys in COMP.items():
        if sport not in feeds:continue
        f=feeds[sport]
        if not full_list:
            today=now().astimezone(THAI).date()
            near={m.get('competitionId') for m in f.rows.values()
                  if str(today-timedelta(days=1))<=m['date']<=str(today+timedelta(days=1))}
            keys=list(dict.fromkeys(list(rotate(keys,3))+[i for i in keys if i in near]))[:7]
        for cid in keys:
            f.collect(AI+sport+'/tournament-/'+cid,tournament,cid)
    if 'cricket' in feeds:
        f=feeds['cricket']
        for code in ARCHIVES:
            stamp=f.doc.get('archives',{}).get(code)
            if not full and stamp and instant(stamp)>now()-timedelta(days=2):
                continue
            f.collect(CS+code+'_json.zip',archive,code,binary=True)
            if not full_list:break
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
