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

TENNIS='Rallybook Tennis · '
def current_issue(day,today):
    # Two weekly issue cycles allow for tournament breaks. No stale or
    # forward-dated observation may be promoted to a current position.
    try:
        stamp=datetime.fromisoformat(day).date()
        return stamp.isoformat()==day and 0<=(datetime.fromisoformat(today).date()-stamp).days<14
    except (TypeError,ValueError):
        return False

def local_tennis(today,best,profiles):
    """Rallybook biographies supply stable aliases only, never profile ranks
    or career highs. Only dated singles releases may supply current ranks.
    """
    for gender,group in [('men','TN-MS'),('women','TN-WS')]:
        day,provider,entries=best.get(gender,('','',[]))
        if not current_issue(day,today):continue
        names={};ranks={}
        for n,pid,label in entries:
            if not pid or not label or type(n)!=int or not 0<n<=10000:continue
            names.setdefault(pid,set()).add(label)
            put(ranks,pid,n)
        rows=[]
        for pid,n in ranks.items():
            bio=profiles.get(pid,{})
            if not n or bio.get('tour') not in (None,gender):continue
            if bio.get('tour')==gender and bio.get('name'):names[pid].add(bio['name'])
            for label in sorted(names[pid]):
                rows.append((n,pid,label))
        if rows:yield group,day,TENNIS+provider,rows

def editions(root,code,today,profiles=None,aliases=None):
    if code=='TN':
        best={};wta={}
        supplement=read(ARCHIVE/'TN.json.gz') if (ARCHIVE/'TN.json.gz').exists() else {}
        for folder in ('daily/rankings','tennis-net','official-ranking-history'):
            for path in sorted((root/folder).glob('????-??-??-*-singles.json.gz'),reverse=True):
                stamp,gender=path.name[:10],path.name[11:].split('-')[0]
                if gender not in ('men','women') or not current_issue(stamp,today) or stamp<=best.get(gender,('',))[0]:continue
                d=read(path)
                host=urlsplit(d.get('source','')).hostname
                provider={'www.tennisexplorer.com':'TennisExplorer','tennisexplorer.net':'TennisExplorer.net','api.wtatennis.com':'WTA'}.get(host)
                if not provider or d.get('date')!=stamp or d.get('discipline')!='singles' or gender!=d.get('gender'):continue
                if provider=='TennisExplorer':
                    if d.get('complete') is not True:continue
                elif not (d.get('positiveOnly') is True and d.get('complete') is False and d.get('provider')==('WTA Official' if provider=='WTA' else provider)):continue
                if provider=='TennisExplorer.net' and gender!='men':continue
                entries=[]
                for pid,r in d.get('players',{}).items():
                    if not pid.startswith(PREFIX) or not r.get('name') or provider=='WTA' and not (gender=='women' and r.get('officialId')):continue
                    entries.append((r.get('rank'),pid,r['name']))
                if provider=='WTA':
                    for _,pid,_ in entries:
                        put(wta,'wta-'+str(d['players'][pid]['officialId']),pid)
                supplement_doc=supplement.get(gender,{})
                if stamp==supplement_doc.get('date') and provider==('WTA' if gender=='women' else 'TennisExplorer.net'):
                    # The same official WTA ID or the exact TennisExplorer slug
                    # can have an existing player URL, which takes precedence.
                    for short,(rank,name,*_) in supplement_doc['players'].items():
                        if gender=='men' and not short.startswith(PREFIX):continue
                        if gender=='women' and not re.fullmatch(r'wta-\d+',short):continue
                        pid=wta.get(short,short)
                        # Conflicting same-issue observations exclude this ID
                        # in local_tennis; stable IDs may supply extra aliases.
                        if pid:entries.append((rank,pid,name))
                if entries:best[gender]=stamp,provider,entries
        # A fresh verified ranking can arrive before the corresponding bio file.
        # Never carry the older ranks into a newer edition. Reuse stable IDs only.
        for gender,provider in (('men','TennisExplorer.net'),('women','WTA')):
            doc=supplement.get(gender,{})
            stamp=doc.get('date','')
            if not current_issue(stamp,today) or stamp<=best.get(gender,('',))[0]:continue
            entries=[]
            for short,(rank,name,*_) in doc.get('players',{}).items():
                if gender=='men' and not short.startswith(PREFIX):continue
                if gender=='women' and not re.fullmatch(r'wta-\d+',short):continue
                if type(rank)==int and rank>0 and name:entries.append((rank,wta.get(short,short),name))
            if len(entries)>=750 and min(t[0] for t in entries)==1:best[gender]=stamp,provider,entries
        # Do not fall through to the multisport world table for tennis.
        if aliases is not None:aliases.update(wta)
        yield from local_tennis(today,best,profiles or {})
        return
    file=root/'center/data/world'/(code+'.json.gz')
    book=read(file) if file.exists() else {}
    if code=='BD' and (ARCHIVE/'BD.json.gz').exists():
        for group,editions in read(ARCHIVE/'BD.json.gz').items():
            for day,ed in editions.items():
                book.setdefault(group,{})[day]=ed
    for key,groups in book.items():
        stamp=max((s for s in groups if s<=today),default=None)
        if not stamp:continue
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
    native={};world={};games={};aliases={}
    bios=root/'ranking-bios.json.gz'
    profiles=read(bios) if code=='TN' and bios.is_file() else {}
    for category,stamp,provider,entries in editions(root,code,today,profiles,aliases):
        for n,pid,name in entries:
            if type(n)!=int or n<=0:continue
            val=[n,'world',category,stamp,provider,'','','',pid]
            put(native,pid,val)
            for alias in variants(name,code):
                put(world,alias,val)
                put(world,folded(alias),val)
    if code=='TN':
        for short,pid in aliases.items():
            if pid in native:put(native,short,native[pid])
        # An unranked namesake in Rallybook also makes a name-only join unsafe.
        for pid,p in profiles.items():
            if not pid.startswith(PREFIX) or pid in native:continue
            for alias in variants(p.get('name'),code):
                for k in (alias,folded(alias)):
                    if k in world:world[k]=None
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
                        mid=m.get('id');names=[m.get('a'),m.get('b')]
                        raw=m.get('orderedPlayerIds',m['playerIds'])
                        if not isinstance(raw,list) or any(not isinstance(k,str) or not re.fullmatch('[a-z0-9-]{1,100}',k) for k in raw):continue
                        ids=[PREFIX+k+'/' for k in raw]
                    else:continue
                    if not mid or len(ids)!=2 or not all(names) or ids[0]==ids[1]:continue
                    values=[native.get(k) for k in ids]
                    # Matching IDs with no position also block name fallback.
                    put(games,mid,[*names,*values])
    return {'code':code,'native':native,'world':world,'games':{k:v for k,v in games.items() if v}}

def resolve(r,side,pack):
    if r.get('sourceConflicts') or r.get('contestKind')=='team':return None
    i=0 if side in ('a',0) else 1
    name=r.get('ab'[i])
    tennis=pack.get('code')=='TN'
    if tennis:
        if r.get('draw') not in ('singles',None,'') or r.get('gender')=='mixed':return None
        if re.search(r'[/&+]',name or '') or re.search(r'\bdoubles\b',r.get('league') or '',re.I):return None
    def checked(value):
        gender=r.get('gender')
        if value and gender in ('men','women') and value[2][3] not in ('X',gender[0].upper()):return None
        return value
    item=pack['games'].get(r.get('id'))
    pid=r.get('ab'[i]+'Id')
    native=pack.get('native') if 'racket' not in pack else pack['racket']
    if item:
        value=checked(item[i+2]) if item[i]==name else None
        if tennis and value and pid and str(pid).startswith((PREFIX,'wta-')) and native.get(pid)!=value:return None
        return value
    if pid and native and pid in native:return checked(native[pid])
    if tennis and pid and str(pid).startswith((PREFIX,'wta-')):return None
    value=pack['world'].get(norm(name)) or pack['world'].get(folded(name))
    if not value and name and (len(name.split())>1 or '/' in name):
        compact=pack['world'].get(folded(name).replace(' ',''))
        if compact and compact[2].startswith('BD-'):value=compact
    return checked(value)


def refresh(read_committed):
    import runpy
    return runpy.run_path(str(HERE/'racket-feed.py'))['refresh'](read_committed)
