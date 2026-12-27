"""Public competition match facts from curated Wikipedia volleyball season articles.

Only dated rows with a result, and independently readable W/L tables. No derived
odds, no converting standings into matches. Sources are attached to every record.
Wikipedia contributors, CC BY-SA 4.0, https://creativecommons.org/licenses/by-sa/4.0/
"""
import calendar, gzip, html, json, re, sys, time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
PREFIX = 'data/season-gaps/'
GAMES = PREFIX + 'new-VB.json.gz'
TABLES = PREFIX + 'tables-VB.json.gz'
STATE = PREFIX + 'new-VB-state.json'
HOST = 'en.wikipedia.org'
PROVIDER = 'Wikipedia contributors (CC BY-SA 4.0)'
TH = timezone(timedelta(hours=7))
UTC = timezone.utc

def articles():
    for year in range(84,89):
        yield 121,f'UAAP Season {year} volleyball tournaments'
    for year in (2018,2019,2020,2021):
        yield 102,f"{year}–{year%100+1} V.League Division 1 Women"+("'s" if year!=2021 else "")
    for year in (2018,2019,2022,2023):
        yield 101,f"{year}–{year%100+1} V.League Division 1 Men"+("'s" if year!=2019 else "")
    for year in range(2014,2023,2):
        yield 409,f"{year} Men's U20 Volleyball European Championship"
    yield 423,"2022 Boys' U19 South American Volleyball Championship"
    yield 428,'2026 Girls U19 NORCECA Continental Championship'
    for sex,n,years in (
        ('ชาย',107,'2026-27 2026 2024-25 2023-24 2022-23 2021-22 2020 2011-12 2010-11'),
        ('หญิง',108,'2026-27 2025-26 2024-25 2023-24 2022-23 2015-16 2014-15 2011-12 2010-11')):
        for stamp in years.split():
            yield n,f'วอลเลย์บอล{sex}ไทยแลนด์ลีก {stamp}'
    for year in (2026,2025,2022,2021,2020,2019,2018):
        yield 109,f'วอลเลย์บอลโปรชาเลนจ์ {year}'
    # Registry ids are explicitly sex-, age- and competition-specific. Do not
    # accept e.g. U18 as a U19 event, SV.League as V.League, or qualification
    # matches listed as background on a finals page.
    for i, (sex, youth, noun) in enumerate((("Men's","Boys'","Men"),("Women's","Girls'","Women"))):
        for y in range(2012, 2021+i):
            if (not i and y==2019) or (i and 2014<=y<=2015):continue
            yield 107+i, f"{y}–{(y+1)%100:02d} {sex} Volleyball Thailand League"
        for y in (2024, 2020, 2016, 2012, 2008, 2004):
            yield 317+i, f"Volleyball at the {y} Summer Olympics – {sex} tournament"
        for y in (2025, 2022, 2018, 2014, 2010, 2006):
            yield 315+i, f"{y} FIVB {sex} Volleyball World Championship"
        for y in (2023,):
            yield 319+i, f"{y} FIVB Volleyball {sex} Olympic Qualification Tournaments"
        for y in (2022, 2018, 2016, 2014, 2012, 2010, 2008):
            yield 327+i, f"{y} AVC Cup for {noun}"
        for y in (2025,2024,2023):
            if y==2023 or (y==2024 and i):
                for leg in ('First','Second'):
                    yield 331+i, f"{y} SEA {sex} V.League – {leg} Leg"
            else:
                yield 331+i, f"{y} SEA {sex} V.League"
        for y in (2025, 2023, 2021, 2019, 2017, 2015):
            yield 333+i, f"Volleyball at the {y} SEA Games – {sex} tournament"
        for y in (2023, 2019, 2015, 2011):
            yield 345+i, f"Volleyball at the {y} Pan American Games – {sex} tournament"
        for y in (2025, 2023, 2021, 2019, 2017, 2015):
            if not i or y>=2023:
                yield 401+i, f"{y} FIVB Volleyball {sex} U21 World Championship"
            if not i or y>=2023:yield 403+i, f"{y} FIVB Volleyball {youth} U19 World Championship"
        for y in (2026,2024):
            yield 405+i, f"{y} FIVB Volleyball {youth} U17 World Championship"
            yield 409+i, f"{y} {sex} U20 Volleyball European Championship"
        for y in (2025,2023):
            yield 419+i, f"{y} Asian {sex} U16 Volleyball Championship"
        for y in (2024,2022):
            yield 415+i, f"{y} Asian {sex} U20 Volleyball Championship"
            if i:yield 418, f"{y} Asian Women's U18 Volleyball Championship"
            if y!=2024:continue
            yield 421+i, f"{y} {sex} U21 South American Volleyball Championship"
            yield 423+i, f"{y} {youth} U19 South American Volleyball Championship"
            yield 425+i, f"{y} {sex} U21 NORCECA Continental Championship"
            yield 427+i, f"{y} {youth[:-1]} U19 NORCECA Continental Championship"

def host(title):
    return 'th.wikipedia.org' if title.startswith('วอลเลย์บอล') else HOST

def url(title):
    return 'https://'+host(title)+'/wiki/'+quote(title.replace(' ','_'), safe='(),')

def download(title):
    req=Request(url(title),headers={'User-Agent':'Rallybook/1.0 (public sports archive; https://rallybook-sports.pirat038038.workers.dev/)','Accept-Encoding':'gzip'})
    with urlopen(req,timeout=10) as f:
        endpoint=urlsplit(f.geturl())
        if (endpoint.scheme,endpoint.netloc)!=('https',host(title)):raise ValueError('Unexpected redirect')
        raw=f.read(5000001)
        if len(raw)>5000000:raise ValueError('Oversize page')
        if f.headers.get('Content-Encoding')=='gzip':raw=gzip.decompress(raw)
        if len(raw)>5000000:raise ValueError('Oversize article')
        return raw.decode('utf8')

BLOCKS=re.compile(r'<(tr|h[2-5]|p)\b[^>]*>(.*?)</\1>',re.S)
CELLS=re.compile(r'<t[dh]\b[^>]*>(.*?)</t[dh]>',re.S)
def plain(s):
    return ' '.join(html.unescape(re.sub(r'<[^>]+>', '', s.replace('<br/>',' '))).split()).strip()
def line(s):
    m=re.fullmatch(r'(\d+)\s*[–:-]\s*(\d+)',s)
    if m:return tuple(map(int,m.groups()))
def valid_name(name):
    return 2<=len(name)<=80 and any(c.isalpha() for c in name) and not re.search(r'TBD|TBA|[<>{}\[\]]|Winner of|Loser of',name,re.I)

def day_time(cell,clock,season,num,offset):
    # Single-year editions can name a different calendar year, e.g. Tokyo.
    iso=re.search(r'\b(20\d\d-\d\d-\d\d)\b',cell)
    year=int(season[:4])
    if iso:
        d=datetime.fromisoformat(iso[1])
    else:
        if num in (107,108,109,110):
            for index,abbr in enumerate('ม.ค. ก.พ. มี.ค. เม.ย. พ.ค. มิ.ย. ก.ค. ส.ค. ก.ย. ต.ค. พ.ย. ธ.ค.'.split(),1):
                if cell.endswith(abbr):
                    cell=cell[:-len(abbr)].strip()+' '+calendar.month_abbr[index]
                    break
        cell=re.sub(r'^([A-Za-z]{3,9}) (\d{1,2}),?( \d{4})?$',r'\2 \1\3',cell)
        m=re.fullmatch(r'(\d{1,2})\s+([A-Za-z]{3,9})\.?(?:\s+(20\d\d))?',cell)
        if not m:return
        month=list(calendar.month_abbr).index(m[2][:3].title())
        if m[3]:year=int(m[3])
        elif '/' in season:
            if month in (6,7,8):return
            if month<6:year+=1
        elif (num in (317,318) and year==2020) or (num in (333,334) and year==2021):year+=1
        d=datetime(year,month,int(m[1]))
    if d.year not in (int(season[:4]),int(season[:4])+1):return
    row={}
    t=re.fullmatch(r'([0-2]?\d)[:.](\d\d)',clock)
    if t and offset is not None:
        d=d.replace(hour=int(t[1]),minute=int(t[2]),tzinfo=timezone(timedelta(minutes=offset)))
        row['start']=d.astimezone(UTC).isoformat()
        d=d.astimezone(TH)
    row['date']=str(d.date())
    if row['date']<str(datetime.now(TH).date()):return row

def fixture(cells, num, season, offset):
    if len(cells)<5:return
    if len(cells)==5 and line(cells[2]):
        # Volleyball box format with date + time in one cell.
        date=cells[0]
        if num==121:
            m=re.match(r'([A-Za-z]+ \d+, 20\d\d)\b',date)
            if not m:return
            date=m[1]
            season=m[1][-4:]
        clock=re.search(r'(\d\d?:\d\d)$',date)
        clock=clock[1] if clock else ''
        if clock:date=date[:-len(clock)].strip()
        pos=2
    elif len(cells)>=10 and line(cells[3]):
        date,clock=cells[:2]
        pos=3
    elif len(cells)>=11 and line(cells[4]):
        date,clock=cells[:2]
        pos=4
    else:return
    x,y=line(cells[pos])
    a,b=cells[pos-1],cells[pos+1]
    if max(x,y)!=3 or min(x,y)>2 or a==b or not all(map(valid_name,(a,b))):return
    if pos!=2:
        sets=[line(s) for s in cells[pos+2:pos+7] if s]
        if len(sets)!=x+y or not all(sets):return
        if sum(u>v for u,v in sets)!=x or sum(v>u for u,v in sets)!=y:return
        if any(max(u,v)<(15 if k==4 else 25) or abs(u-v)<2 for k,(u,v) in enumerate(sets)):return
    try:r=day_time(date,clock,season,num,offset)
    except ValueError:return
    if r:return dict(r,a=a,b=b,x=x,y=y)

def parse(num,title,body):
    body=re.sub(r'<(style|script|sup)\b[^>]*>.*?</\1>','',body,flags=re.S)
    actual=plain(re.search(r'<title>(.*?)</title>',body,re.S)[1]).removesuffix(' - Wikipedia').removesuffix(' - วิกิพีเดีย')
    if actual.replace('–','-')!=title.replace('–','-'):return [],[]
    season='' if num==121 else re.search(r'20\d\d(?:[–-]\d{2})?',title)[0].replace('–','/').replace('-','/')
    meta=dict(ref=f'VB{num:04d}',season=season,provider=PROVIDER,source=url(title))
    fixed=420 if num in (107,108,109,110) else 540 if num in (101,102) else None
    offset=fixed
    headings={}
    games=[]
    groups=[]
    grid=None
    for tag,raw in BLOCKS.findall(body):
        if tag.startswith('h'):
            level=int(tag[1])
            headings={k:v for k,v in headings.items() if k<level}
            headings[level]=plain(raw).replace('[edit]','')
            grid=None
            continue
        if tag=='p':
            z=re.search(r'(?i)all (?:match )?times (?:are|in)[^.]{0,100}UTC\s*([−+–-])(\d{1,2})(?::(\d\d))?',plain(raw))
            if z and fixed is None:
                shift=(int(z[2])*60+int(z[3] or 0))*(1 if z[1]=='+' else -1)
                if -720<=shift<=840:offset=shift
            continue
        if not headings or re.search(r'qualif|squads|preparations|references|exhibition',headings.get(2,''),re.I):continue
        if num==121:
            target={"Men's tournament":"VB0121","Women's tournament":"VB0122"}.get(headings.get(2))
            if not target:continue
            meta['ref']=target
        if num==109:
            target={'ประเภททีมชาย':'VB0109','ประเภททีมหญิง':'VB0110','ทีมชาย':'VB0109','ทีมหญิง':'VB0110'}.get(headings.get(2))
            if not target:continue
            meta['ref']=target
        stage=' · '.join(dict.fromkeys(headings.values()))
        cells=[plain(s) for s in CELLS.findall(raw)]
        if not cells:continue
        if cells[:8]==['อันดับ','ทีม','แข่ง','ชนะ','แพ้','คะแนน','เซตชนะ','เซตแพ้']:
            cells[:8]=['Pos','Team','Pld','W','L','Pts','SW','SL']
        if cells[0]=='Pos' and cells[2:6]==['Pld','W','L','Pts'] and 'SW' in cells and 'SL' in cells:
            grid=(cells.index('SW'),cells.index('SL'),[])
            groups.append(dict(title=stage,rows=grid[2],ref=meta['ref']))
            continue
        if grid and cells[0].isdigit() and len(cells)>max(grid[:2]):
            try:
                p,w,l,pts,sw,sl=(int(cells[j]) for j in (2,3,4,5,*grid[:2]))
                name=re.sub(r'\s*\([HQRC]\)$','',cells[1])
                if valid_name(name) and p==w+l and sw>=3*w and sl>=3*l:
                    grid[2].append([int(cells[0]),name,p,w,None,l,sw,sl,pts,None])
            except ValueError:pass
        m=fixture(cells,num,season,offset)
        if m and num==121:meta["season"]=m["date"][:4]
        if m:games.append(dict(meta,**m,stage=stage))
    if num==121:return games,[]
    tables={}
    for g in groups:
        rows=g['rows']
        if len(rows)<3 or [x[0] for x in rows]!=list(range(1,len(rows)+1)):continue
        if len({x[1] for x in rows})!=len(rows) or min(x[2] for x in rows)<1:continue
        if sum(x[3]-x[5] for x in rows) or sum(x[6]-x[7] for x in rows):continue
        tables.setdefault(g.pop('ref'),[]).append(g)
    stamp=datetime.now(UTC).isoformat()
    return games,[dict(meta,ref=ref,groups=groups,checkedAt=stamp) for ref,groups in tables.items()]

def eligible(stage):
    # Some pages also contain exhibition matches and separate cup competitions.
    return not re.search(r'qualif|squads|all.?star|challenge|V Cup|exhibition|friendly',stage,re.I)

def signature(m):
    def name(n):return re.sub(r'[\s.\-–—]+','',n.casefold())
    return m['ref'],m['date'],tuple(sorted((name(m['a']),name(m['b']))))

def merge(old_games,old_tables,results):
    games={signature(m):m for m in old_games}
    tables={(t['ref'],t['season']):t for t in old_tables}
    for matches,standings in results:
        for m in matches:
            if '/' in m['season']:
                year=int(m['season'][:4])
                if not f'{year}-09-01'<=m['date']<f'{year+1}-09-01':continue
            if eligible(m['stage']):
                games.setdefault(signature(m),m)
        for t in standings:
            groups=[g for g in t['groups'] if eligible(g['title'])]
            # Do not splice English labels onto the Thai competition editions.
            if t['ref']=='VB0108' and t['season'] in ('2014/15','2015/16') and urlsplit(t['source']).hostname==HOST:continue
            if not groups:continue
            key=t['ref'],t['season']
            leg=re.search(r'(First|Second)_Leg$',t['source'])
            if leg:
                groups=[dict(g,title=leg[1]+' leg · '+g['title']) for g in groups]
            prior=tables.get(key)
            if not prior or (prior['source']==t['source'] and groups!=prior['groups']
                    and sum(len(g['rows']) for g in groups)>=sum(len(g['rows']) for g in prior['groups'])):
                tables[key]=dict(t,groups=groups)
    return sorted(games.values(),key=signature),[tables[k] for k in sorted(tables)]

def encode(rows):
    return gzip.compress(json.dumps(rows,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode(),mtime=0)

def collect(pages,backoff,now):
    for num,title in pages:
        if float(backoff.get(host(title),{}).get('retryAfter',0))>now:continue
        try:
            yield parse(num,title,download(title))
        except HTTPError as exc:
            if exc.code in (403,429,503):break
        except Exception as exc:
            print('Retaining volleyball results',title,type(exc).__name__)
        time.sleep(.65)

def refresh(read_committed):
    """One bounded daily pass. Keep previous matches and tables through errors."""
    def read(path,default):
        try:raw=read_committed(path)
        except (KeyError,FileNotFoundError):return default
        if not raw:return default
        return json.loads(gzip.decompress(raw) if path.endswith('.gz') else raw)
    state=read(STATE,{})
    now=int(time.time())
    if now<state.get('next',0):return {}
    pages=list(articles())
    i=int(state.get('cursor',0))%len(pages)
    # Rotate past editions while rechecking the most recent Thai season.
    current=[p for p in pages if str(datetime.now(TH).year) in p[1] and p[0] in (107,108)]
    queue=(pages[i:]+pages[:i])[:3]
    if current:
        recent=current[(now//86400)%len(current)]
        if recent not in queue:queue.append(recent)
    games,tables=read(GAMES,[]),read(TABLES,[])
    proposals=collect(queue,read('data/sports-source-backoff.json',{}),now)
    rows,groups=merge(games,tables,proposals)
    change={STATE:json.dumps({'cursor':i+3,'next':now+86400}).encode()}
    if rows!=games:change[GAMES]=encode(rows)
    if groups!=tables:change[TABLES]=encode(groups)
    return change

if __name__=='__main__':
    def read_local(path):return (ROOT/path).read_bytes()
    if sys.argv[1:]==['--backfill']:
        old=[json.loads(gzip.decompress(read_local(path))) if (ROOT/path).exists() else [] for path in (GAMES,TABLES)]
        backoff=json.loads(read_local('data/sports-source-backoff.json'))
        rows,tables=merge(*old,collect(articles(),backoff,time.time()))
        updates={GAMES:encode(rows),TABLES:encode(tables)}
    elif sys.argv[1:]==['--refresh']:updates=refresh(read_local)
    else:raise SystemExit('Use --backfill or --refresh')
    for path,payload in updates.items():
        print(path,len(payload))
        (ROOT/path).write_bytes(payload)
