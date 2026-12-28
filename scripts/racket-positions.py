"""Latest dated singles ranking by stable player key or unique full name.
Never apply individual doubles ranks to the entire pair.
"""
from pathlib import Path
from datetime import datetime,timezone,timedelta
import json,gzip,re,unicodedata
from urllib.parse import urlsplit

HERE=Path(__file__).resolve().parent
ARCHIVE=HERE.parent/'data/racket-ranks'
PREFIX='https://www.tennisexplorer.com/player/'
def norm(s):
    return ' '.join(unicodedata.normalize('NFKC',str(s or '')).lower().split())
def read(path):
    return json.loads(gzip.decompress(path.read_bytes()))
def put(d,k,value):
    if k:d[k]=value if k not in d or d[k]==value else None
def editions(root,code,today):
    if code=='TN':
        best={};wta={}
        supplement=read(ARCHIVE/'TN.json.gz') if (ARCHIVE/'TN.json.gz').exists() else {}
        for folder in ('daily/rankings','tennis-net','official-ranking-history'):
            for path in sorted((root/folder).glob('????-??-??-*-singles.json.gz'),reverse=True):
                stamp,gender=path.name[:10],path.name[11:].split('-')[0]
                if gender not in ('men','women') or stamp>today or stamp<=best.get(gender,('',))[0]:continue
                d=read(path)
                host=urlsplit(d.get('source','')).hostname
                provider={'www.tennisexplorer.com':'TennisExplorer','tennisexplorer.net':'TennisExplorer.net','api.wtatennis.com':'WTA'}.get(host)
                if not provider or d.get('date')!=stamp or d.get('discipline')!='singles' or gender!=d.get('gender'):continue
                entries=[]
                for pid,r in d.get('players',{}).items():
                    if not pid.startswith(PREFIX) or not r.get('name') or provider=='WTA' and not (gender=='women' and r.get('officialId')):continue
                    entries.append((r.get('rank'),pid,r['name']))
                if provider=='WTA':
                    wta={'wta-'+str(r['officialId']):pid for pid,r in d['players'].items() if r.get('officialId')}
                supplement_doc=supplement.get(gender,{})
                if stamp==supplement_doc.get('date') and provider==('WTA' if gender=='women' else 'TennisExplorer.net'):
                    # The same official WTA ID or the exact TennisExplorer slug
                    # can have an existing player URL, which takes precedence.
                    canonical={'wta-'+str(r['officialId']):pid for pid,r in d['players'].items() if r.get('officialId')}
                    known={k:n for n,k,_ in entries}
                    for short,(rank,name,*_) in supplement_doc['players'].items():
                        pid=canonical.get(short,short)
                        if pid in known and known[pid]!=rank:continue
                        if pid not in known or provider=='TennisExplorer.net':
                            entries.append((rank,pid,name))
                if entries:best[gender]=stamp,provider,entries
        # A fresh verified ranking can arrive before the corresponding bio file.
        # Never carry the older ranks into a newer edition. Reuse stable IDs only.
        for gender,provider in (('men','TennisExplorer.net'),('women','WTA')):
            doc=supplement.get(gender,{})
            stamp=doc.get('date','')
            if not best.get(gender,('',))[0]<stamp<=today:continue
            entries=[]
            for short,(rank,name,*_) in doc.get('players',{}).items():
                if gender=='men' and not short.startswith(PREFIX):continue
                if gender=='women' and not re.fullmatch(r'wta-\d+',short):continue
                if type(rank)==int and rank>0 and name:entries.append((rank,wta.get(short,short),name))
            if len(entries)>=750 and min(t[0] for t in entries)==1:best[gender]=stamp,provider,entries
        for gender,(stamp,provider,entries) in best.items():
            yield 'TN-'+('MS' if gender=='men' else 'WS'),stamp,provider,entries
    file=root/'center/data/world'/(code+'.json.gz')
    book=read(file) if file.exists() else {}
    if code=='BD' and (ARCHIVE/'BD.json.gz').exists():
        for group,editions in read(ARCHIVE/'BD.json.gz').items():
            for day,ed in editions.items():
                book.setdefault(group,{})[day]=ed
    for key,groups in book.items():
        stamp=max((s for s in groups if s<=today),default=None)
        if not stamp or (code=='TN' and (key not in ('TN-MS','TN-WS') or ('men' if key=='TN-MS' else 'women') in best)):continue
        source=groups[stamp]
        provider='BWF · Wikipedia' if code=='BD' and source['mode'] in ('archive','wiki') else 'BWF' if code=='BD' and source['mode']=='official' else urlsplit(source['source']).hostname
        yield key,stamp,provider,[r[:3] for r in source['rows']]

def variants(text,code):
    # Preserve all name components. No initials, edit-distance or surname-only matches.
    parts=norm(text).split(' / ')
    if len(parts)>2:return
    if any(len(x.split())<2 or re.search(r'\b\w\.?(?:\s|$)',x) for x in parts):return
    yield ' / '.join(parts)
    if len(parts)==2:
        yield ' / '.join(reversed(parts))
        return
    tokens=parts[0].split()
    if code=='TN':
        for i in range(1,len(tokens)):
            yield ' '.join(tokens[i:]+tokens[:i])

def folded(name):
    return ' '.join(''.join(c for c in unicodedata.normalize('NFD',norm(name)) if not unicodedata.combining(c)).replace('-',' ').split())

def build(public,code):
    root=Path(public)
    today=datetime.now(timezone(timedelta(hours=7))).date().isoformat()
    native={};world={};games={}
    for category,stamp,provider,entries in editions(root,code,today):
        for n,pid,name in entries:
            if type(n)!=int or n<=0:continue
            val=[n,'world',category,stamp,provider,'','','',pid]
            put(native,pid,val)
            for alias in variants(name,code):
                put(world,alias,val)
                put(world,folded(alias),val)
    native={k:v for k,v in native.items() if v}
    world={k:v for k,v in world.items() if v}
    # For BWF preserve the boundary between the two complete player names.
    # Name spacing can differ, especially for Chinese and Korean participants.
    if code=='BD':
        short={}
        for name,v in world.items():
            tokens=name.split(' / ')
            if len(tokens)==2:
                put(short,'/'.join(tokens),v)
            if all(len(t.split())>=2 for t in tokens):
                put(short,'/'.join(t.replace(' ','') for t in tokens),v)
        for k,v in short.items():
            if v:put(world,k,v)
        world={k:v for k,v in world.items() if v}
    if code=='TN':
        date=datetime.fromisoformat(today).date()
        start,end=(date-timedelta(days=16)).isoformat(),(date+timedelta(days=120)).isoformat()
        for folder in ('tennis-net','daily/dates'):
            for path in (root/folder).glob('????-??-??.json.gz'):
                if not start<=path.name[:10]<=end:continue
                doc=read(path)
                for m in doc.get('matches',[]):
                    if isinstance(m,list):
                        if len(m)<11 or m[10]!='singles':continue
                        if not isinstance(doc.get('players'),dict):continue
                        duo=[doc['players'].get(i) for i in m[3:5]]
                        if not all(isinstance(r,dict) for r in duo):continue
                        mid=m[0];names=[r.get('name') for r in duo];ids=[r.get('url') for r in duo]
                    elif isinstance(m,dict):
                        if m.get('draw')!='singles' or m.get('sourceConflicts') or not m.get('playerIds'):continue
                        mid=m.get('id');names=[m.get('a'),m.get('b')];ids=[PREFIX+str(pid)+'/' for pid in m['playerIds']]
                    else:continue
                    if not mid or len(ids)!=2 or not all(names) or ids[0]==ids[1]:continue
                    values=[native.get(k) for k in ids]
                    if any(values):put(games,mid,[*names,*values])
    return {'native':native,'world':world,'games':{k:v for k,v in games.items() if v}}

def resolve(r,side,pack):
    if r.get('sourceConflicts') or r.get('contestKind')=='team':return None
    i=0 if side in ('a',0) else 1
    name=r.get('ab'[i])
    item=pack['games'].get(r.get('id'))
    if item:return item[i+2] if item[i]==name else None
    pid=r.get('ab'[i]+'Id')
    native=pack.get('native') if 'racket' not in pack else pack['racket']
    if pid and native and pid in native:return native[pid]
    value=pack['world'].get(norm(name)) or pack['world'].get(folded(name))
    if not value and name and (len(name.split())>1 or '/' in name):
        compact=pack['world'].get(folded(name).replace(' ',''))
        if compact and compact[2].startswith('BD-'):value=compact
    if value and r.get('gender') in ('men','women') and value[2][3] not in ('X',r['gender'][0].upper()):return None
    return value


def refresh(read_committed):
    import runpy
    return runpy.run_path(str(HERE/'racket-feed.py'))['refresh'](read_committed)
