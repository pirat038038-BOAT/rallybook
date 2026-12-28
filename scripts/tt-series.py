"""Dated national, world and Setka Cup lists, no estimates."""
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen
from concurrent.futures import ThreadPoolExecutor
import gzip,json,re,subprocess,unicodedata

ROOT=Path(__file__).resolve().parents[1]
FILE='data/tt-positions/series.json.gz'
WTT='https://wtt-web-frontdoor-cthahjeqhbh6aqe3.a01.azurefd.net/ranking/'
CZ='https://registr.ping-pong.cz/htm/docs/'
SC='https://tabletennis.setkacup.com/api/Players/en/rating'
def today():return datetime.now(timezone.utc).date()

def fetch(url):
    with urlopen(Request(url,headers={'User-Agent':'Rallybook/1.0 (+https://rallybook-sports.pirat038038.workers.dev/)'}),timeout=12) as r:
        b=r.read(3000001)
        if r.url!=url or len(b)>3000000:raise ValueError('Unexpected response')
        if r.headers.get('Content-Encoding')=='br':
            b=subprocess.check_output(['node','-e',"process.stdout.write(require('zlib').brotliDecompressSync(require('fs').readFileSync(0),{maxOutputLength:3000000}))"],input=b,timeout=8)
        return b

def book(kind,group,provider,stamp,link,raw,rows):
    if stamp>today() or len(rows)<90:raise ValueError('Incomplete publication')
    return dict(kind=kind,group=group,provider=provider,date=str(stamp),source=link,raw=raw,rows=rows)

def wtt(age):
    raw=WTT+age+'_SINGLES.json'
    d=json.loads(fetch(raw))
    if d['Source']!='ITTF/WTT' or d['StatusCode']!=200:raise ValueError('Invalid WTT')
    docs={}
    for code in ('MS','WS'):
        people=[p for p in d['Result'] if p['SubEventCode']==code]
        stamp,={datetime.strptime(p['PublishDate'].split()[0],'%m/%d/%Y').date() for p in people}
        rows=[[int(p['RankingPosition']),'ittf-'+str(p['IttfId']),p['PlayerName'],int(p['RankingPointsYTD']),p['AssociationCountryCode']] for p in people]
        if (len(rows)<100 or len({r[1] for r in rows})!=len(rows) or rows[0][0]!=1 or
            any(a[0]>b[0] or a[3]<b[3] for a,b in zip(rows,rows[1:])) or
            any(p['CategoryCode']!=age or not str(p['IttfId']).isdigit() for p in people)):raise ValueError('Invalid WTT ranks')
        group='TT-'+('' if age=='SEN' else 'Youth-')+code
        docs[age+code]=book('world',group,'ITTF / WTT',stamp,'https://www.worldtabletennis.com/rankings',raw,rows)
    return docs

def czech():
    source=CZ+'zebricky.php'
    listing=fetch(source).decode('cp1250',errors='replace')
    docs={}
    for i,code,title in [(1,'MS','MUŽŮ'),(2,'WS','ŽEN')]:
        pdf=re.search(r'/htm/docs/zebricky/(420000-'+str(i)+r'-\d+\.pdf)',listing)[1]
        raw=CZ+'zebricky/'+pdf
        data=fetch(raw)
        if not data.startswith(b'%PDF-'):raise ValueError('PDF missing')
        text=subprocess.check_output(['pdftotext','-layout','-','-'],input=data,timeout=10).decode()
        if 'ZÁKLADNÍ ŽEBŘÍČEK '+title+' ČR' not in text:raise ValueError('Category mismatch')
        day,month,year=map(int,re.search(r'Aktualizace\s+(\d+)\.\s*(\d+)\.\s*(\d{4})',text).groups())
        season=re.search(r'ZA SEZÓNU\s+(\d{4}/\d{4})',text)[1]
        # Exclude additional N entries. Keep printed ties.
        rows=sorted([int(n),None,first+' '+last] for n,last,first in re.findall(
            r'(?:^ *| {3,})(\d+) +([^\W\d_][\w-]+) +([^\W\d_][\w-]+) ',text,re.M))
        if len(rows)!=100 or any(row[0]!=i and (i==1 or row[0]!=rows[i-2][0]) for i,row in enumerate(rows,1)):raise ValueError('Unexpected ČAST ranking')
        docs['CZ'+code]=book('national','ČR · '+code+' · '+season,'ČAST',date(year,month,day),raw,source,rows)
    return docs

def czech_points():
    # ČAST's separate, dated points order extends beyond the top 100
    # of the annual national list. Never append it to the national table.
    year=today().year-1
    base='https://registr.ping-pong.cz/htm/bodoveporadi/muzi/'
    url=base+str(year)+'/index.php'
    html=fetch(url).decode('cp1250',errors='replace')
    stamp=datetime.strptime(re.search(r'Verze:(?:</b>)?\s*(\d+\.\d+\.\d{4})',html)[1],'%d.%m.%Y').date()
    season=f'{year}/{year+1}'
    if season not in html or 'Bodové pořadí' not in html:raise ValueError('Invalid points list')
    rows=[[int(n),None,name] for n,name in re.findall(
        r'(?i)<TD Align="Right">(\d+)</TD><TD Align="Right"><a href="[^"]+">([^<]+)</a>',html)]
    if len(rows)<=100 or rows[0][0]!=1 or any(a[0]>b[0] for a,b in zip(rows,rows[1:])):
        raise ValueError('Incomplete points list')
    return {'CPMS':book('national','ČR · MS · '+season,'ČAST · อันดับคะแนนสะสม',stamp,url,base,rows)}

# Exact Scores24 -> Setka Cup participant IDs. Verified by matching full
# opponent and UTC kickoff on https://tabletennis.setkacup.com/api/Tournaments/en?date=2026-12-28
# Retain the canonical name as a second check against ID re-use. No fuzzy matches.
SC_ALIASES={
    'Nazar Danyliuk':(1298,'Nazarii Danyliuk'), # 01:30 Dmytro Zeniuk
    'Vasily Verbyany':(1284,'Vasyl Verbianyi'), # 02:30 Oleksandr Bondarchuk
    'Artem Derevinskii':(673,'Artem Derevіnskyi'), # 01:35 Mykhailo Skliar
    'Mykolay Treschetka':(1931,'Mykola Treshchetka'), # 05:25 Pavlo Chyzh
    'Andrey Troyan':(358,'Andrii Troian'), # 05:30 Yurii Volkov
    'Dmitriy Belanchik':(2016,'Dmytro Belanchyk'), # 06:25 Pavlo Chyzh
    'Vadim Smetenko':(477,'Vadym Smetenko'), # 06:30 Yaroslav Kovshun
    'Dmitro Kuzmenko':(1306,'Dmytro Kuzmenko'), # 07:00 Maksym Hubenko
    'Volodymir Maksuta':(132,'Volodymyr Maksiuta'), # 11:40 Andrii Derevianko
    'Vadim Komar':(2139,'Vadym Komar'), # 14:00 Serhii Ponomarenko
    'Anatolii Lievshin':(123,'Anatolii Levshyn'), # 14:00 Ivan Demianchuk
    'Viktor Sharpay':(2716,'Viktor Sharpai'), # 14:05 Vitalii Kaganovych
    'Dmytro Derevynskyi':(666,'Dmytro Derevinskyi'), # 14:25 Danylo Us
    'Jakub Dufek Jnr':(2829,'Jakub Jr Dufek'), # 15:00 Jan Blazek
}

# Shared full names and middle initials cannot be used as permanent aliases.
# These official match observations bind a ranking only to that exact game.
# Source: same tournament feed and UTC date as SC_ALIASES above.
SC_GAMES={
    ('2026-12-28T01:55:00.000Z','Oleksandr V Kovalchuk','Oleksandr Dukhovenko'):(301,'Oleksandr Kovalchuk'),
    ('2026-12-28T02:55:00.000Z','Oleksandr V Kovalchuk','Pavel Plakushchyi'):(301,'Oleksandr Kovalchuk'),
    ('2026-12-28T04:55:00.000Z','Oleksandr V Kovalchuk','Mykhailo Makienko'):(301,'Oleksandr Kovalchuk'),
    ('2026-12-28T15:00:00.000Z','Vitalii S Marushchak','Ivan Demianchuk'):(2170,'Vitalii S. Marushchak')
}

def setka(code):
    stamp=today()
    gender=1 if code=='MS' else 2
    raw=SC+f'?gender={gender}&date={stamp}&count=20'
    doc=json.loads(fetch(raw))
    players=[person for i in range(1,doc['totalPages']+1) for person in doc['players'][str(i)]]
    if (len(players)!=doc['totalPlayers'] or len({p['id'] for p in players})!=len(players) or
        any(p['gender'] is not (code=='MS') for p in players)):raise ValueError('Invalid Setka roster')
    ratings=[float(p['ratingSc']) for p in players]
    if any(a<b for a,b in zip(ratings,ratings[1:])):raise ValueError('Unordered SC rating')
    # Preserve original row numbers, skipping virtual participants without shifting others.
    rows=[[i,'setka-'+str(p['id']),p['firstName']+' '+p['lastName'],score]
          for i,(p,score) in enumerate(zip(players,ratings),1)
          if score>0 and p.get('totalMatches',0)>0 and 'VR_' not in p['lastName'] and p['firstName'] and p['lastName']]
    link='https://tabletennis.setkacup.com/en/rating?showGender='+str(gender)+'&date='+str(stamp)
    return {'SC'+code:book('series','Setka Cup · '+code,'Setka Cup · ลำดับในตารางเรตติ้ง SC',stamp,link,raw,rows)}

def refresh(read_committed):
    try:data=read_committed(FILE)
    except (FileNotFoundError,KeyError):data=None
    old=json.loads(gzip.decompress(data)) if data else {}
    now=str(today())
    if old.get('checked')==now:return {}
    docs=old.get('docs',{})
    history=old.get('worldHistory',{})
    for d in docs.values():
        if d['kind']=='world':
            history.setdefault(d['group'],{})[d['date']]=d
    tasks=[lambda:wtt('SEN'),lambda:wtt('YOU'),czech,czech_points,lambda:setka('MS'),lambda:setka('WS')]
    with ThreadPoolExecutor(3) as pool:
        for task in [pool.submit(f) for f in tasks]:
            try:
                for k,v in task.result().items():
                    prev=docs.get(k)
                    if prev and (v['date']<prev['date'] or len(v['rows'])<len(prev['rows'])*.8):
                        raise ValueError('Partial or older series')
                    docs[k]=v
            except Exception as e:print('::warning::Retained TT series ranking',type(e).__name__,str(e)[:72])
    if not docs:return {}
    return {FILE:gzip.compress(json.dumps(dict(checked=now,docs=docs,worldHistory=history),ensure_ascii=False,separators=(',',':')).encode(),mtime=0)}

def key(name):
    s=''.join(c for c in unicodedata.normalize('NFKD',name or '').casefold() if not unicodedata.combining(c))
    w=s.replace('ł','l').split()
    if len(w)<2 or any(len(v)<2 or re.search(r'[./_\d]',v) for v in w):return ''
    return ' '.join(sorted(w))

def pair_key(name):
    names=tuple(sorted(key(v.strip()) for v in re.split(r'[/&+]',name or '')))
    return names if len(names)==2 and all(names) and names[0]!=names[1] else None

def pairs(public):
    """Use an ITTF pair, never a combination of two singles rankings."""
    book=Path(public)/'center/data/world/TT.json.gz'
    tables={}
    if book.is_file():
        for group,editions in json.loads(gzip.decompress(book.read_bytes())).items():
            if not re.fullmatch(r'TT-(?:Youth-)?[MWX]D',group):continue
            day=max((d for d in editions if d<=str(today())),default=None)
            if not day:continue
            doc=editions[day]
            if doc.get('mode')!='official' or doc.get('date')!=day or doc.get('key')!=group:continue
            table=tables[group]={}
            for rank,pid,name,*_ in doc['rows']:
                token=pair_key(name)
                if not token or type(rank)!=int or rank<=0 or not str(pid).startswith('ittf-pair-'):continue
                v=[rank,'world',group,day,'ITTF / WTT','',None,None,pid,doc['source']]
                table[token]=v if token not in table else None
    def get(r,side):
        token=pair_key(r.get(side))
        title=r.get('league') or r.get('competition') or ''
        if not token or r.get('discipline') in ('teams','singles') or re.search(r'\b(?:teams?|singles|[MW]S)\b',title,re.I):return
        youth=bool(re.search(r'\b(?:youth|junior|u\d{2})\b',title,re.I))
        sexes={'MD':'men','WD':'women','XD':'mixed'}
        labels={d for d,g in sexes.items() if re.search(r'\b(?:'+d+'|'+g+r')\b',title,re.I)}
        gender=(r.get('gender') or '').casefold()
        choices=[]
        for d,g in sexes.items():
            if labels and d not in labels or gender in sexes.values() and gender!=g:continue
            group='TT-'+('Youth-' if youth else '')+d
            table=tables.get(group,{})
            if token in table:choices.append(table[token])
        if len(choices)==1:return choices[0]
    return get

def resolver(public,code):
    if code!='TT':return lambda r,side:None
    doubles=pairs(public)
    docs=json.loads(gzip.decompress((ROOT/FILE).read_bytes()))['docs'] if (ROOT/FILE).is_file() else {}
    byname={}
    bynative={}
    for k,d in docs.items():
        index=byname[k]={}
        for rank,pid,label,*_ in d['rows']:
            item=[rank,d['kind'],d['group'],d['date'],d['provider'],'',None,None,pid,d['source']]
            if k=='SCMS':bynative[pid,label]=item
            token=key(label)
            if token:index[token]=None if token in index else item
    aliases={}
    for variant,(pid,canonical) in SC_ALIASES.items():
        value=byname.get('SCMS',{}).get(key(canonical))
        if value and value[8]=='setka-'+str(pid):
            aliases[variant]=value
    def resolve(r,side):
        if pair_key(r.get(side)):return doubles(r,side)
        token=key(r.get(side))
        league=r.get('league') or r.get('competition') or ''
        if not r.get(side) or r.get('discipline') in ('teams','doubles') or re.search(r'\b(XD|MD|WD|doubles)\b',league,re.I):return
        gender=r.get('gender')
        if re.search(r'\b(WS|women)\b',league,re.I):gender='women'
        elif re.search(r'\b(MS|men)\b',league,re.I):gender='men'
        kinds=[]
        if league=='Setka Cup' and r.get('country')=='Ukraine':
            if gender!='women' and (r.get('matchProvider') or r.get('provider'))=='Scores24':
                observed=SC_GAMES.get((r.get('start'),r.get(side),r.get('b' if side=='a' else 'a')))
                if observed:return bynative.get(('setka-'+str(observed[0]),observed[1]))
                item=aliases.get(r.get(side))
                if item and not any(token in byname.get(k,{}) for k in ('SCMS','SCWS')):return item
            kinds.append('SC')
        if not token:return
        if league in ('Czech Liga Pro','TT Cup') and r.get('country')=='Czech Republic':kinds+=['CZ','CP']
        kinds.append('YOU' if re.search(r'\b(youth|junior|u19)\b',league,re.I) else 'SEN')
        for kind in kinds:
            choices=[index[token] for suffix,g in [('MS','men'),('WS','women')] if not gender or gender==g
                     for index in [byname.get(kind+suffix,{})] if token in index]
            if choices:return choices[0] if len(choices)==1 else None
    return resolve
