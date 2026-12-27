"""Public official FIBA Basketball archive, plus referenced published event results.
No credentials or external packages. Closed events are cached and never polled.
Run directly to populate the local archive. Import refresh for staged updates.
"""
import gzip
import html
import json
import re
from datetime import datetime,timedelta,timezone
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.parse import quote, urlsplit
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import time

BASE='https://www.fiba.basketball/en/events/'
DIR='data/season-gaps/'
GAMES=DIR+'new-BB.json.gz'
TABLES=DIR+'tables-BB.json.gz'
UTC=timezone.utc
THAI=timezone(timedelta(hours=7))
# event slug -> registry number, competition ID, gender, edition
EVENTS={
    'basketball-champions-league-asia-2025':(254, 208963, 'Men', 2025),
    'fiba-afrobasket-2025':(276, 208938, 'Men', 2025),
    'fiba-americup-2025':(272, 208811, 'Men', 2025),
    'fiba-asiacup-2025':(274, 208895, 'Men', 2025),
    'fiba-melanesian-cup-2025':(278, 208935, 'Men', 2025),
    'fiba-micronesian-cup-2026':(278, 209135, 'Men', 2026),
    'fiba-olympic-qualifying-tournament-2024-piraeus-greece':(268, 208796, 'Men', 2024),
    'fiba-olympic-qualifying-tournament-2024-riga-latvia':(268, 208795, 'Men', 2024),
    'fiba-olympic-qualifying-tournament-2024-san-juan-puerto-rico':(268, 208797, 'Men', 2024),
    'fiba-olympic-qualifying-tournament-2024-valencia-spain':(268, 208791, 'Men', 2024),
    'fiba-polynesian-cup-2026':(278, 209098, 'Men', 2026),
    'fiba-womens-afrobasket-2025':(277, 208937, 'Women', 2025),
    'fiba-womens-americup-2025':(273, 208812, 'Women', 2025),
    'fiba-womens-asiacup-2025':(275, 208896, 'Women', 2025),
    'fiba-womens-basketball-league-africa-2025':(260, 209041, 'Women', 2025),
    'fiba-womens-basketball-league-africa-2026':(260, 209159, 'Women', 2026),
    'fiba-womens-basketball-world-cup-2026-qualifying-tournament-istanbul-turkiye':(267, 208967, 'Women', 2026),
    'fiba-womens-basketball-world-cup-2026-qualifying-tournament-san-juan-puerto-rico':(267, 208972, 'Women', 2026),
    'fiba-womens-basketball-world-cup-2026-qualifying-tournament-villeurbanne-france':(267, 208971, 'Women', 2026),
    'fiba-womens-basketball-world-cup-2026-qualifying-tournament-wuhan-china':(267, 208973, 'Women', 2026),
    'fiba-womens-basketball-world-cup-2026':(263, 208875, 'Women', 2026),
    'fiba-womens-eurobasket-2025':(271, 208854, 'Women', 2025),
    'fiba-womens-melanesian-cup-2025':(279, 208936, 'Women', 2025),
    'fiba-womens-polynesian-cup-2026':(279, 209097, 'Women', 2026),
    'womens-basketball-champions-league-africa-2024':(260, 208847, 'Women', 2024),
}

def fetch(url):
    time.sleep(.4)
    with urlopen(Request(url,headers={'User-Agent':'Rallybook/1.0 (basketball public results)'}),timeout=14) as r:
        u=urlsplit(r.geturl())
        if u.scheme!='https' or u.hostname!=urlsplit(url).hostname:raise ValueError('Unexpected host')
        content=r.read(4500001)
        if len(content)>4500000:raise ValueError('Response too large')
        return content.decode('utf8')

def objects(page,token):
    # Read JSON only from public rendered pages. Never evaluate page scripts.
    decoder=json.JSONDecoder()
    for item in re.finditer(r'self\.__next_f\.push\(\[1,("(?:[^"\\]|\\.)*")\]\)',page):
        chunk=json.loads(item[1])
        for k in re.finditer(re.escape('{"'+token+'":'),chunk):
            try:obj,_=decoder.raw_decode(chunk,k.start())
            except ValueError:continue
            yield obj

def valid_score(x,y):
    return all(type(n)==int and 0<n<300 for n in (x,y)) and x!=y

def fiba(slug):
    num,cid,gender,year=EVENTS[slug]
    url=BASE+slug+'/'
    items={}
    event_name=None
    names={}
    for g in objects(fetch(url+'games'),'gameId'):
        c=g.get('competition') or {}
        if (c.get('competitionId')!=cid or c.get('gender')!=gender or c.get('season')!=year
                or c.get('discipline')!='Basketball' or g.get('statusCode')!='VALID'
                or g.get('gameResultStatusCode')!='VALID' or not g.get('hasTimeGameDateTime')):continue
        x,y=g.get('teamAScore'),g.get('teamBScore')
        if not valid_score(x,y):continue
        left,right=g['teamA'],g['teamB']
        a,b=[r['shortName'].replace('\u2060','').strip() for r in (left,right)]
        if not a or not b or a==b:continue
        dt=datetime.fromisoformat(g['gameDateTimeUTC']).replace(tzinfo=UTC)
        if dt.year!=year or dt>=datetime.now(UTC):continue
        phase=g['round']['roundName']
        group=g.get('groupPairingCode')
        if group and g['round']['roundType']=='G':phase+=' '+group
        if num in (267,268,278,279):phase=c['officialName']+' · '+phase
        names.update({left['teamId']:a,right['teamId']:b})
        event_name=c['officialName']
        items[g['gameId']]=dict(ref=f'BB{num:04d}',season=str(year),date=str(dt.astimezone(THAI).date()),
            start=dt.isoformat().replace('+00:00','Z'),a=a,b=b,x=x,y=y,provider='FIBA',source=url+'games',stage=phase)
    if not items:return [],None
    groups=[]
    try:
        for g in objects(fetch(url+'standings'),'groupName'):
            if not g.get('teamsStats') or not g.get('gameIds') or not set(g['gameIds'])<=items.keys():continue
            title=g.get('groupName') or ''
            if len(title)==1:title='Group '+title
            if num in (267,268,278,279):title=event_name+' · '+title
            table=[]
            for t in g['teamsStats']:
                p,w,l=t['gamesPlayed'],t['gamesWon'],t['gamesLost']
                if p!=w+l or not p or t['team'] not in names:break
                name=names[t['team']]
                games=[items[gid] for gid in g['gameIds'] if name in (items[gid]['a'],items[gid]['b'])]
                if len(games)!=p:break
                table.append([t['rank'],name,p,w,0,l,t['pointsFor'],t['pointsAgainst'],t['points'],round(100*w/p,2)])
            else:
                if sorted(r[0] for r in table)==list(range(1,len(table)+1)):
                    groups.append(dict(title=title,rows=sorted(table)))
    except (OSError,KeyError,ValueError,TypeError):
        groups=[]
    table=dict(ref=f'BB{num:04d}',season=str(year),provider='FIBA',source=url+'standings',
               checkedAt=datetime.now(UTC).isoformat(timespec='seconds'),groups=groups) if groups else None
    return list(items.values()),table

# Event editions, not calendar years. The 2021 SEA Games took place in 2022.
WIKI={
    "2017_SEABA_Championship":(284,2017,8),
    "2015_SEABA_Championship":(284,2015,8),
    "2016_SEABA_Championship_for_Women":(285,2016,8),
    **{f"Basketball_at_the_{y}_SEA_Games_–_{g}'s_tournament":(num,y,zone)
       for y,zone in [(2015,8),(2017,8),(2019,8),(2021,7),(2023,7),(2025,7)]
       for g,num in [('Men',282),('Women',283)]},
    **{f'Liga_Nacional_de_Baloncesto_Profesional_Femenil_{y}':(8,y,None) for y in range(2023,2027)}
}
TEAMS={'THA':'Thailand','MAS':'Malaysia','MYA':'Myanmar','PHI':'Philippines','INA':'Indonesia',
       'VIE':'Vietnam','SIN':'Singapore','SGP':'Singapore','CAM':'Cambodia','KHM':'Cambodia',
       'LAO':'Laos','BRN':'Brunei','TLS':'Timor-Leste','IDN':'Indonesia','PHL':'Philippines',
       'VNM':'Vietnam','MMR':'Myanmar','MYS':'Malaysia'}

def date_of(s,year):
    for fmt in ('%d %B %Y','%B %d, %Y','%B %d %Y'):
        try:return datetime.strptime(s if str(year) in s else s+' '+str(year),fmt)
        except ValueError:continue

def sea(page,num,year,zone):
    for m in re.finditer(r"""data-mw=(["'])(.*?)\1""",page,re.S):
        if 'scoreA' not in m[2]:continue
        for item in json.loads(html.unescape(m[2])).get('parts',[]):
            if not isinstance(item,dict):continue
            p={k:v.get('wt','') for k,v in item.get('template',{}).get('params',{}).items()}
            if 'scoreA' not in p:
                p=dict(re.findall(r'^\|\s*(\w+)\s*=[ \t]*([^\n]*)',p.get('3',''),re.M))
            dt=date_of(p.get('date','').strip(),2022 if year==2021 else year)
            if not dt:continue
            try:
                a,b=[TEAMS[re.search(r'\|\s*([A-Z]{3})\s*[|}]',p['team'+s])[1]] for s in 'AB']
                x,y=[int(p['score'+s].replace("'","").strip()) for s in 'AB']
            except (TypeError,KeyError,ValueError):continue
            if not valid_score(x,y) or a==b:continue
            r=dict(a=a,b=b,x=x,y=y,date=str(dt.date()))
            clock=p.get('time','').strip()
            if re.fullmatch(r'[012]?\d:[0-5]\d',clock) and int(clock.split(':')[0])<24:
                t=dt.replace(hour=int(clock.split(':')[0]),minute=int(clock.split(':')[1]),tzinfo=timezone(timedelta(hours=zone)))
                r.update(date=str(t.astimezone(THAI).date()),start=t.astimezone(UTC).isoformat().replace('+00:00','Z'))
            yield r

def mexico(page,year):
    # Local venues span multiple time zones and no per-game UTC offset appears.
    # Retain the published local day and omit kickoff rather than assuming one.
    months='enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre'.split()
    for table in re.findall(r'<table\b[^>]*>(.*?)</table>',page,re.S):
        stage=None
        spans={}
        for tr in re.findall(r'<tr[^>]*>(.*?)</tr>',table,re.S):
            raw=re.findall(r'<t[dh]\b([^>]*)>(.*?)</t[dh]>',tr,re.S)
            fields=[]
            for attrs,txt in raw+[(None,None)]:
                while len(fields) in spans:
                    n=len(fields);count,value=spans[n]
                    fields.append(value)
                    if count==1:del spans[n]
                    else:spans[n]=(count-1,value)
                if attrs is None:break
                value=' '.join(html.unescape(re.sub('<[^>]+>',' ',txt)).split())
                span=re.search(r'rowspan=["\x27]?(\d+)',attrs)
                if span and int(span[1])>1:spans[len(fields)]=(int(span[1])-1,value)
                fields.append(value)
            if len(fields)==1 and fields[0].startswith('Jornada '):stage=fields[0];spans.clear()
            if not stage or len(fields)<5:continue
            score=re.fullmatch(r'(\d+)\s*[-–]\s*(\d+)',fields[1])
            day=re.fullmatch(r'(\d+) de ([a-z]+)',fields[4])
            if not score or not day or day[2] not in months:continue
            x,y=map(int,score.groups())
            if not valid_score(x,y) or not fields[0] or not fields[2] or fields[0]==fields[2]:continue
            d=datetime(year,months.index(day[2])+1,int(day[1]))
            yield dict(a=fields[0],b=fields[2],x=x,y=y,date=str(d.date()),stage=stage)

def wiki(slug,page=None):
    num,year,zone=WIKI[slug]
    lang='es' if num==8 else 'en'
    url='https://'+lang+'.wikipedia.org/wiki/'+quote(slug,safe="()'")
    if page is None:page=fetch(url)
    rows=mexico(page,year) if num==8 else sea(page,num,year,zone)
    return [dict(r,ref=f'BB{num:04d}',season=str(year),source=url,provider=f'Wikipedia ({lang}) · CC BY-SA 4.0') for r in rows],None

def womens_olympic(page=None):
    url="https://en.wikipedia.org/wiki/2024_FIBA_Women's_Olympic_Qualifying_Tournaments"
    if page is None:page=fetch(url)
    groups=[]
    for table in re.findall(r'<table\b[^>]*>(.*?)</table>',page,re.S):
        if 'Pld' not in table:continue
        table=re.sub(r'<style.*?</style>|<sup.*?</sup>','',table,flags=re.S)
        rows=[]
        for tr in re.findall(r'<tr[^>]*>(.*?)</tr>',table,re.S)[1:]:
            v=[' '.join(html.unescape(re.sub('<[^>]+>',' ',x)).split()) for x in re.findall(r'<t[dh]\b[^>]*>(.*?)</t[dh]>',tr,re.S)]
            if len(v)<9:continue
            p,w,l,gf,ga=map(int,v[2:7])
            if p!=3 or w+l!=p or int(v[8])!=w*2+l:return [],None
            rows.append([int(v[0]),v[1].removesuffix(' (H)'),p,w,0,l,gf,ga,int(v[8]),round(100*w/p,2)])
        if len(rows)!=4 or sum(v[6]-v[7] for v in rows)!=0:return [],None
        groups.append(dict(title='Tournament '+str(len(groups)+1),rows=rows))
    if len(groups)!=4:return [],None
    return [],dict(ref='BB0269',season='2024',provider='Wikipedia (en) · CC BY-SA 4.0',
                   source=url,checkedAt=datetime.now(UTC).isoformat(timespec='seconds'),groups=groups)

def packed(rows):
    return gzip.compress(json.dumps(rows,ensure_ascii=False,separators=(',',':')).encode(),mtime=0)

def merge(old,prev,results):
    games={(m['ref'],m['season'],m['date'],m['a'],m['b']):m for m in old}
    tables={(t['ref'],t['season']):t.copy() for t in prev}
    for rows,t in results:
        for m in rows:
            games.setdefault((m['ref'],m['season'],m['date'],m['a'],m['b']),m)
        if not t:continue
        key=t['ref'],t['season']
        if key not in tables:tables[key]=t.copy();continue
        current=tables[key]
        groups={g['title']:g for g in current['groups']}
        for g in t['groups']:
            if g['title'] not in groups:groups[g['title']]=g
        if len(groups)==len(current['groups']):continue
        current.update(groups=list(groups.values()),source=BASE.rstrip('/'),checkedAt=min(current['checkedAt'],t['checkedAt']))
    updates={}
    for path,prior,stored in [(GAMES,old,games),(TABLES,prev,tables)]:
        ordered=[stored[k] for k in sorted(stored)]
        if ordered!=prior:updates[path]=packed(ordered)
    return updates

def refresh(read_committed):
    def read(p):
        try:data=read_committed(p)
        except FileNotFoundError:return []
        return json.loads(gzip.decompress(data)) if data else []
    old,prev=read(GAMES),read(TABLES)
    urls={r['source'] for r in old}
    active='fiba-womens-basketball-league-africa-2026'
    def collect(slug):
        try:
            if slug in EVENTS:return fiba(slug)
            if slug in WIKI:return wiki(slug)
            return womens_olympic()
        except (OSError,ValueError,TypeError,IndexError,KeyError) as exc:
            print('BB archive retained',slug,type(exc).__name__)
            return [],None
    tasks=[s for s in EVENTS if BASE+s+'/games' not in urls or
           s==active and datetime.now(UTC).date().isoformat()<='2027-01-05']
    tasks.extend(s for s in WIKI if not any(u.endswith('/'+quote(s,safe="()'")) for u in urls))
    if not any(t['ref']=='BB0269' for t in prev):tasks.append('olympic-women-2024')
    with ThreadPoolExecutor(2) as pool:
        return merge(old,prev,pool.map(collect,tasks))

if __name__=='__main__':
    root=Path(__file__).resolve().parents[1]
    for name,data in refresh(lambda name:(root/name).read_bytes()).items():
        path=root/name
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(data)
