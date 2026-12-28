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
        # The WBA generates fresh PDF URL suffixes on each page view.
        if old and x['key'].startswith('BOX-') and x['rows']==old['rows'] and '-ranking-pdf/' in old['source']:continue
        if old and (old['mode']=='official' and x['mode']!='official' or len(x['rows'])<.85*len(old['rows'])):continue
        if old and all(old.get(k)==x.get(k) for k in ('source','rows','mode')):continue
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
    archive={};wta={}
    for folder in ('daily/rankings','tennis-net','official-ranking-history'):
        for path in sorted((public/folder).glob('????-??-??-*-*.json.gz')):
            try:
                doc=json.loads(gzip.decompress(path.read_bytes()))
                key={'men':'M','women':'W'}[doc['gender']]+{'singles':'S','doubles':'D'}[doc['discipline']]
                if key=='WS':
                    wta.update({'wta-'+str(r['officialId']):pid for pid,r in doc['players'].items() if r.get('officialId')})
                # Include a whole tied cohort when the 500th spot is shared.
                rows=[[r['rank'],pid,r['name'],r.get('points'),r.get('country') or '']
                      for pid,r in doc['players'].items() if isinstance(r.get('rank'),int) and 0<r['rank']<=500 and r.get('name')]
                insert(archive,[release('TN-'+key,doc['date'],doc['source'],rows,'tour')])
            except (KeyError,ValueError,TypeError,AttributeError,OSError):continue
    file=ROOT/'data/racket-ranks/TN.json.gz'
    if file.exists():
        for gender,doc in json.loads(gzip.decompress(file.read_bytes())).items():
            group='TN-MS' if gender=='men' else 'TN-WS'
            day=doc['date']
            if day in archive.get(group,{}) or day>str(TODAY):continue
            source=('https://tennisexplorer.net/ranking/atp-men/?date='+day+'&t=singles' if gender=='men'
                    else 'https://www.wtatennis.com/rankings/singles')
            rows=[[rank,wta.get(pid,pid),name,other[0] if other else None,other[1] if len(other)>1 else '']
                  for pid,(rank,name,*other) in doc['players'].items() if 0<rank<=500]
            if len(rows)>=300 and len({r[1] for r in rows})==len(rows):
                insert(archive,[release(group,day,source,rows,'tour')])
    return archive

def stage(public):
    target=public/'center/data/world'
    target.mkdir(parents=True,exist_ok=True)
    groups={p.name.split('.')[0]:json.loads(gzip.decompress(p.read_bytes())) for p in (ROOT/PATH).glob('*.json.gz')}
    groups['TN']=tennis(public)
    table=ROOT/'data/tt-positions/positions.json.gz'
    if table.exists():
        for d in json.loads(gzip.decompress(table.read_bytes())):
            if d.get('scope')!='world':continue
            cat='TT-'+d['discipline']
            rows=[[n,'ttg-'+str(pid),name,points,country] for n,name,country,pid,points in d['rows']]
            issue=release(cat,d['date'],d['source'],rows,'guide')
            archive=groups.setdefault('TT',{}).setdefault(cat,{})
            if len(archive.get(d['date'],{}).get('rows',[]))<len(rows):archive[d['date']]=issue
    official=ROOT/'data/tt-positions/series.json.gz'
    if official.exists():
        packet=json.loads(gzip.decompress(official.read_bytes()))
        past=[issue for book in packet.get('worldHistory',{}).values() for issue in book.values()]
        for d in past+list(packet['docs'].values()):
            if d.get('kind')!='world':continue
            cat=d['group']
            issue=release(cat,d['date'],d['source'],d['rows'])
            groups.setdefault('TT',{}).setdefault(cat,{})[d['date']]=issue
    badminton=ROOT/'data/racket-ranks/BD.json.gz'
    if badminton.exists():
        for key,book in json.loads(gzip.decompress(badminton.read_bytes())).items():
            groups.setdefault('BD',{}).setdefault(key,{}).update(book)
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
    jobs.extend(federation_jobs())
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
            items=items if isinstance(items,list) else [items]
            for item in items:item['collectedAt']=datetime.now(timezone.utc).isoformat(timespec='seconds')
            insert(read(code),items)
        except Exception as exc:print('::warning::Retaining world rankings',code,type(exc).__name__)
    # On the WBA turn request at most one older issue per sex. Move past
    # unavailable issues, then revisit gaps on the next pass through the archive.
    if selected[0][1] is wba:
        sex=selected[0][2]
        cursor='wba_'+sex
        book=read('BOX')
        covered=set()
        for key,versions in book.items():
            if not key.startswith('BOX-'+sex+'_'):continue
            for item in versions.values():
                match=re.search(r'-ranking-pdf/(\d+)/(\d+)/',item['source'])
                if match:covered.add(date(int(match[1]),int(match[2]),1))
        start=date(2000,1,1) if sex=='men' else date(2018,4,1)
        issue=date.fromisoformat(state[cursor]) if cursor in state else month(1)
        while issue>=start and issue in covered:
            issue=(issue-timedelta(days=1)).replace(day=1)
        if issue>=start:
            try:insert(book,[dict(item,collectedAt=datetime.now(timezone.utc).isoformat(timespec='seconds')) for item in wba(sex,edition=issue)])
            except Exception as exc:print('::warning::WBA issue unavailable',sex,issue,type(exc).__name__)
            state[cursor]=(issue-timedelta(days=1)).replace(day=1).isoformat()
        else:state.pop(cursor,None)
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


def federation_jobs():
    return [(sport,fn,sex) for sport,fn in [('MT',wbc_muay),('BOX',wba),('AF',ifaf_flag)] for sex in ('men','women')]

def division_key(code,sex,title):
    weight=title.upper().replace('LT. ', 'LIGHT ').replace('-', ' ').replace(' ', '_')
    if weight=='MINIMUM':weight='MINIMUMWEIGHT'
    if not re.fullmatch(r'[A-Z_]{4,35}WEIGHT|[A-Z]+WEIGHT',weight):
        raise ValueError('Invalid weight division')
    return code+'-'+sex+'_'+weight

def wbc_muay(sex,body=None):
    url='https://www.wbcmuaythai.com/'+{'men':'male','women':'female'}[sex]
    text=body or page(url)
    header=clean(text[text.index('<h2'):text.index('<ol class="listrank"')])
    info=re.search(r'WORLD RANKINGS\W+([A-Z]+) (20\d{2})\b.{0,35}?Covering results up to (\w+ \d{1,2})\b',header,re.I)
    edition=datetime.strptime(info[1]+' '+info[2],'%B %Y').date()
    # WBC specifies an edition month and the results cut-off day, not an issue timestamp.
    stamp=datetime.strptime(info[3]+' '+info[2],'%B %d %Y').date()
    if stamp.month!=edition.month: raise ValueError('Ambiguous Muay Thai results date')
    results=[]
    for mat in re.finditer(r'<ol class="listrank">(.*?)</ol>',text,re.S):
        title=clean(re.findall('<h3[^>]*>(.*?)</h3>',text[:mat.start()],re.S)[-1])
        group=division_key('MT',sex,title)
        rows=[]
        for rank,item in enumerate(re.findall(r'<li\b[^>]*>(.*?)</li>',mat[1],re.S),1):
            # Preserve actual ordered-list positions, including gaps for vacant slots.
            fighter=clean(item).rstrip(' *')
            if fighter.upper() in ('VACANT','NOT RATED',''):continue
            name,country=fighter.rsplit('(',1)
            name=name.strip();country=country.rstrip(') ').strip()
            if not country or not name:raise ValueError('Incomplete athlete')
            rows.append([rank,'wbcmt-'+sex+'|'+name.casefold()+'|'+country.casefold(),name,None,country])
        # A few source lists repeat an athlete at conflicting ranks. Exclude
        # both conflicting entries without renumbering anyone else.
        ids=[r[1] for r in rows]
        rows=[r for r in rows if ids.count(r[1])==1]
        if len(rows)>=5:results.append(release(group,stamp.isoformat(),url,rows))
    if len(results)<8 or len({x['key'] for x in results})!=len(results):raise ValueError('Muay Thai divisions')
    return results

def wba(sex,body=None,edition=None):
    url='https://www.wbaboxing.com/'+{'men':'wba-ranking','women':'wba-female-ranking'}[sex]
    if edition and body is None:
        # Public Search Rankings form. Confirm the requested month in the returned issue.
        from urllib.parse import urlencode
        data=urlencode({'dates':f'{edition.year}:{edition.month}:'}).encode()
        req=Request(url,data=data,headers={'User-Agent':'Rallybook/1.0 (public sports ranks)'})
        with urlopen(req,timeout=16) as response:
            if response.url!=url:raise ValueError('Unexpected WBA redirect')
            data=response.read(2_000_001)
            if len(data)>2_000_000:raise ValueError('Unexpected WBA size')
            body=data.decode('utf-8')
    text=body or page(url)
    month=re.search(r'Ranking\s+as of\s+([A-Z]+)\s+(20\d{2})\s*</h2>',text,re.I)
    stamp=re.search(r'<p>\s*([A-Z][a-z]+) (\d{1,2})(?:st|nd|rd|th)?, (20\d{2})\s*</p>',text)
    when=datetime.strptime(' '.join(stamp.groups()),'%B %d %Y').date()
    issue=datetime.strptime(' '.join(month.groups()),'%B %Y').date()
    if edition and issue!=edition.replace(day=1):raise ValueError('Wrong WBA archive issue')
    pdf=re.search(re.escape(url)+r'-pdf/([0-9]{4})/([0-9]{1,2})/[0-9]+(?=")',text)
    if pdf:
        if (int(pdf[1]),int(pdf[2]))!=(issue.year,issue.month):raise ValueError('Mismatched WBA PDF')
        url=pdf[0]
    # January 2026 men was explicitly dated 1 Feb. Keep the reported day,
    # accepting a rollover only when the month-specific PDF also agrees.
    if when.replace(day=1)!=issue and not (pdf and when.day==1 and (when-timedelta(days=1)).replace(day=1)==issue):
        raise ValueError('WBA issue mismatch')
    results=[]
    for div in re.split(r'<div class="row custom-widget-header[^>]*>',text)[1:]:
        key=division_key('BOX',sex,clean(div.split('</a>')[0]))
        rows=[]
        for match in re.findall(r'<tr\b[^>]*>(.*?)</tr>',div,re.S):
            cells=[clean(td) for td in re.findall(r'<td\b[^>]*>(.*?)</td>',match,re.S)]
            if len(cells)<2 or not cells[0].isdigit() or cells[1]=='NOT RATED': continue
            pid=re.search(r'/wba-boxer-profile/\?id=(\d+)',match)
            if not pid:continue
            rows.append([int(cells[0]),'wba-'+pid[1],cells[1],None,cells[-1]])
        if len(rows)>=5:results.append(release(key,when.isoformat(),url,rows))
    if len(results)<10 or len({x['key'] for x in results})!=len(results):raise ValueError('WBA divisions')
    return results

def ifaf_flag(sex,body=None,season=None):
    # This is specifically IFAF's national-team FLAG competition, never tackle.
    year=season or TODAY.year-1
    url='https://www.americanfootball.sport/world-ranking/adult-'+sex+('' if year==2025 else '-'+str(year))+'/'
    text=body or page(url)
    stamp=re.search(r'conclusion of activity in (\d{4}) and are effective from (\w+ \d{1,2}, \d{4})',text)
    if int(stamp[1])!=year or 'Flag Football Ranking' not in text:raise ValueError('Unexpected IFAF edition')
    when=datetime.strptime(stamp[2],'%B %d, %Y').date()
    rows=[]
    for match in text.split('<div class="row ranking_row">')[1:]:
        rank,country,pts=[clean(s) for s in re.findall('<div[^>]*>(.*?)</div>',match,re.S)[:3]]
        rows.append([int(rank),'ifaf-flag-'+country.casefold(),country,int(pts),''])
    if len(rows)<30 or rows[0][0]!=1:raise ValueError('Partial IFAF list')
    return release('AF-'+sex,when.isoformat(),url,rows)
