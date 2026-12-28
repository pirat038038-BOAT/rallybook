"""Publish dated, source-specific table tennis rankings without estimating player ranks."""
import gzip, html, json, re, subprocess, unicodedata
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

ROOT=Path(__file__).resolve().parents[1]
FILE='data/tt-positions/positions.json.gz'
HOME='https://www.challengerseries.net/'
GUIDE='https://tabletennis.guide/rating/'
PDF=r'https://www\.challengerseries\.net/wp-content/uploads/20\d\d/\d\d/TTCS_Ranking_\d{6}\.pdf'
def get(url):
    with urlopen(Request(url,headers={'User-Agent':'Rallybook/1.0 (+https://rallybook-sports.pirat038038.workers.dev/)'}),timeout=10) as res:
        if res.url!=url:raise ValueError('Unexpected redirect')
        raw=res.read(4_000_001)
        if len(raw)>4_000_000:raise ValueError('Unexpected ranking size')
        return raw

def day(text):
    d=datetime.strptime(text,'%d.%m.%Y').date()
    if d>datetime.now(timezone.utc).date():raise ValueError('Future ranking')
    return str(d)

def guide(group,raw):
    s=raw.decode()
    cat='MS' if group=='men' else 'WS'
    header=re.search('data-live-ranking="'+cat+'" data-ranking="ranking" data-ranking-date="([0-9.]+)"',s)
    stamp=day(header[1])
    rows=[]
    for part in s.split('data-player="')[1:]:
        t=' '.join(html.unescape(re.sub('<[^>]+>',' ',part)).split())
        m=re.match(r'(\d+)"> Rank: (\d+) .*?Full name: (.+?) Country: (.+?) Rating: (\d+) Increment:',t)
        if not m:continue
        pid,rank,name,country,points=m.groups()
        rows.append([int(rank),name,country,pid,int(points)])
    if (len(rows)<500 or any(a[0]>b[0] or a[4]<b[4] for a,b in zip(rows,rows[1:]))
        or rows[0][0]!=1 or len({r[3] for r in rows})!=len(rows) or not s.strip().endswith('</html>')):
        raise ValueError('Incomplete list')
    return dict(scope='world',discipline=cat,date=stamp,source=GUIDE+group,rows=rows,
                provider='TableTennis.Guide · ITTF',competition='',country='')

def challenger(url,raw):
    if not re.fullmatch(PDF,url) or not raw.startswith(b'%PDF-'):raise ValueError('Unexpected source')
    text=subprocess.check_output(['pdftotext','-layout','-','-'],input=raw,timeout=10).decode()
    stamp=day(re.search(r'^Challenger Series Ranking\s+([0-9.]+)',text)[1])
    if not url.endswith(stamp.replace('-','')[2:]+'.pdf'):raise ValueError('Date mismatch')
    rows=[]
    for line in text.splitlines():
        m=re.fullmatch(r'\s*(\d+)\s+([^,]+),\s+(.+?)\s+([A-Z]{3})\s+\d+,\d+%\s+\d+\s+\d+\s+\d+\s*',line)
        if m:rows.append([int(m[1]),m[3]+' '+m[2],m[4]])
    if len(rows)<10 or [r[0] for r in rows]!=list(range(1,len(rows)+1)):raise ValueError('Invalid league ranks')
    return dict(scope='league',discipline='MS',country='Germany',competition='Challenger Series TT',
                provider='Challenger Series',source=url,date=stamp,rows=rows)

def latest():
    url=max(re.findall(PDF,get(HOME).decode()))
    return challenger(url,get(url))

def refresh(read_committed):
    def read(name,default):
        try:x=read_committed(name)
        except (KeyError,FileNotFoundError):return default
        return json.loads(gzip.decompress(x) if name.endswith('.gz') else x) if x else default
    state='data/tt-positions/checked.json'
    now=str(datetime.now(timezone.utc).date())
    if read(state,None)==now:return {}
    prior=read(FILE,[])
    book={(s['scope'],s['discipline']):s for s in prior}
    for fn in (latest,lambda:guide('men',get(GUIDE+'men')),lambda:guide('women',get(GUIDE+'women'))):
        try:
            row=fn()
            k=row['scope'],row['discipline']
            if k in book and len(row['rows'])<len(book[k]['rows'])*.8:raise ValueError('Partial TT list')
            if k not in book or row['date']>book[k]['date']:book[k]=row
        except Exception as e:print('::warning::Retained TT ranking',type(e).__name__)
    updates={state:json.dumps(now).encode()}
    if prior!=list(book.values()):
        updates[FILE]=gzip.compress(json.dumps(list(book.values()),ensure_ascii=False,separators=(',',':')).encode(),mtime=0)
    return updates

def key(name):
    s=''.join(c for c in unicodedata.normalize('NFKD',name).casefold() if not unicodedata.combining(c))
    words=s.replace('ł','l').split()
    if len(words)<2 or '/' in s or any(len(w)<2 or '.' in w for w in words):return ''
    return ' '.join(sorted(words))

def resolver(public,code):
    if code!='TT':return lambda r,side:None
    path=ROOT/FILE
    docs=json.loads(gzip.decompress(path.read_bytes())) if path.exists() else []
    base=Path(public)/'center/data/world/TT.json.gz'
    if base.exists():
        for cat,editions in json.loads(gzip.decompress(base.read_bytes())).items():
            if cat not in ('TT-MS','TT-WS') or not editions:continue
            e=editions[max(editions)]
            docs.append(dict(scope='world',discipline=cat[3:],date=e['date'],source=e['source'],provider=e['source'].split('/')[2],
                             rows=[[n,name,c,pid] for n,pid,name,_,c,*_ in e['rows']]))
    lookup={}
    for doc in sorted(docs,key=lambda t:t['date'],reverse=True):
        league=doc['scope']=='league'
        group=doc['competition'] if league else 'TT-'+doc['discipline']
        if group in lookup:continue
        index=lookup[group]={}
        for row in doc['rows']:
            token=key(row[1])
            if not token:continue
            pid='ttg-'+str(row[3]) if len(row)==5 else row[3] if len(row)==4 else None
            val=[row[0],'source' if league else 'world',group,doc['date'],doc['provider'],'',None,None,pid,doc['source']]
            index[token]=None if token in index else val
    def resolve(r,side):
        token=key(r.get(side) or '')
        if not token or r.get('discipline') in ('teams','doubles'):return
        if (r.get('league') or r.get('competition'))=='Challenger Series TT' and r.get('country')=='Germany':
            v=lookup.get('Challenger Series TT',{}).get(token)
            if v:return v
        sex=r.get('gender')
        choices=[lookup.get(k,{}).get(token) for k,g in [('TT-MS','men'),('TT-WS','women')] if not sex or sex==g]
        found=[r for r in choices if r]
        if len(found)==1:return found[0]
    return resolve
