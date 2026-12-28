"""Bounded, independently refreshed public lists for daily standings and FIDE IDs."""
from pathlib import Path
from collections import Counter,defaultdict
from datetime import datetime,timezone,timedelta
from urllib.request import urlopen,Request
from urllib.parse import urlsplit
from zipfile import ZipFile
import gzip,json,io,unicodedata
ROOT=Path(__file__).resolve().parents[1]
DATA='data/open-positions/'
TZ=timezone(timedelta(hours=7))
def encode(x):
    return gzip.compress(json.dumps(x,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode(),mtime=0)
def read(raw):
    return json.loads(gzip.decompress(raw))
def fetch(url,maxlen=4_000_000):
    with urlopen(Request(url,headers={'User-Agent':'Rallybook/1.0 (daily sports tables)'}),timeout=22) as r:
        if urlsplit(r.url).hostname!=urlsplit(url).hostname:raise ValueError('Unexpected host')
        data=r.read(maxlen+1)
    if len(data)>maxlen:raise ValueError('Too large')
    return data
def key(v):
    return ' '.join(''.join(c for c in unicodedata.normalize('NFKD',v.casefold()) if not unicodedata.combining(c)).split())

def fide(stamp):
    # Open, active Standard only. Tied scores get the same calculated place.
    tag=stamp.strftime('%b%y').lower()
    url=f'https://ratings.fide.com/download/standard_{tag}frl.zip'
    points={}
    with ZipFile(io.BytesIO(fetch(url,25_000_000))) as z:
        item=z.getinfo('standard_'+tag+'frl.txt')
        if not 3_000_000<item.file_size<250_000_000:raise ValueError('FIDE list size')
        with z.open(item) as f:
            header=f.readline()
            name,rate,gms,flag=[header.index(k) for k in (b'Name',tag.upper().encode(),b'Gms',b'Flag')]
            for row in f:
                if b'i' in row[flag:].lower():continue
                try:pid=int(row[:name]);elo=int(row[rate:gms])
                except ValueError:continue
                if pid>0 and 1000<=elo<=3000:points[pid]=elo
    if len(points)<100_000 or max(points.values())<2700:raise ValueError('Partial rating list')
    distribution=Counter(points.values())
    places={};rank=1
    for elo in sorted(distribution,reverse=True):
        places[elo]=rank
        rank+=distribution[elo]
    return dict(date=str(stamp),source=url,places=places,points=points)

def baseball(lid,season):
    url=f'https://statsapi.mlb.com/api/v1/standings?leagueId={lid}&season={season}'
    result={};stamps=[]
    for g in json.loads(fetch(url))['records']:
        if str(g['league']['id'])!=lid or g['standingsType']!='regularSeason':continue
        stamps.append(g['lastUpdated'])
        for r in g['teamRecords']:
            if str(r['season'])!=season or r['gamesPlayed']<=0:continue
            pos=int(r['leagueRank'])
            if pos>0:result[str(r['team']['id'])]=pos
    if len(result)<2 or max(result.values())>len(result) or min(result.values())!=1:raise ValueError('Partial table')
    stamp=datetime.fromisoformat(max(stamps).replace('Z','+00:00')).astimezone(TZ)
    if stamp>datetime.now(TZ)+timedelta(minutes=10):raise ValueError('Future table')
    return dict(date=str(stamp.date()),source=url,rows=result)

def gleague(season,now):
    url=f'https://site.api.espn.com/apis/v2/sports/basketball/nba-development/standings?season={season+1}'
    rows={}
    for group in json.loads(fetch(url))['children']:
        table=group['standings']
        if table['season']!=season+1 or table['seasonType']!=2:continue
        for entry in table['entries']:
            stats={r['name']:r.get('value') for r in entry['stats']}
            if stats.get('wins',0)+stats.get('losses',0)<=0:continue
            n=stats.get('playoffSeed')
            if n and int(n)==n and n>0:rows[key(entry['team']['displayName'])]=[int(n),group['name']]
    if len(rows)<20:raise ValueError('Missing conferences')
    return dict(date=str(now.date()),source=url,rows=rows,season=str(season))

def refresh(read_committed):
    now=datetime.now(TZ)
    def prior(f):
        try:return read(read_committed(DATA+f+'.json.gz'))
        except (FileNotFoundError,KeyError,TypeError,ValueError,EOFError,OSError):return {}
    updates={}
    stamp=now.date().replace(day=1)
    state=prior('checks')
    checked=state.copy()
    if state.get('fide')!=str(stamp) and state.get('attempt')!=str(now.date()):
        try:
            updates[DATA+'fide.json.gz']=encode(fide(stamp))
            checked['fide']=str(stamp)
        except Exception as e:print('::warning::Retained FIDE standard',type(e).__name__)
        checked['attempt']=str(now.date())
    # Refresh only within the active schedule. Keep the previous publication on failure.
    window=now.strftime('%Y-%m-%d')+'-'+str(now.hour//6)
    if state.get('tables')!=window:
        old=prior('tables')
        tables=old.copy()
        games=read(read_committed('dist/center-feeds/BS-minors.json.gz'))['matches']
        active=Counter((str(r['leagueId']),str(r['season'])) for r in games
            if r.get('leagueId') and str(r['leagueId']).isdigit() and str(r.get('season','')).isdigit()
            and str(now.date()-timedelta(days=7))<=r['date']<=str(now.date()+timedelta(days=10)))
        for (lid,year),_ in active.most_common(14):
            try:
                k=lid+'-'+year
                doc=baseball(lid,year)
                if doc['date']>=old.get(k,{}).get('date','') and len(doc['rows'])>=len(old.get(k,{}).get('rows',{})):tables[k]=doc
            except Exception as e:print('::warning::Retained MLB league',lid,type(e).__name__)
        if now.month>=10 or now.month<=5:
            try:tables['gleague']=gleague(now.year-int(now.month<=5),now)
            except Exception as e:print('::warning::Retained G League',type(e).__name__)
        if tables!=old:updates[DATA+'tables.json.gz']=encode(tables)
        checked['tables']=window
    if checked!=state:updates[DATA+'checks.json.gz']=encode(checked)
    return updates

def resolver(public,code):
    def stored(name):
        p=ROOT/DATA/(name+'.json.gz')
        return read(p.read_bytes()) if p.is_file() else {}
    empty=lambda m,r,s:None
    if code=='CH':
        doc=stored('fide')
        if not doc:return empty
        def chess(m,r,s):
            pid=str(r.get(s+'Id') or r.get(s+'Key') or '')
            if not pid.startswith('fide-'):return
            elo=doc['points'].get(pid[5:])
            if elo:return [doc['places'][str(elo)],'standard','Open · Standard',doc['date'],'FIDE','','','',pid,doc['source'],elo,len(doc['points'])]
        return chess
    if code not in ('BB','BS'):return empty
    book=stored('tables')
    if code=='BB':
        doc=book.get('gleague')
        def basketball(m,r,s):
            if not doc or not m or m['league']!='NBA G League' or m.get('ref')!=doc['season']:return
            x=doc['rows'].get(key(r[s]))
            if x:return [x[0],'seed',x[1],doc['date'],'ESPN',m['season'],m['id'],m['division'],None,doc['source']]
        return basketball
    idx=defaultdict(set)
    file=public/'center-feeds/BS-minors.json.gz'
    if not file.exists():return empty
    for g in read(file.read_bytes())['matches']:
        k=str(g.get('leagueId'))+'-'+str(g.get('season'))
        if k not in book:continue
        for side in 'ab':
            if g.get(side+'Id'):idx[g['country'],g['competition'],str(g['season']),key(g[side])].add((k,str(g[side+'Id'])))
    def mlb(m,r,s):
        if not m:return
        pairs=idx[m['country'],m['league'],m['season'][:4],key(r[s])]
        if len(pairs)!=1:return
        k,team=next(iter(pairs))
        doc=book[k];v=doc['rows'].get(team)
        if v:return [v,'source','Regular Season',doc['date'],'MLB Stats API',m['season'],m['id'],m['division'],team,doc['source']]
    return mlb
