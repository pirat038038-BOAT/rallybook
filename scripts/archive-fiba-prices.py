"""Import the MIT national basketball archive, including OT moneylines only.

Both endpoints of every price pair must come from the same bookmaker row in
odds_open_close.csv. A closing-only quote does not establish an opening price.
The 2024 women's Olympic qualifying games are checked against the independently
published group records before adding them to the match archive.
"""
import csv
import gzip
import io
import json
import zipfile
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

SLUG='archangel0x01/fiba-basketball-odds-box-scores-play-by-play'
BASE='https://www.kaggle.com/api/v1/datasets/'
PROVIDER='archangel0x01 · Kaggle (MIT)'
DIR='data/season-gaps/'
PRICES=DIR+'fiba-prices.json.gz'
MATCHES=DIR+'new-BB.json.gz'
TABLES=DIR+'tables-BB.json.gz'
BKK=timezone(timedelta(hours=7))
LEAGUES={
    'BB0263':'FIBA World Cup Women','BB0268':'Olympic Basketball Men',
    'BB0269':'Olympic Basketball Women','BB0271':'EuroBasket Women',
    'BB0272':'FIBA AmeriCup Men','BB0273':'FIBA AmeriCup Women',
    'BB0274':'FIBA Asia Cup Men','BB0275':'FIBA Asia Cup Women',
    'BB0276':'FIBA AfroBasket Men','BB0277':'FIBA AfroBasket Women',
}
NAMES={'Turkey':'Türkiye','Czech Republic':'Czechia','Ivory Coast':"Côte d'Ivoire",
       'South Korea':'Korea','D.R. Congo':'Congo DR'}

def download(url,limit):
    req=Request(url,headers={'User-Agent':'Rallybook/1.0 (international basketball archive)'})
    with urlopen(req,timeout=35) as r:
        loc=urlsplit(r.geturl())
        if loc.scheme!='https' or loc.hostname not in ('www.kaggle.com','storage.googleapis.com'):
            raise ValueError('Unexpected download host')
        data=r.read(limit+1)
    if len(data)>limit:raise ValueError('Oversized archive')
    return data

def stream(name,version):
    limit=16_000_000 if name=='odds_open_close.csv' else 2_000_000
    data=download(BASE+'download/'+SLUG+'/'+name+'?datasetVersionNumber='+str(version),limit)
    if data.startswith(b'PK'):
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if z.getinfo(name).file_size>limit:raise ValueError('Oversized CSV')
            data=z.read(name)
    return csv.DictReader(io.TextIOWrapper(io.BytesIO(data),encoding='utf-8-sig',newline=''))

def instant(text):
    d=datetime.fromisoformat(text.replace('Z','+00:00'))
    if d.utcoffset()!=timedelta():raise ValueError('Not UTC')
    return d

def participants(r):
    women=r['competition'].endswith(' Women')
    for side in ('home','away'):
        team=r[side+'_team']
        if women!=team.endswith(' W'):raise ValueError('Gender mismatch')
        name=team.removesuffix(' W')
        if r['competition']=='Olympic Basketball Women' and name=='USA':name='United States'
        yield NAMES.get(name,name)

def qualifiers(games,tables,source):
    table=next((t for t in tables if t['ref']=='BB0269' and t['season']=='2024'),None)
    if not table:return []
    wanted={v[1]:[v[i] for i in (2,3,5,6,7)] for g in table['groups'] for v in g['rows']}
    groups={v[1]:g['title'] for g in table['groups'] for v in g['rows']}
    observed=defaultdict(lambda:[0]*5)
    pairs=set()
    result=[]
    for r in games:
        if r['competition']!=LEAGUES['BB0269'] or r['season']!='2024' or not r['date'].startswith('2024-02-'):continue
        a,b=participants(r)
        x,y=int(r['home_score']),int(r['away_score'])
        t=instant(r['start_time_utc'])
        if (a not in groups or b not in groups or groups[a]!=groups[b] or a==b or x==y or
                min(x,y)<=0 or not '2024-02-08'<=str(t.date())<='2024-02-12'):return []
        pairs.add(frozenset((a,b)))
        for team,s,o in ((a,x,y),(b,y,x)):
            for k,n in enumerate((1,s>o,s<o,s,o)):observed[team][k]+=n
        result.append(dict(ref='BB0269',season='2024',date=str(t.astimezone(BKK).date()),
            start=r['start_time_utc'],a=a,b=b,x=x,y=y,stage=groups[a],provider=PROVIDER,source=source))
    if len(result)==len(pairs)==24 and len(wanted)==16 and observed==wanted:return result
    return []

def project(games,odds,archive,source):
    fixtures=defaultdict(list)
    for m in archive:
        if m['ref'] not in LEAGUES or not m.get('start'):continue
        stamp=instant(m['start'])
        if str(stamp.astimezone(BKK).date())!=m['date']:continue
        fixtures[LEAGUES[m['ref']],m['season'],stamp,m['a'],m['b'],m['x'],m['y']].append(m)
    by_id={}
    matched=Counter()
    ids=Counter(g['game_id'] for g in games)
    for g in games:
        if ids[g['game_id']]!=1 or g['competition'] not in LEAGUES.values():continue
        try:
            key=(g['competition'],g['season'],instant(g['start_time_utc']),*participants(g),
                 int(g['home_score']),int(g['away_score']))
        except (ValueError,TypeError):continue
        if len(fixtures.get(key,()))==1:
            by_id[g['game_id']]=key
            matched[key]+=1
    quotes={}
    for r in odds:
        k=by_id.get(r['game_id'])
        if not k or matched[k]!=1 or r['market']!='moneyline' or r['open_line'] or r['close_line']:continue
        book=r['bookmaker'].strip()
        if not book or len(book)>100:continue
        try:
            opening,closing=([float(r[p+'_'+s+'_odds']) for s in ('home','away')] for p in ('open','close'))
            if not all(1<v<=10000 for v in opening+closing):continue
            start,end=r['open_time_utc'] or None,r['close_time_utc'] or None
            if not end or instant(end)>k[2] or start and instant(start)>instant(end):continue
        except (ValueError,TypeError):continue
        m=fixtures[k][0]
        item={field:m[field] for field in ('ref','season','date','a','b','x','y')}
        item.update(book=book,opening=opening,closing=closing,openAt=start,closeAt=end,source=source,provider=PROVIDER)
        marker=k,book.casefold()
        if marker in quotes and quotes[marker]!=item:quotes[marker]=None
        else:quotes[marker]=item
    return [row for marker,row in sorted(quotes.items()) if row]

def packed(rows):
    return gzip.compress(json.dumps(rows,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode(),mtime=0)

def refresh(read_committed):
    def read(path):
        try:raw=read_committed(path)
        except FileNotFoundError:return []
        return json.loads(gzip.decompress(raw)) if raw else []
    old=read(PRICES)
    archive=read(MATCHES)
    try:
        release=json.loads(download(BASE+'view/'+SLUG,500_000))
        if release['licenseName']!='MIT' or release['ref']!=SLUG:return {}
        version=int(release['currentVersionNumber'])
        source='https://www.kaggle.com/datasets/'+SLUG+'/versions/'+str(version)
        has_qualifiers=any(m['ref']=='BB0269' and m['season']=='2024' for m in archive)
        if old and old[0]['source']==source and has_qualifiers:return {}
        games=list(stream('games.csv',version))
        additions=[] if has_qualifiers else qualifiers(games,read(TABLES),source)
        quotes=project(games,stream('odds_open_close.csv',version),archive+additions,source)
        def marker(m):return tuple(m[k] for k in ('ref','season','date','a','b','x','y','book'))
        if not quotes or not set(map(marker,old)).issubset(map(marker,quotes)):return {}
        changes={}
        if quotes!=old:changes[PRICES]=packed(quotes)
        if additions:
            changes[MATCHES]=packed(sorted(archive+additions,key=lambda m:marker_game(m)))
        return changes
    except (OSError,ValueError,KeyError,TypeError,zipfile.BadZipFile,csv.Error) as e:
        print('Retained FIBA archive',type(e).__name__)
        return {}

def marker_game(m):
    return m['ref'],m['season'],m['date'],m['a'],m['b']

if __name__=='__main__':
    root=Path(__file__).resolve().parents[1]
    for name,payload in refresh(lambda path:(root/path).read_bytes()).items():
        (root/name).write_bytes(payload)
        print(name,len(json.loads(gzip.decompress(payload))))
