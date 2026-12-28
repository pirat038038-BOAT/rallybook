"""World rankings from dated source snapshots. Never interpolate ranks."""
from datetime import datetime, date, timedelta, timezone
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.parse import urlsplit
from html import unescape
from collections import defaultdict
import gzip,json,re,io,time,zipfile

ROOT=Path(__file__).resolve().parents[1]
PATH='data/world-rank/'
TODAY=datetime.now(timezone.utc).date()
def packed(v):
    return gzip.compress(json.dumps(v,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode(),compresslevel=6,mtime=0)
def get(url,limit=5_000_000):
    with urlopen(Request(url,headers={'User-Agent':'Rallybook/1.0 (public sports ranks)'}),timeout=16) as res:
        if urlsplit(res.url).hostname!=urlsplit(url).hostname:raise ValueError('Unexpected host')
        body=res.read(limit+1)
        if len(body)>limit:raise ValueError('Response too large')
        return body
def page(url):
    return get(url).decode('utf-8','replace')

def release(key,when,source,rows,mode='official'):
    dt=date.fromisoformat(when)
    if dt>TODAY or dt.isoformat()!=when or not source.startswith('https://'):raise ValueError('Publication date')
    rows.sort(key=lambda r:(r[0],r[2]))
    if len(rows)<5 or rows[0][0]<1 or len(set(r[1] for r in rows))!=len(rows):raise ValueError('Invalid participants')
    if any(not isinstance(r[0],int) or r[0]<1 or not r[1] or not r[2] or r[3] is not None and not isinstance(r[3],(int,float)) for r in rows):raise ValueError('Invalid ranking')
    return dict(key=key,date=when,source=source,mode=mode,rows=rows)
def month(n):
    y,m=divmod(TODAY.year*12+TODAY.month-1-n,12)
    return date(y,m+1,1)
def fide_official(group):
    url='https://ratings.fide.com/a_top.php?list='+group
    body=page(url)
    stamp=datetime.strptime(re.search(r'Top 100 \w+ (\w+ \d{4})',body)[1],'%B %Y').date()
    rows=[]
    for part in re.findall(r'<tr>(.*?)</tr>',body,re.S):
        cells=[unescape(re.sub('<[^>]*>','',s)).strip() for s in re.findall('<td[^>]*>(.*?)</td>',part,re.S)]
        if len(cells)<5:continue
        rows.append([int(cells[0]),'fide-'+re.search('/profile/([0-9]+)',part)[1],cells[1],int(cells[3]),cells[2],cells[4]])
    if len(rows)!=100:raise ValueError('FIDE list incomplete')
    return release('CH-'+group,stamp.isoformat(),url,rows)

def fide_month(stamp):
    # Compute competition ranks from monthly active standard players.
    # Never reproduce official tie breaks without a published leaderboard.
    label=stamp.strftime('%b%y').lower()
    url=f'https://ratings.fide.com/download/standard_{label}frl.zip'
    data=get(url,25_000_000)
    pools=defaultdict(list)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        member=z.getinfo('standard_'+label+'frl.txt')
        if member.file_size>245_000_000:raise ValueError('FIDE file size')
        with z.open(member) as f:
            header=f.readline()
            name,fed,sex,rate,gms,bday,flag=[header.index(k) for k in [b'Name',b'Fed',b'Sex',label.upper().encode(),b'Gms',b'B-day',b'Flag']]
            for line in f:
                if line[rate:rate+4]<b'1900' or b'i' in line[flag:].lower():continue
                try:
                    elo=int(line[rate:gms]);birth=line[bday:flag].strip().decode('ascii')
                    if not 1900<=elo<=3000:continue
                    pid='fide-'+str(int(line[:name]))
                    person=line[name:fed].decode('utf-8','replace').strip()
                    country=line[fed:sex].strip().decode('ascii')
                except (UnicodeError,ValueError):continue
                row=[pid,person,elo,country,birth]
                pools['open'].append(row)
                group={b'M':'men',b'F':'women'}.get(line[sex:sex+1])
                if not group:continue
                pools[group].append(row)
                if birth.isdigit() and 0<stamp.year-int(birth)<=20:
                    pools['juniors'].append(row)
                    pools['boys' if group=='men' else 'girls'].append(row)
    results=[]
    for key,rows in pools.items():
        rows.sort(key=lambda r:(-r[2],r[1]))
        out=[];previous=None
        for i,row in enumerate(rows):
            if previous!=row[2]:
                if i>=100:break
                previous=row[2];rank=i+1
            out.append([rank,*row])
        if len(out)<100:raise ValueError('Too few players')
        results.append(release('CH-'+key,stamp.isoformat(),url,out,'derived'))
    if len(results)!=6:raise ValueError('Incomplete FIDE categories')
    return results

def rugby(url):
    obj=json.loads(get(url))
    rows=[[r['pos'],'wr-'+r['team']['id'],r['team']['name'],round(r['pts'],2),r['team']['abbreviation']] for r in obj['entries']]
    return release('RG-'+('men' if '/mru?' in url else 'women'),obj['effective']['label'],url,rows)
def insert(archive,items):
    for x in items:
        book=archive.setdefault(x['key'],{})
        old=book.get(x['date'])
        if old and (old['mode']=='official' and x['mode']!='official' or len(x['rows'])<.85*len(old['rows'])):continue
        book[x['date']]=x


# Dated tables adapted from Wikipedia under CC BY-SA 4.0.
WIKI={'BD':'BWF_World_Ranking','TT':'ITTF_World_Ranking','VB':'FIVB_World_Ranking',
      'BS':'WBSC_World_Rankings','FS':'Futsal','FB-men':'FIFA_Men%27s_World_Ranking',
      'FB-women':'FIFA_Women%27s_World_Ranking','IH':'IIHF_World_Ranking',
      'CR-men':'ICC_Men%27s_ODI_Team_Rankings','CR-women':'ICC_Women%27s_ODI_Team_Rankings'}
def clean(x):
    return ' '.join(unescape(re.sub(r'<.*?>','',re.sub(r'<sup\b.*?</sup>','',x,flags=re.S),flags=re.S)).split())
def tables(body):
    for t in re.finditer(r'<table\b[^>]*>(.*?)</table>',body,re.S|re.I):
        titles=re.findall('<h[23][^>]*>(.*?)</h[23]>',body[:t.start()],re.S)
        heading=clean(titles[-1]) if titles else ''
        cap=clean(' '.join(re.findall(r'<caption[^>]*>(.*?)</caption>',t[1],re.S)))
        yield heading,cap,[[clean(c) for c in re.findall(r'<t[hd]\b[^>]*>(.*?)</t[hd]>',r,re.S|re.I)] for r in re.findall(r'<tr\b[^>]*>(.*?)</tr>',t[1],re.S|re.I)]
def day(text):
    match=re.search(r'(\d{1,2} [A-Z][a-z]+ \d{4})',text.replace(',',''))
    return datetime.strptime(match[1],'%d %B %Y').date().isoformat() if match else None
def points(s):
    return float(s.replace(',',''))
def wikipedia(code,source=None,body=None):
    url=source or ('https://en.wikipedia.org/wiki/'+WIKI[code])
    items=[]
    for heading,cap,t in tables(body or page(url)):
        if len(t)<7 or not t[0]:continue
        try:
            title=t[0][0]
            group='women' if 'women' in heading.lower() else 'men' if 'men' in heading.lower() else ''
            if code in ('BD','TT'):
                label=re.search(r'(?:BWF World Rankings|ITTF World Ranking) \((.*?)\)',title)
                if not label:continue
                cat={"men's singles":'MS',"women's singles":'WS',"men's doubles":'MD',"women's doubles":'WD',"mixed doubles":'XD'}.get(label[1].lower())
                if not cat:continue
                lines=[]
                for i,r in enumerate(t):
                    if len(r)<5 or not r[0].isdigit():continue
                    name=r[3];country=r[2]
                    if cat.endswith('D'):
                        if len(t[i+1])<2 or t[i+1][0].isdigit():continue
                        name+=' / '+t[i+1][1]
                    lines.append([int(r[0]),country+'|'+name,name,points(r[4]),country])
                key=code+'-'+cat;d=day(title)
            elif code=='IH':
                if len(t[0])<13 or t[0][2]!='Team' or 'Total' not in t[0][10] or not group:continue
                for column in [0,1]:
                    d=datetime.strptime(t[0][column].replace('Rank','').strip(),'%b%Y').date().isoformat()
                    lines=[[int(r[column]),r[2],r[2],points(r[10+column*2]),''] for r in t[1:] if len(r)>=13 and r[column].isdigit() and r[10+column*2].isdigit()]
                    items.append(release('IH-'+group,d,url,lines,'month'))
                continue
            elif code.startswith('CR-') and t[0]==['Team','Matches','Points','Rating'] and 'ODI Team Rankings' in t[-1][0]:
                lines=[[i,r[0],r[0],points(r[3]),''] for i,r in enumerate(t[1:],1) if len(r)==4 and r[3].isdigit()]
                key=code;d=day(t[-1][0])
            else:
                if code.startswith('FB-') and t[1] and 'Top 20 rankings as of' in t[1][0]:
                    key=code;d=day(t[1][0])
                elif code in ('VB','FS') and 'rankings as of' in title.lower() and group:
                    key=code+'-'+group;d=day(title)
                elif code=='BS' and "Men's Baseball as of" in title:
                    key='BS-men';d=day(title)
                else:continue
                lines=[[int(r[0]),r[2],r[2],points(r[3]),''] for r in t if len(r)==4 and r[0].isdigit()]
            if d and lines and lines[0][0]==1 and all(len(r[2])<120 for r in lines):
                items.append(release(key,d,url,lines,'wiki'))
        except (IndexError,ValueError,TypeError):continue
    return items

def fiba(group):
    url='https://www.fiba.basketball/en/ranking/'+group
    payload=page(url).replace('\\"','"').split('"initialRanking":',1)[1]
    doc=json.JSONDecoder().raw_decode(payload)[0]
    rows=[[r['worldRank'],'fiba-'+str(r['organisationId']),r['countryName'],r['currentPoints'],r['fibaCode']] for r in doc['items'] if r.get('worldRank')]
    return release('BB-'+group,doc['asOfDate'][:10],url,rows)


def tennis(public):
    archive={}
    for folder in ('daily/rankings','official-ranking-history'):
        for path in sorted((public/folder).glob('*.json.gz')):
            try:
                doc=json.loads(gzip.decompress(path.read_bytes()))
                key={'men':'M','women':'W'}[doc['gender']]+{'singles':'S','doubles':'D'}[doc['discipline']]
                # Include a whole tied cohort when the 500th spot is shared.
                rows=[[r['rank'],pid,r['name'],r.get('points'),r.get('country') or '']
                      for pid,r in doc['players'].items() if isinstance(r.get('rank'),int) and 0<r['rank']<=500 and r.get('name')]
                insert(archive,[release('TN-'+key,doc['date'],doc['source'],rows,'tour')])
            except (KeyError,ValueError,TypeError,AttributeError,OSError):continue
    return archive

def stage(public):
    target=public/'center/data/world'
    target.mkdir(parents=True,exist_ok=True)
    groups={p.name.split('.')[0]:json.loads(gzip.decompress(p.read_bytes())) for p in (ROOT/PATH).glob('*.json.gz')}
    groups['TN']=tennis(public)
    beach=ROOT/'scripts/world-beach.py'
    if beach.is_file():
        import runpy
        groups['BV']=runpy.run_path(str(beach))['lists']()
    index={}
    for code,archive in groups.items():
        if not archive:continue
        body=packed(archive)
        if len(body)>23_000_000:raise ValueError('Ranking file too large')
        (target/(code+'.json.gz')).write_bytes(body)
        index[code]={k:{'start':min(v),'end':max(v),'lists':len(v),'counts':sum(len(r['rows']) for r in v.values())} for k,v in archive.items()}
    (target/'index.json.gz').write_bytes(packed(index))
    return index

def refresh(read_committed):
    # A few requests per cycle. Unavailable sources do not remove existing data.
    try:state=json.loads(read_committed(PATH+'checkpoint.json'))
    except (FileNotFoundError,KeyError):state={}
    now=int(time.time())
    if now<state.get('next',0):return {}
    jobs=[('RG',rugby,f'https://api.wr-rims-prod.pulselive.com/rugby/v3/rankings/{g}ru?language=en') for g in ('m','w')]
    jobs.extend(('BB',fiba,g) for g in ('men','women','boys','girls'))
    jobs.extend((key.split('-')[0],wikipedia,key) for key in WIKI)
    jobs.extend(('CH',fide_official,k) for k in ('open','women','juniors','girls'))
    jobs.extend([('SN',snooker,None),('MMA',ufc,None)])
    turn=state.get('turn',0)%len(jobs)
    selected=[jobs[turn]]
    old={};docs={}
    def read(code):
        if code not in docs:
            try:data=read_committed(PATH+code+'.json.gz')
            except (FileNotFoundError,KeyError):data=None
            old[code]=data
            docs[code]=json.loads(gzip.decompress(data)) if data else {}
        return docs[code]
    if month(0).isoformat() not in read('CH').get('CH-men',{}) and now>=state.get('fide',0):
        selected.append(('CH',fide_month,month(0)))
        state['fide']=now+86400
    for code,fn,arg in selected:
        try:
            items=fn(arg)
            insert(read(code),items if isinstance(items,list) else [items])
        except Exception as exc:print('::warning::Retaining world rankings',code,type(exc).__name__)
    state.update(turn=turn+1,next=now+3300)
    changes={PATH+'checkpoint.json':json.dumps(state).encode()}
    for code,doc in docs.items():
        if doc and packed(doc)!=old[code]:changes[PATH+code+'.json.gz']=packed(doc)
    return changes


def snooker(season=None,body=None):
    url='https://www.snooker.org/res/index.asp?template=31'
    if season:url+='&season='+str(season)
    body=body or page(url)
    stamp=re.search(r'Generated:\s*<span[^>]*>(\d{4}-\d\d-\d\d) ',body)[1]
    table=next(t for _,_,t in tables(body) if len(t)>100 and t[0][9:11]==['Name','Nationality'])
    players=re.findall(r'\?player=(\d+)"[^>]*>(.*?)</a>',body,re.S)
    if len(players)!=len(table)-1:raise ValueError('Mismatched snooker ID')
    rows=[]
    for (pid,name),r in zip(players,table[1:]):
        name=clean(name)
        if not r[9].startswith(name):raise ValueError('Mismatched player')
        rows.append([int(r[0].strip('.')),'snooker-'+pid,name,int(r[11]),r[10]])
    return release('SN-open',stamp,url,rows,'tour')

def ufc(_,body=None):
    url='https://www.ufc.com/rankings'
    body=body or page(url)
    match=re.search(r'data-rankings-footer="media"[^>]*>Last\s+updated: (\w+), ([A-Za-z]+)\.? (\d+)',body)
    # UFC supplies weekday and month/day. Accept only recent, unambiguous
    # dates where the publication weekday agrees and season images corroborate.
    dates=[]
    for y in (TODAY.year,TODAY.year-1):
        stamp=datetime.strptime(f'{y} {match[2][:3]} {match[3]}','%Y %b %d').date()
        if stamp.strftime('%A')==match[1] and 0<=(TODAY-stamp).days<50 and f'/s3/{y}-' in body:dates.append(stamp)
    if len(dates)!=1:raise ValueError('Ambiguous UFC list date')
    items=[]
    for _,cap,t in tables(body.split("block-views-blockathlete-rankings-meta-rankings",1)[0]):
        if not cap.startswith(("Men's Pound-for-Pound","Women's Pound-for-Pound")):continue
        rows=[[int(r[0]),'ufc-'+r[1].casefold(),r[1],None,''] for r in t if r[0].isdigit()]
        items.append(release('MMA-'+('men' if cap.startswith('Men') else 'women'),dates[0].isoformat(),url,rows))
    if len(items)!=2:raise ValueError('Missing UFC pound-for-pound rankings')
    return items
