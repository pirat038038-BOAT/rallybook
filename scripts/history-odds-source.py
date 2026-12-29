"""Retain the public Scores24 result-board prices for the same finished match.

The listed pair/1X2 is an aggregate, not a bookmaker, live feed, opening or
closing quote. checkedAt always describes our read, never an issue timestamp.
Run --refresh for bounded incremental sync. The static build only reads disk.
"""
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen
from email.utils import parsedate_to_datetime
import argparse, csv, gzip, hashlib, io, json, re, runpy, time, unicodedata, zipfile

ROOT = Path(__file__).resolve().parents[1]
PATH = 'data/history-odds-source/'
HOST = 'scores24.live'
BASE = 'https://' + HOST
SLUG = {'TT': 'table-tennis', 'VB': 'volleyball', 'BD': 'badminton', 'BB': 'basketball',
        'FB': 'soccer', 'SN': 'snooker', 'FS': 'futsal', 'BS': 'baseball',
        'AF': 'american-football', 'IH': 'ice-hockey', 'HB':'handball','CR':'cricket','RG':'rugby'}
FEEDS = {'TT': 'TT', 'SN': 'EX-snooker', 'FS': 'EX-futsal', 'BS': 'BS-extra',
         'AF': 'AF-extra', 'IH': 'IH-extra'}
DAILY = {'FB': 'football', 'BD': 'badminton', 'BB': 'basketball', 'VB': 'volleyball'}
TH = timezone(timedelta(hours=7))
UTC = timezone.utc
def instant(s):
    if not isinstance(s, str):return None
    try:d = datetime.fromisoformat(s.replace('Z','+00:00'))
    except ValueError:return None
    return d if d.tzinfo else None

def read_disk(path):
    file = ROOT/path
    if file.is_file():return file.read_bytes()

def read(reader, path):
    try:raw=reader(path)
    except (FileNotFoundError, KeyError):return {}
    if not raw:return {}
    return json.loads(gzip.decompress(raw) if path.endswith('.gz') else raw)

def packed(doc):
    b=json.dumps(doc,ensure_ascii=False,allow_nan=False,sort_keys=True,separators=(',',':')).encode()
    return gzip.compress(b,mtime=0,compresslevel=6)

def valid(v,code):
    # Keep 1X2 regulation separate from match winners including extra periods.
    # Reject two-sided soccer, suspended legs and anomalous snapshots.
    n=3 if code in ('FB','FS','HB','RG') else 2
    return (isinstance(v,list) and len(v)==n and
            all(type(p) in (int,float) and 1<p<=10000 for p in v)
            and .90<=sum(1/p for p in v)<=1.45)

def sources(code,reader,now,history=False):
    if code in FEEDS:
        paths=['dist/center-feeds/'+FEEDS[code]+'.json.gz']
    elif code in ('HB','CR','RG'):
        return
    else:
        sport=DAILY[code]
        days=read(reader,'dist/sports-daily/index.json').get('sports',{}).get(sport,{}).get('dates',{})
        paths=['dist/sports-daily/'+sport+'/'+d+'.json.gz' for d in sorted(days,reverse=True)
               if re.fullmatch(r'\d{4}-\d\d-\d\d',d) and d<=str(now.astimezone(TH).date())]
        if not history and paths:
            # Cover recent days and rotate over older files without rescanning
            # the whole sports archive on each scheduled execution.
            n=int(now.timestamp()//3600)%len(paths)
            paths=list(dict.fromkeys(paths[:3]+[paths[n]]))
    prefix=BASE+'/en/'+SLUG[code]+'/m-'
    for path in paths:
        for m in read(reader,path).get('matches',[]):
            if m.get('provider')!='Scores24' or m.get('status')!='completed':continue
            src=m.get('source') or ''
            if not src.startswith(prefix):continue
            slug=src[len(prefix):]
            if not re.fullmatch(r'[\w-]{1,180}',slug,re.ASCII):continue
            idparts=m.get('id','').split('-',2)
            if len(idparts)!=3 or idparts[0]!='scores24' or not re.fullmatch('[a-zA-Z0-9_-]{1,64}',idparts[2]):continue
            start=instant(m.get('start'))
            if not start or start>=now or str(start.astimezone(TH).date())!=m.get('date'):continue
            names=[m.get(k) for k in ('a','b')]
            if not all(isinstance(v,str) and v.strip() for v in names) or names[0]==names[1]:continue
            points=m.get('score')
            if not isinstance(points,list) or len(points)!=2 or not all(re.fullmatch(r'[0-9]{1,3}',str(x)) for x in points):continue
            if m.get('identityReview') or m.get('sourceConflicts') or m.get('historyIdentityReview'):continue
            yield [slug,idparts[2],m['start'],*names,*map(int,points)]

def page(code,items):
    args=[('lang','en'),('audience','en')]+[(f'slugs[{SLUG[code]}][{i}]',row[0]) for i,row in enumerate(items)]
    return BASE+'/rapi/localized/matches/markets?'+urlencode(args)

def batches(code,rows):
    chunk=[]
    for r in rows:
        if len(chunk)>=78 or len(page(code,chunk+[r]))>7000:
            yield chunk
            chunk=[]
        chunk.append(r)
    if chunk:yield chunk

def parse(code,items,data,stamp):
    candidates={}
    slug_counts=Counter(r[0] for r in items)
    for row in data:
        if not isinstance(row,dict) or row.get('sport_slug')!=SLUG[code]:continue
        key=(row.get('slug'),str(row.get('id')))
        if key in candidates:
            candidates[key]=None
            continue
        candidates[key]=None
        if row.get('is_live') or row.get('isLive') or row.get('suspended'):continue
        markets=row.get('markets')
        if not isinstance(markets,list) or any(not isinstance(v,dict) or v.get('suspended') or
               v.get('period','match')!='match' or v.get('live') for v in markets):continue
        sides={v.get('name'):v.get('value') for v in markets if v.get('name') in ('w1','x','w2')}
        if len(sides)!=sum(v.get('name') in ('w1','x','w2') for v in markets):continue
        v=[sides.get(k) for k in ('w1','x','w2') if k in sides]
        if not {'w1','w2'}.issubset(sides) or not valid(v,code):continue
        candidates[key]=v
    return {r[1]:r+[v,stamp] for r in items if slug_counts[r[0]]==1 and (v:=candidates.get(tuple(r[:2])))}

def collect(code,chunk):
    url=page(code,chunk)
    with urlopen(Request(url,headers={'User-Agent':'Rallybook/1.0 (+https://rallybook-sports.pirat038038.workers.dev/)'}),timeout=8) as response:
        if response.url!=url:raise ValueError('Unexpected redirect')
        data=response.read(1_000_001)
    if len(data)>1_000_000:raise ValueError('Market board too large')
    board=json.loads(data)['data']
    if not isinstance(board,list):raise ValueError('Unexpected response')
    stamp=datetime.now(UTC).isoformat(timespec='seconds').replace('+00:00','Z')
    return parse(code,chunk,board,stamp)

def pause(exc):
    retry=exc.headers.get('Retry-After','') if exc.headers else ''
    until=time.time()+21600
    try:
        if retry:until=max(until,time.time()+int(retry) if retry.isdigit() else parsedate_to_datetime(retry).timestamp())
    except (ValueError,TypeError,OverflowError):pass
    return int(until)

# Dated public scoreboards fill gaps in ESPN, Cricsheet and AiScore results.
# Cross-feed prices require the identical kickoff instant, displayed orientation,
# both names, final score and final winner. Never infer a quote from a date.
BOARDS=('AF','CR','HB','BS','SN','RG')
def candidate(code,m,now):
    t=instant(m.get('matchDate'))
    if (not t or t>=now or not m.get('hasOdds') or m.get('isFinished')!=True or m.get('isLive')
            or m.get('sportSlug')!=SLUG[code] or str(m['status'].get('code'))!='100'
            or not re.fullmatch(r'[a-zA-Z0-9_-]{1,180}',m['slug'])):return
    if (not isinstance(m.get('resultScores'),list) or any(not isinstance(p,dict) for p in m['resultScores'])
            or not isinstance(m.get('resultScore'),str) or len(m.get('teams',[]))!=2):return
    score=m.get('resultScore') or ''
    if [p.get('value') for p in m['resultScores'] if p.get('type')=='FT']!=[score]:return
    if code=='CR':
        # Single-innings scores only. Never relabel a multi-innings Test,
        # a tied super over, abandoned match or adjusted target.
        if not re.fullmatch(r'\d{1,3}/\d{1,2}\([\d.]+\):\d{1,3}/\d{1,2}\([\d.]+\)',score):return
        x,y=(int(v.split('/')[0]) for v in score.split(':'))
    elif re.fullmatch(r'\d{1,3}:\d{1,3}',score):x,y=map(int,score.split(':'))
    else:return
    if (x==y and code not in ('HB','RG')) or m.get('winner')!=(1 if x>y else 2 if x<y else 3):return
    a,b=[r['name'] for r in m['teams']]
    if not a or not b or norm(a)==norm(b):return
    row=[m['slug'],str(m['id']),m['matchDate'],a,b,x,y]
    if code in ('CR','RG'):row.append(m['competition'])
    return row

def result_board(code,day,now):
    path=f'{BASE}/en/{SLUG[code]}/{day}'
    source=download(path,10_000_000).decode()
    board=runpy.run_path(str(ROOT/'scripts/extra-markets.py'))['board']
    for m in board(SLUG[code],source,day,now.isoformat()):
        if (row:=candidate(code,m,now)) and str(instant(row[2]).astimezone(UTC).date())==day:
            yield row

def refresh(read_committed, *, limit=6, history=False):
    """Refresh recent missing pairs first, then rotate to older fixtures.

    One bounded batch at a time. Missing prices back off for one week.
    An unavailable source cannot erase a previous observation.
    """
    now=datetime.now(UTC)
    clock=int(now.timestamp())
    state=read(read_committed,PATH+'checkpoint.json')
    policies=read(read_committed,'data/sports-source-backoff.json')
    policy=policies.get(HOST,{})
    feeds=read(read_committed,'dist/center-feeds/TT.json.gz')
    prior=instant(feeds.get('retryAfter'))
    del feeds
    if (clock<max(state.get('next',0),policy.get('retryAfter',0))
            or prior and prior>now):return {}
    failed={i:d for i,d in state.get('absent',{}).items() if d>clock}
    files={}
    turn=state.get('turn',0)
    other=list(SLUG)[1:]
    # Rotate public boards for the latest completed UTC day once per sport
    # across the day. Count the board itself in the same request budget.
    board=BOARDS[clock//3600%len(BOARDS)]
    sequence=list(dict.fromkeys(['TT',board]+other[turn:]+other[:turn]))
    calls=0
    cutoff=time.monotonic()+30
    for code in sequence:
        if calls>=limit or time.monotonic()>=cutoff:break
        if code!='TT':turn=(other.index(code)+1)%len(other)
        path=PATH+code+'.json.gz'
        doc=read(read_committed,path)
        rows={}
        stream=sources(code,read_committed,now,history)
        for r in stream:
            if r[1] in doc or code+'/'+r[1] in failed:continue
            if rows.setdefault(r[1],r)!=r:rows[r[1]]=None
        day=str(now.date()-timedelta(days=1))
        if code==board and state.get(code)!=day and calls+1<limit:
            calls+=1
            try:
                if calls>1:time.sleep(1)
                for r in result_board(code,day,now):
                    if r[1] not in doc and code+'/'+r[1] not in failed:rows.setdefault(r[1],r)
                state[code]=day
            except HTTPError as exc:
                if exc.code in (401,403,429):
                    state['next']=pause(exc)
                    cutoff=0
                    break
            except (OSError,KeyError,TypeError,AttributeError,ValueError):
                pass
        work=sorted((r for r in rows.values() if r),key=lambda r:r[2],reverse=True)
        before=len(doc)
        cap=limit if history else (2 if code=='TT' else 1)
        for n,chunk in enumerate(batches(code,work)):
            if n>=cap or calls>=limit or time.monotonic()>=cutoff:break
            if calls:time.sleep(1)
            calls+=1
            try:
                quotes=collect(code,chunk)
            except HTTPError as exc:
                if exc.code in (401,403,429):
                    state['next']=pause(exc)
                    cutoff=0
                print('::warning::Scores24 price board',code,'HTTP',exc.code,flush=True)
                break
            except (OSError,KeyError,TypeError,AttributeError,ValueError) as exc:
                print('::warning::Retaining Scores24 prices',code,type(exc).__name__,flush=True)
                break
            doc.update(quotes)
            for r in chunk:
                if r[1] not in quotes:failed[code+'/'+r[1]]=clock+7*86400
        if len(doc)>before:
            files[path]=packed(doc)
            print('Archived Scores24 prices',code,len(doc)-before,'total',len(doc),flush=True)
    kaggle_pause=max(policies.get(h,{}).get('retryAfter',0)
                     for h in ('www.kaggle.com','storage.googleapis.com'))
    if clock>=max(kaggle_pause,state.get('ufc',0)) and time.monotonic()<cutoff:
        try:files.update(ufc_refresh(read_committed))
        except (ValueError,KeyError,TypeError,AttributeError,OSError,zipfile.BadZipFile,csv.Error) as exc:
            print('::warning::Retaining UFC archive',type(exc).__name__,flush=True)
        state['ufc']=clock+7*86400
    state.update(turn=turn,absent=failed,next=max(state.get('next',0),clock+2700))
    files[PATH+'checkpoint.json']=json.dumps(state,sort_keys=True,separators=(',',':')).encode()
    return files

def norm(v):
    return ' '.join(v.split()).casefold()

def signature(start,a,b,x,y):
    return start,norm(a),norm(b),x,y

def points(r):
    match=re.fullmatch(r'(\d+)\s*[-–:]\s*(\d+)',r.get('score') or '')
    if match:return tuple(map(int,match.groups()))

def attach(r,source,provider,book,prices,checked=None,phase='archive'):
    if r.get('prices') or (r.get('history') or {}).get('closing') or r.get('historyIdentityReview') or r.get('sourceConflicts'):return 0
    if r.get('provider'):r.setdefault('matchProvider',r['provider'])
    if r.get('source'):r.setdefault('matchSource',r['source'])
    if r.get('checkedAt'):r.setdefault('matchCheckedAt',r['checkedAt'])
    for key in ('tickAt','at','checkedAt'):r.pop(key,None)
    r.update(provider=provider,book=book,prices=prices,source=source,addedPrice=True,phase=phase)
    if checked:r['checkedAt']=checked
    return 1

# The two source archives below publish host dates only. Never use the
# date-only fallback for the other providers or events with a kickoff.
DATE_ONLY={('RG','Championship'):('Rugby League Project','Championship'),
           ('CR','T20 Vitality Blast'):('Cricsheet','Vitality Blast Men')}

def apply_scores(code,records,now,doc,meta=None):
    if not doc:return 0
    by_key=defaultdict(list)
    dated=defaultdict(list)
    for mid,row in doc.items():
        slug,id_,start,a,b,x,y,*extra,odds,stamp=row
        kickoff=instant(start)
        checked=instant(stamp)
        if (not kickoff or not checked or not kickoff<=checked<=now or mid!=id_
                or not valid(odds,code) or not re.fullmatch(r'[\w-]{1,180}',slug,re.ASCII)):continue
        src=BASE+'/en/'+SLUG[code]+'/m-'+slug
        key=signature(kickoff,a,b,x,y)
        by_key[key].append((src,id_,odds,stamp))
        if extra and (date_pair:=DATE_ONLY.get((code,extra[0]))):
            day=str(kickoff.astimezone(ZoneInfo('Europe/London')).date())
            dated[date_pair,signature(day,a,b,x,y)].append((key,False))
            dated[date_pair,signature(day,b,a,y,x)].append((key,True))
    matches=defaultdict(list)
    for uid,rows in records.items():
        for r in rows:
            if (code not in BOARDS and (r.get('matchProvider') or r.get('provider'))!='Scores24' and
                    not (r.get('source') or '').startswith(BASE+'/en/')):continue
            if r.get('status')!='completed' or not (score:=points(r)):continue
            t=instant(r.get('start'))
            if not t and not r.get('start') and dated and meta:
                pair=(r.get('matchProvider') or r.get('provider'),meta[uid]['league'])
                possible=dated.get((pair,signature(r['date'],r['a'],r['b'],*score)),[])
                if len(possible)==1:
                    key,rev=possible[0]
                    matches[key].append((r,rev))
                continue
            if not t or str(t.astimezone(TH).date())!=r['date']:continue
            key=signature(t,r['a'],r['b'],*score)
            if key in by_key:matches[key].append((r,False))
    added=0
    for key,candidates in matches.items():
        if len(candidates)!=1 or len(by_key[key])!=1:continue
        r,rev=candidates[0]
        src,mid,odds,stamp=by_key[key][0]
        if r.get('historyIdentityReview') or r.get('sourceConflicts'):continue
        if (r.get('matchProvider') or r.get('provider'))=='Scores24':
            if r.get('source') and r['source']!=src:continue
            if r['id'].startswith('scores24-') and r['id'].split('-',2)[-1]!=mid:continue
        elif r.get('source')!=src and code not in BOARDS:continue
        x,y=key[-2:]
        if rev:x,y,odds=y,x,odds[::-1]
        if r.get('winner')!=('a' if x>y else 'b' if y>x else 'draw'):continue
        if code in ('FB','FS','HB','RG') and (r.get('et') or r.get('pen')):continue
        added+=attach(r,src,'Scores24','Scores24 · รวม',odds,stamp)
    return added


# Additional free public archives. Keep attribution and versions in NOTICE.md.


KAGGLE='https://www.kaggle.com/api/v1/datasets/'
UFC='mdabbert/ultimate-ufc-dataset'
UFC_DOC=PATH+'ufc.json.gz'
NORTH={'IH':'IH-IHNHL'}
NY=ZoneInfo('America/New_York')
SBR='flancast90/sportsbookreview-scraper/1a820e50c6fbd0276cde073c22bfffae78930868/data/'
PIN='minmaxxxer/pinnacle-historical-odds/40a92b99714405aadffaf6738a6a145963b05cd9/data/leagues/'
STATIC={
 'IH':(SBR+'nhl_archive_10Y.json','399b65039c909907011827907285ede97982b3ce89e6224c323c5031c2885168'),
 'PIN':(PIN+'nhl-pinnacle-historical-odds-2024-25.csv','06126462a77cf69e7a40cfd417c93fc0d240fc75ea03481fb516d199eb232911'),
}

def download(url,limit):
    with urlopen(Request(url,headers={'User-Agent':'Rallybook/1.0'}),timeout=18) as response:
        target=urlsplit(response.url)
        if target.scheme!='https' or target.hostname not in (urlsplit(url).hostname,'storage.googleapis.com'):
            raise ValueError('Unexpected download host')
        b=response.read(limit+1)
    if len(b)>limit:raise ValueError('Oversized download')
    return b

def american(a,b):
    try:
        prices=[float(a),float(b)]
    except (ValueError,TypeError):return
    if not all(100<=abs(v)<=100000 for v in prices):return
    odds=[round(1+(v/100 if v>0 else -100/v),5) for v in prices]
    if valid(odds,'moneyline'):return odds

def fighter(s):
    return ' '.join(''.join(x for x in unicodedata.normalize('NFKD',s.casefold())
                            if not unicodedata.combining(x)).split())

def ufc_doc(raw,version):
    out=[]
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        file=z.getinfo('ufc-master.csv')
        if file.file_size>12_000_000:raise ValueError('Oversized UFC file')
        with z.open(file) as stream:
            for r in csv.DictReader(io.TextIOWrapper(stream,encoding='utf-8-sig')):
                q=american(r['R_odds'],r['B_odds'])
                a,b=r['R_fighter'],r['B_fighter']
                d=date.fromisoformat(r['date'])
                if (not q or not a or not b or fighter(a)==fighter(b)
                        or r['Winner'] not in ('Red','Blue') or d>=datetime.now(UTC).date()):continue
                out.append([str(d),a,b,0 if r['Winner']=='Red' else 1,q])
    return dict(version=version,rows=out)

def ufc_refresh(reader):
    old=read(reader,UFC_DOC)
    info=json.loads(download(KAGGLE+'view/'+UFC,2_000_000))
    version=info['currentVersionNumber']
    if (info['ref']!=UFC or info.get('licenseName')!='Attribution 4.0 International (CC BY 4.0)'
            or type(version) is not int or version<=old.get('version',0)):return {}
    raw=download(KAGGLE+'download/'+UFC+'?datasetVersionNumber='+str(version),4_000_000)
    new=ufc_doc(raw,version)
    if len(new['rows'])<max(4000,len(old.get('rows',[]))):return {}
    return {UFC_DOC:packed(new)}

def mma_apply(meta,records,doc):
    if not doc:return 0
    index=defaultdict(list)
    for day,a,b,w,odds in doc['rows']:
        if valid(odds,'MMA'):
            names=(fighter(a),fighter(b))
            index[frozenset(names)].append((date.fromisoformat(day),names[w],names,odds))
    matches=defaultdict(list)
    for uid,rows in records.items():
        if meta[uid]['league']!='UFC':continue
        for r in rows:
            if (r.get('status')!='completed' or r.get('winner') not in ('a','b')
                    or not r['id'].startswith('espn-ufc-')):continue
            t=instant(r.get('start'))
            if not t or str(t.astimezone(TH).date())!=r['date']:continue
            pair=(fighter(r['a']),fighter(r['b']))
            # The UFC CSV publishes an event date, ESPN publishes an instant.
            # Preserve only a unique matching date, both names AND winner.
            possible=[q for q in index.get(frozenset(pair),[]) if q[0] in
                      (t.astimezone(NY).date(), t.astimezone(UTC).date(),t.astimezone(TH).date())]
            if len(possible)!=1:continue
            d,won,names,odds=possible[0]
            if fighter(r[r['winner']])!=won:continue
            matches[d,names].append((r, odds if names==pair else odds[::-1]))
    link=f"https://www.kaggle.com/datasets/{UFC}/versions/{int(doc['version'])}"
    return sum(attach(r,link,'mdabbert · Kaggle · CC BY 4.0','BestFightOdds · mdabbert',odds)
               for match in matches.values() if len(match)==1 for r,odds in match)

def static_archive(code,raw):
    _,digest=STATIC[code]
    if hashlib.sha256(raw).hexdigest()!=digest:raise ValueError('Unexpected archive hash')
    if code=='PIN':
        for r in csv.DictReader(io.StringIO(raw.decode())):
            if (r['league']!='NHL' or r['open_draw'] or r['close_draw']
                    or not instant(r['start_time_utc'])):continue
            try:
                p,q=[[float(r[k+'_home']),float(r[k+'_away'])] for k in ('open','close')]
                x,y=int(r['home_score']),int(r['away_score'])
            except ValueError:continue
            if valid(p,'IH') and valid(q,'IH') and x!=y:
                yield [r['start_time_utc'],r['home'],r['away'],x,y,p,q]
        return
    for r in json.loads(raw):
        try:
            d=datetime.strptime(str(int(r['date'])),'%Y%m%d')
            x,y=int(r['home_final']),int(r['away_final'])
        except (TypeError,ValueError):continue
        a,b=r['home_team'],r['away_team']
        if (not a or not b or a==b or x==y or min(x,y)<0
                or d.year<2011):continue
        op=american(r['home_open_ml'],r['away_open_ml'])
        cl=american(r['home_close_ml'],r['away_close_ml'])
        if cl:yield [str(d.date()),a,b,x,y,op,cl]

def archive_files():
    for key,(path,digest) in STATIC.items():
        raw=download('https://raw.githubusercontent.com/'+path,20_000_000)
        yield PATH+'static-'+key+'.json.gz',packed(list(static_archive(key,raw)))

def club(s):
    return re.sub('[^a-z0-9]','',s.casefold())

def series_dates(r,code):
    t=instant(r.get('start'))
    if t:
        if str(t.astimezone(TH).date())!=r['date']:return ()
        return (t.astimezone(NY).date(),)
    if code=='IH' and r['id'].startswith('market-na-') and r.get('dateBasis')=='source':
        # NHL source dates are unzoned. A night game may fall on the next
        # date. Reject any ambiguous pair in this window, even across scores.
        d=date.fromisoformat(r['date'])
        return (d,d-timedelta(days=1))
    return ()

def north_apply(code,meta,records,kind,doc):
    if not doc:return 0
    games=[r for uid,rows in records.items() if meta[uid]['division']==NORTH[code]
           for r in rows if r.get('status')=='completed' and points(r)]
    all_names={club(r[k]) for r in games for k in ('a','b')}
    pinnacle=kind=='PIN'
    def team(n):
        if not isinstance(n,str):return None
        token=club(n)
        if not token:return None
        if pinnacle:return token
        # Unique franchise nickname within this league only.
        candidates=[s for s in all_names if s.endswith(token)]
        return candidates[0] if len(candidates)==1 else None
    lookup=defaultdict(list)
    for day,a,b,x,y,op,cl in doc:
        if not valid(cl,code) or (op and not valid(op,code)):continue
        key=(instant(day).astimezone(NY).date() if pinnacle else date.fromisoformat(day),team(a),team(b))
        if all(key):lookup[key].append((x,y,op,cl,instant(day) if pinnacle else None))
    joined=defaultdict(list)
    for r in games:
        days=series_dates(r,code)
        keys=[(d,club(r['a']),club(r['b'])) for d in days]
        possible=[(key,q) for key in keys for q in lookup.get(key,())]
        if len(possible)==1:
            key,(x,y,op,cl,kick)=possible[0]
            if kick and r.get('start') and instant(r['start'])!=kick:continue
            if points(r)==(x,y) and r.get('winner')==('a' if x>y else 'b'):
                joined[key].append((r,op,cl))
    source='https://raw.githubusercontent.com/'+STATIC[kind][0]
    book,provider=('Pinnacle','minmaxxxer · MIT') if pinnacle else ('Sportsbook Review · รวม','Sportsbook Review · Finn Lancaster')
    added=0
    for games in joined.values():
        if len(games)!=1:continue
        r,op,cl=games[0]
        if r.get('history'):continue
        if attach(r,source,provider,book,cl,phase='close'):
            added+=1
            r['history']=dict(book=book,opening=op,closing=cl,openAt=None,closeAt=None,
                              provider=provider,source=source)
    return added

def football(source):
    out=[]
    for year in range(2000,2019):
        ref=f'{year%100:02d}{(year+1)%100:02d}'
        requested=read(read_disk,'data/season-gaps/fd-'+str(year)+'.json.gz')
        gap={(league,day,a,b,x,y) for league,day,start,a,b,x,y,price,_ in requested if not price and not start}
        if not gap:continue
        with zipfile.ZipFile(source/(ref+'.zip')) as archive:
            for league in sorted({r[0] for r in gap}):
                raw=archive.read(league+'.csv').decode('cp1252',errors='replace')
                for r in csv.DictReader(io.StringIO(raw)):
                    try:
                        d=r['Date'].strip()
                        day=datetime.strptime(d,'%d/%m/%Y' if len(d.split('/')[-1])==4 else '%d/%m/%y').date()
                        a,b=r['HomeTeam'].strip(),r['AwayTeam'].strip()
                        x,y=int(r['FTHG']),int(r['FTAG'])
                    except (TypeError,ValueError,KeyError,AttributeError):continue
                    if r.get('Div')!=league or (league,str(day),a,b,x,y) not in gap:continue
                    for prefix,name in [('IW','Interwetten'),('LB','Ladbrokes'),('GB','Gamebookers'),('SB','Sportingbet')]:
                        try:q=[float(r[prefix+k]) for k in 'HDA']
                        except (ValueError,KeyError,TypeError):continue
                        if valid(q,'FB'):
                            out.append([ref,league,str(day),a,b,x,y,name,q])
                            break
    return out

def football_apply(meta,records,doc):
    # Only exact imported Football-Data.co.uk CSV fixtures, in source order.
    lookup=defaultdict(list)
    for ref,league,day,a,b,x,y,book,odds in doc:
        if not valid(odds,'FB'):continue
        link=f'https://www.football-data.co.uk/mmz4281/{ref}/{league}.csv'
        lookup[link,day,a,b,x,y].append((book,odds))
    added=0
    for rows in records.values():
        for r in rows:
            if (not r['id'].startswith('fd-') or r.get('status')!='completed' or
                    r.get('provider')!='Football-Data.co.uk' or not (q:=points(r))):continue
            offers=lookup.get((r.get('source'),r['date'],r['a'],r['b'],*q),())
            if len(offers)==1:
                book,odds=offers[0]
                added+=attach(r,r['source'],r['provider'],book,odds)
    return added

def apply(code,meta,records,now):
    if code=='MMA':
        return mma_apply(meta,records,read(read_disk,UFC_DOC))
    if code not in SLUG:return 0
    total=apply_scores(code,records,now,read(read_disk,PATH+code+'.json.gz'),meta)
    if code=='FB':total+=football_apply(meta,records,read(read_disk,PATH+'old-fb.json.gz'))
    if code in NORTH:
        for kind in ('PIN','IH'):
            total+=north_apply(code,meta,records,kind,read(read_disk,PATH+'static-'+kind+'.json.gz'))
    return total

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    group=parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--refresh',action='store_true')
    group.add_argument('--static',action='store_true',help='Rebuild pinned North American archives')
    group.add_argument('--football-dir',type=Path,help='Rebuild from Football-Data.co.uk YYZZ.zip files')
    args=parser.parse_args()
    if args.football_dir:files=[(PATH+'old-fb.json.gz',packed(football(args.football_dir)))]
    else:files=archive_files() if args.static else refresh(read_disk).items()
    for path,data in files:
        file=ROOT/path
        file.parent.mkdir(exist_ok=True,parents=True)
        tmp=file.with_suffix('.tmp')
        tmp.write_bytes(data)
        tmp.replace(file)
