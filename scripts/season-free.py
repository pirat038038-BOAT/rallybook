"""Free public season imports. Static builds read only sanitized local rows."""
from collections import defaultdict,Counter
from datetime import datetime,timedelta,timezone
from pathlib import Path
from urllib.request import urlopen,Request
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo
import csv,gzip,io,json,re,runpy,sys,time,zipfile

ROOT=Path(__file__).resolve().parents[1]
FOLDER='data/season-gaps/'
TV=runpy.run_path(str(ROOT/'scripts/extra-field.py'))
KAGGLE='https://www.kaggle.com/api/v1/datasets/list?user=nazarini'
FD='https://www.football-data.co.uk/mmz4281/'
TH=timezone(timedelta(hours=7))
UK=ZoneInfo('Europe/London')
DIVISIONS='E0 SP1 I1 D1 F1 E1 P1 N1 B1 T1 SC0 G1 E2 E3 EC SP2 D2 I2 F2 SC1'.split()
TV_CODES={'soccer':'FB','basketball':'BB','volleyball':'VB','baseball':'BS','hockey':'IH',
          'american football':'AF','table tennis':'TT','snooker':'SN','futsal':'FS','handball':'HB',
          'rugby league':'RG','rugby union':'RG','cricket':'CR','boxing':'BOX','mma':'MMA'}
def packed(data):
    return gzip.compress(json.dumps(data,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode(),compresslevel=5,mtime=0)
def clean(t):
    return ' '.join((t or '').split())
def uk_year(start):
    return f'{start%100:02d}{(start+1)%100:02d}'
def football(raw,year):
    """One archive per season. Require a completed, scored match and consistent result."""
    games={}
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        for league in DIVISIONS:
            file=league+'.csv'
            if file not in z.namelist() or z.getinfo(file).file_size>2_000_000:continue
            data=z.read(file)
            try:s=data.decode('utf-8-sig')
            except UnicodeError:s=data.decode('cp1252',errors='replace')
            for r in csv.DictReader(io.StringIO(s)):
                if clean(r.get('Div'))!=league:continue
                a,b=(clean(r.get(k+'Team')) for k in ('Home','Away'))
                if not a or not b or a==b or max(len(a),len(b))>100:continue
                try:
                    x,y=int(r['FTHG']),int(r['FTAG'])
                    date=clean(r['Date'])
                    d=datetime.strptime(date,'%d/%m/%Y' if len(date.split('/')[-1])==4 else '%d/%m/%y')
                except (TypeError,ValueError,KeyError):continue
                if (not year<=d.year<=year+1 or min(x,y)<0 or max(x,y)>40
                        or clean(r.get('FTR'))!=('H' if x>y else 'A' if x<y else 'D')):continue
                t=clean(r.get('Time'));utc=None
                if re.fullmatch(r'(?:[01]?\d|2[0-3]):[0-5]\d',t):
                    h,m=map(int,t.split(':'))
                    d=d.replace(hour=h,minute=m,tzinfo=UK)
                    utc=d.astimezone(timezone.utc).isoformat()
                    d=d.astimezone(TH)
                day=d.date().isoformat()
                q=None
                for prefix,book in [('B365C','Bet365'),('PSC','Pinnacle'),('BWC','bwin'),
                                    ('B365','Bet365'),('PS','Pinnacle'),('BW','bwin'),('WH','William Hill')]:
                    try:prices=[float(r[prefix+k]) for k in 'HDA']
                    except (TypeError,ValueError,KeyError):continue
                    if all(1<p<=10000 for p in prices) and .94<=sum(1/p for p in prices)<=1.42:
                        q=[book,'close' if prefix.endswith('C') else 'archive',prices];break
                games[league,day,a,b]=[league,day,utc,a,b,x,y,q,clean(r.get('Referee'))]
    if len(games)<100:raise ValueError('Incomplete football archive')
    return list(games.values())

def tv_data(raw,now):
    out=defaultdict(dict)
    for r in TV['tv_records'](raw,TV_CODES):
        c=TV_CODES[r['sport']]
        a,b,league,nation=map(clean,(r['home_team'],r['away_team'],r['league'],r['country']))
        if not a or not b or a==b or not league or not r['match_id'].isdigit():continue
        try:
            t=datetime.fromisoformat(r['kickoff_utc'].replace('Z','+00:00'))
            if not t.tzinfo or t>now:continue
            x,y=int(r['home_score']),int(r['away_score'])
        except (TypeError,ValueError):continue
        if (min(x,y)<0 or max(x,y)>2000 or r['final_score']!=f'{x}:{y}'
                or r['outcome']!=('H' if x>y else 'A' if x<y else 'D')):continue
        if c=='VB' and (max(x,y)!=3 or min(x,y)>2):continue
        if c=='BB' and (x==y or min(x,y)==0 or max(x,y)>300):continue
        if c=='FB' and max(x,y)>40:continue
        q=TV['tv_quote'](r,None)
        prices=q['prices'] if q else None
        if c in ('FB','FS','HB') and prices and len(prices)!=3:prices=None
        if c in ('VB','BB','TT','BS','AF') and prices and len(prices)!=2:prices=None
        if c=='IH':
            # For 1X2 require a decisive result after exactly three periods.
            periods=re.fullmatch(r'\((\d+):(\d+), (\d+):(\d+), (\d+):(\d+)\)',r['score_breakdown'])
            if not periods or x==y or not prices or len(prices)!=3:continue
            nums=list(map(int,periods.groups()))
            if (sum(nums[::2]),sum(nums[1::2]))!=(x,y):continue
        if not prices and c not in ('FB','BB','VB'):continue
        mid=r['match_id']
        out[c][mid]=[mid,str(t.astimezone(TH).date()),r['kickoff_utc'],nation,league,a,b,x,y,prices]
    return {k:list(v.values()) for k,v in out.items()}

def fetch(url,limit):
    with urlopen(Request(url,headers={'User-Agent':'Rallybook/1.0 (league results archive)'}),timeout=22) as res:
        host=urlsplit(res.geturl())
        if host.scheme!='https' or host.hostname not in (urlsplit(url).hostname,'storage.googleapis.com'):
            raise ValueError('Unexpected release host')
        data=res.read(limit+1)
        if len(data)>limit:raise ValueError('Archive limit')
        return data

def tv_files(blob,now):
    rows=tv_data(blob,now)
    if not {'FB','BB','VB'}<=rows.keys() or sum(map(len,rows.values()))<100_000:raise ValueError('Unusable TV release')
    return {FOLDER+'tv-'+code+'.json.gz':packed(items) for code,items in rows.items()}

def refresh(read_committed):
    """At most one archive check per 24h. Prior verified rows survive errors."""
    now=datetime.now(timezone.utc)
    state_path=FOLDER+'checkpoint.json'
    state=json.loads(read_committed(state_path))
    if now.timestamp()<state.get('next',0):return {}
    changes={}
    backoff=json.loads(read_committed('data/sports-source-backoff.json'))
    def ready(host):return float(backoff.get(host,{}).get('retryAfter',0))<now.timestamp()
    if ready('www.kaggle.com') and ready('storage.googleapis.com'):
        try:
            data=json.loads(fetch(KAGGLE,500000))
            item=next(x for x in data if x['ref']==TV['TV_SLUG'] and 'CC BY 4.0' in x['licenseName'])
            if item['currentVersionNumber']>state['version']:
                proposal=tv_files(fetch(TV['TV_ZIP'],36_000_000),now)
                for path,raw in proposal.items():
                    prev=json.loads(gzip.decompress(read_committed(path)))
                    ids={m[0] for m in json.loads(gzip.decompress(raw))}
                    if not all(m[0] in ids for m in prev):raise ValueError('Shrinking TV archive')
                changes.update(proposal)
                state['version']=item['currentVersionNumber']
        except Exception as exc:print('Retaining TVEvents release',type(exc).__name__)
    if ready('www.football-data.co.uk'):
        year=now.year-1 if now.month>7 else now.year-2
        # Current fixtures are handled by the hourly pipeline. Recheck the last
        # completed season and rotate historical gaps without polling every league.
        cursor=int(state.get('cursor',0))
        prior=year if cursor%7==0 else year-1-(cursor-cursor//7-1)%max(1,year-1993)
        try:
            path=FOLDER+'fd-'+str(prior)+'.json.gz'
            rows=football(fetch(FD+uk_year(prior)+'/data.zip',5_000_000),prior)
            try:old=json.loads(gzip.decompress(read_committed(path)))
            except FileNotFoundError:old=[]
            signatures={(l,d,a,b,x,y) for l,d,t,a,b,x,y,*_ in rows}
            if rows!=old and all((l,d,a,b,x,y) in signatures for l,d,t,a,b,x,y,*_ in old):
                changes[path]=packed(rows)
        except Exception as exc:print('Retaining football archive',type(exc).__name__)
        state['cursor']=cursor+1
    state['next']=int(now.timestamp())+86400
    changes[state_path]=json.dumps(state,sort_keys=True).encode()
    return changes

if __name__=='__main__':
    src=Path(sys.argv[1]);now=datetime.now(timezone.utc)
    files=tv_files((src/'src-tv').read_bytes(),now)
    for year in range(1993,2026):
        path=src/(uk_year(year)+'.zip')
        if not path.is_file():continue
        try:rows=football(path.read_bytes(),year)
        except (ValueError,zipfile.BadZipFile):continue
        files[FOLDER+'fd-'+str(year)+'.json.gz']=packed(rows)
    for p,b in files.items():
        (ROOT/p).write_bytes(b)
        print(p,len(json.loads(gzip.decompress(b))),flush=True)
    (ROOT/FOLDER/'checkpoint.json').write_text(json.dumps({'cursor':0,'version':1,'next':int(now.timestamp())+86400})+'\n')
