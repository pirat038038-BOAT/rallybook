"""Compact public athlete index, player bios, participation and game logs.
Rosters never imply appearances. Match keys scoped by sport.
"""
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, date
from functools import lru_cache
from pathlib import Path
from urllib.request import Request,urlopen
import gzip,json,re,time,unicodedata

ROOT=Path(__file__).resolve().parents[1]
DATA='data/athletes/'
LEAGUES={'FB':['soccer/'+s for s in ('eng.1','eng.w.1','esp.1','ita.1','ger.1','fra.1','usa.1')],
         'BB':['basketball/nba','basketball/wnba'],'BS':['baseball/mlb'],'IH':['hockey/nhl'],'AF':['football/nfl']}
PREFIX='https://site.api.espn.com/apis/site/v2/sports/'
CORE=('FB','BB','VB','BV','BS','IH','AF','TT')
EXTRA={"FS":"futsal","SN":"snooker","CH":"chess","MMA":"mma","BOX":"boxing","MT":"muaythai","HB":"handball","RG":"rugby","CR":"cricket"}
def pack(d):
    return gzip.compress(json.dumps(d,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode(),compresslevel=5,mtime=0)
def read(p):
    return json.loads(gzip.decompress(p.read_bytes()) if p.suffix=='.gz' else p.read_bytes())
def scalar(v):
    return ' '.join(str(v).split())[:180] if isinstance(v,(str,int,float)) else ''
def iso(v):
    try:
        d=date.fromisoformat(v[:10])
        if date(1900,1,1)<d<date.today():return d.isoformat()
    except (ValueError,TypeError):pass
    return ''
@lru_cache(maxsize=80000)
def norm(v):
    return ''.join(c for c in unicodedata.normalize('NFKD',v.casefold()) if c.isalnum())
def fetch(k):
    req=Request(PREFIX+k,headers={'User-Agent':'Rallybook/1.0 (public team information)'})
    with urlopen(req,timeout=10) as r:
        return json.loads(r.read(3000000))
def fetch_team(key):
    path,id=key.split('/teams/')
    try:
        v=fetch(key+'/roster')
        if str(v['team']['id'])!=id:return
        rows=[]
        for bag in v['athletes']:
            for p in bag.get('items',[bag]):
                name=scalar(p.get('displayName'))
                uid=scalar(p.get('id'))
                if not uid.isdigit() or not name:continue
                country=scalar(p.get('citizenship'))
                birthplace=scalar((p.get('birthPlace') or {}).get('country'))
                birthday=iso(p.get('dateOfBirth'))
                pos=scalar((p.get('position') or {}).get('abbreviation'))
                rows.append([uid,name,birthday,country,birthplace,pos,scalar(p.get('jersey'))])
        if len(rows)>=5:return [scalar(v['team']['displayName']),scalar(v.get('season',{}).get('year')),rows]
    except Exception:return
def fetch_league(s):
    try:
        doc=fetch(s+'/teams')
        return [s+'/teams/'+str(t['team']['id']) for t in doc['sports'][0]['leagues'][0]['teams'] if str(t['team']['id']).isdigit()]
    except Exception:return []
def collect(read_committed,all_teams=False):
    now=int(time.time())
    def get(f,default):
        try:return json.loads(gzip.decompress(read_committed(DATA+f+'.json.gz')))
        except (KeyError,FileNotFoundError,TypeError):return default
    st=get('rotation',{})
    if not all_teams and now<st.get('after',0):return {}
    changed={}
    leagues=[s for choices in LEAGUES.values() for s in choices]
    keys=st.get('teams') or []
    if not keys or all_teams or now>=st.get('calendar',0):
        fresh=[]
        with ThreadPoolExecutor(max_workers=3) as pool:
            for batch in pool.map(fetch_league,leagues):fresh.extend(batch)
        if fresh:
            keys=sorted(set(keys+fresh))
            st.update(calendar=now+604800,teams=keys)
    keys=[k for k in keys if k.partition('/teams/')[0] in leagues and k.partition('/teams/')[2].isdigit()]
    if not keys:return {}
    offset=st.get('start',0)%len(keys)
    todo=keys if all_teams else (keys+keys)[offset:offset+8]
    existing=get('rosters',{})
    successes=0
    with ThreadPoolExecutor(max_workers=3) as pool:
        for k,v in zip(todo,pool.map(fetch_team,todo)):
            if v:
                existing[k]=v
                successes+=1
    if successes and existing!=get('rosters',{}):changed[DATA+'rosters.json.gz']=pack(existing)
    st.update(after=now+6*3600,start=(offset+len(todo))%len(keys))
    changed[DATA+'rotation.json.gz']=pack(st)
    print('Athlete roster refresh',successes,'of',len(todo),'teams;',sum(len(v[2]) for v in existing.values()),'roster records')
    return changed
def refresh(read_committed):
    updates={}
    for job in (collect,handball_bios,chess_bios):
        try:updates.update(job(read_committed))
        except Exception as exc:print('Athlete data retained',job.__name__,type(exc).__name__)
    return updates


# A compact event is [date, category index, A, B, score, winner, game id, ...].
# Team logs reference a single event by ordinal; individual events use player
# indexes for A and B. Names alone do not join team entries across clubs.
INDIVIDUAL={'CH','TN','BD','MMA','SN','BOX','MT'}
STATS={'FB':'goals assists yellow red in out','BB':'points assists rebounds minutes',
       'VB':'points sets','AF':'passingYards rushingYards receivingYards','BS':'hits homeRuns RBIs',
       'IH':'goals assists shots hits','CR':'runs balls fours sixes wickets ballsBowled runsConceded catches',
       'TT':'gamesWon','BV':'setsWon','CH':'Elo'}
ALIASES={'Man United':'Manchester United','Man City':'Manchester City','Coventry':'Coventry City',
         'Leeds':'Leeds United','Brighton':'Brighton & Hove Albion','Newcastle':'Newcastle United',
         'Bournemouth':'AFC Bournemouth',"Nott'm Forest":'Nottingham Forest','Tottenham':'Tottenham Hotspur',
         'West Ham':'West Ham United','Ipswich':'Ipswich Town','Hull':'Hull City'}
def num(v):
    if type(v) in (int,float):return v
    if isinstance(v,str) and re.fullmatch(r'\d{1,5}(?:\.\d{1,3})?',v):return float(v) if '.' in v else int(v)
def scored(a,b):
    return 'a' if a>b else 'b' if a<b else 'draw'
def starter(p):
    if p.get('dnp'):return 'd'
    if p.get('starter'):return 's'
    if (p.get('appeared') or p.get('subIn') or p.get('in') is not None or
        p.get('dnp') is False or any(p.get('rotation') or []) or num(p.get('minutes')) or num(p.get('points'))):return 'p'
    return 'b' if p.get('starter') is False else 'r'
def numbers(code,p,d,i,stats):
    if code=='FB' and isinstance(d.get('events'),list):
        side=[e for e in d['events'] if e.get('side')==i]
        goals=[e for e in side if e.get('type') in ('goal','own','penalty')]
        full=len(goals)==(d.get('et') or d['ft'])[i]
        mine=[e for e in side if e.get('name')==p['name']]
        data=dict(goals=sum(e.get('type') in ('goal','penalty') for e in mine),
                  assists=sum(e.get('type')=='goal' and e.get('other')==p['name'] for e in goals),
                  yellow=sum(e.get('type')=='yellow' for e in mine),red=sum(e.get('type')=='red' for e in mine))
        p={**p,**{k:v for k,v in data.items() if v or (full and k=='goals')}}
    elif code=='VB' and p.get('rotation'):p={**p,'sets':sum(bool(x) for x in p['rotation'])}
    v=[num(p.get(k)) for k in stats]
    while v and v[-1] is None:v.pop()
    return v
def cat_idx(cats,*parts):
    return cats.setdefault(parts,len(cats))
def profile(name,team='',uid=''):
    return dict(n=name,t=team,k=uid,x=[])
def add_info(person,**info):
    person.update({k:v for k,v in info.items() if v and not person.get(k)})
def team_data(code,public,stats,people,games,cats):
    dest=public/'center/data'
    lookup=defaultdict(list)
    ids={}
    if code in LEAGUES:
        for key,(club,season,rows) in read(ROOT/DATA/'rosters.json.gz').items():
            if key.partition('/teams/')[0] not in LEAGUES[code]:continue
            for uid,name,dob,nationality,place,pos,no in rows:
                k=(norm(name),norm(club))
                item=profile(name,club,uid)
                add_info(item,p=pos,j=no,d=dob,c=nationality,b=place,bio=key,roster=season)
                uidkey=(uid,club)
                if uidkey not in people:
                    people[uidkey]=item
                    lookup[k].append(item)
                    ids[(uid,norm(club))]=item
    def get(name,team,uid='',pos='',no=''):
        club=norm(ALIASES.get(team,team) if code=='FB' else team)
        candidates=lookup.get((norm(name),club),[])
        rec=ids.get((uid,club)) if uid and code in ('IH','BS','AF') else None
        if not rec and len(candidates)==1 and (not uid or candidates[0]['k']==uid):rec=candidates[0]
        if not rec:
            key=(uid or name,team,'line')
            if key not in people:people[key]=profile(name,team,uid)
            rec=people[key]
        if rec['t']!=team:rec['teamAlias']=team
        if rec['n']!=name:rec['alias']=name
        add_info(rec,p=pos,j=no)
        return rec
    cat=read(dest/'catalog'/(code+'.json.gz'))
    for key,l in cat['leagues'].items():
        for year,edition in l['seasons'].items():
            if not (edition.get('rosters') or edition.get('registered')):continue
            label=edition.get('label') or year
            shard=edition.get('pack') or l.get('pack')
            if shard:
                ctx=read(dest/'pack'/(shard+'.json.gz'))[key+'/'+year]
                detail=ctx['details']
                fixture=ctx['league']
            else:
                detail=read(dest/'details'/key/(year+'.json.gz'))
                fixture=read(dest/'league'/key/(year+'.json.gz'))
            for club,info in (fixture.get('clubs') or {}).items():
                for r in info.get('roster') or []:
                    if not isinstance(r,dict) or not r.get('name'):continue
                    rec=get(r['name'],club,scalar(r.get('id')),r.get('position'),r.get('number'))
                    add_info(rec,roster=info.get('rosterSeason') or label,fed=r.get('country'))
            for d in detail['games'].values():
                ft=d.get('ft')
                if not any(d.get('lineups') or []) or not ft or len(ft)!=2 or not all(num(v)!=None for v in ft):continue
                if not all(d.get(k) for k in ('date','id','home','away')):continue
                idx=len(games)
                ci=cat_idx(cats,l['name'],label,d.get('provider') or 'Rallybook','')
                games.append([d['date'],ci,d['home'],d['away'],' – '.join(map(str,ft)),scored(*map(num,ft)),d['id']])
                seen=set()
                for i,squad in enumerate(d['lineups'][:2]):
                    team=[d['home'],d['away']][i]
                    for p in squad or []:
                        if not p.get('name'):continue
                        rec=get(p['name'],team,scalar(p.get('id')),p.get('pos') or p.get('position'),p.get('number'))
                        if id(rec) in seen:continue
                        seen.add(id(rec))
                        role=starter(p)
                        rec['x'].append([idx,i,role,*numbers(code,p,d,i,stats)] if role in ('s','p') else [idx,i,role])
def squads(code,doc,stats,people,games,cats):
    def get(name,team):
        key=(name,team)
        if key not in people:people[key]=profile(name,team)
        return people[key]
    pages=read(ROOT/DATA/'handball.json.gz')['pages'] if code=='HB' else {}
    for row in doc.get('rosters',[]):
        for name in row['players']:
            r=get(name,row['team'])
            birthday=pages.get(row.get('source'),{}).get(norm(name))
            if birthday:add_info(r,d=birthday,wiki=row['source'])
            r.setdefault('entries',[]).append([row.get('season'),row['competition'],row.get('provider')])
    for d in doc['matches']:
        if d['status']!='completed' or not d.get('lineups'):continue
        idx=len(games)
        ci=cat_idx(cats,d['competition'],d.get('season') or d['date'][:4],d['provider'],'')
        games.append([d['date'],ci,d['a'],d['b'],' – '.join(map(str,d.get('score') or [])),d.get('winner'),d['id']])
        for i,team in enumerate((d['a'],d['b'])):
            lineup=d['lineups'][i] or []
            bench=(d.get('substitutes') or [[],[]])[i] or []
            individual={p['name']:p for p in (d.get('playerStats') or [[],[]])[i]}
            starters=(d.get('lineupStarters') or [len(lineup)]*2)[i]
            for index,name in enumerate(dict.fromkeys(lineup+bench)):
                role='s' if index<starters else 'b'
                if code=='CR':role='p'
                if code=='RG' and index>=starters:role='r'
                get(name,team)['x'].append([idx,i,role,*numbers(code,individual.get(name,{}),d,i,stats)])


def individual(code,doc,tour,edition_list,people,games,cats):
    native={m['id']:m for m in doc.get('matches',[])}
    ref={}
    groups=defaultdict(set)
    for m in native.values():
        for k in 'ab':
            uid=scalar(m.get(k+'Id'))
            if uid and m.get(k):groups[m[k]].add(uid)
    def key(name,uid):
        if uid:return ('id',uid)
        if len(groups.get(name,[]))==1:return ('id',next(iter(groups[name])))
        return ('name',name)
    def participant(name,uid,native_country):
        k=key(name,uid)
        if k not in ref:
            ref[k]=len(people)
            people[k]=dict(n=name,k=k[1] if k[0]=='id' else '',count=0)
        person=people[k]
        if person['n']!=name:person['alias']=name
        if native_country:add_info(person,fed=native_country)
        return ref[k]
    parts=defaultdict(dict)
    for m in edition_list:
        for chunk in m['parts']:parts[chunk][m['id']]=m
    for chunk,eds in sorted(parts.items()):
        packet=read(tour/(chunk+'.json.gz'))
        for uid,m in eds.items():
            for d in packet[uid]:
                if d['status']!='completed' or d.get('winner') not in ('a','b','draw') or d['a']==d['b']:continue
                origin=native.get(d['id'],{})
                def player_id(s):return scalar(origin.get(s+'Id') or d.get(s+'Id'))
                pair=[participant(d[s],player_id(s),scalar(origin.get(s+'Country'))) for s in 'ab']
                if pair[0]==pair[1]:continue
                for s in 'ab':people[key(d[s],player_id(s))]['count']+=1
                ci=cat_idx(cats,m['league'],m['season'],d.get('matchProvider') or d.get('provider') or 'Rallybook',uid)
                row=[d['date'],ci,*pair,d.get('score') or d.get('stage') or '',d.get('winner')]
                if code=='CH':
                    elo=d.get('elo') or (origin.get('stats') or {}).get('Elo')
                    if isinstance(elo,list) and len(elo)==2:row.extend([None,*elo])
                games.append(row)
    if code=='CH':
        fide=read(ROOT/DATA/'chess.json.gz')['fide']
        for r in people.values():
            if r['k'] in fide:
                fed,year=fide[r['k']]
                add_info(r,fed=fed,born=year,bio='fide')
    if code=='TN':
        # A display name is eligible only when unique in the tennis catalogue.
        path=ROOT/'data/profile-catalog.json'
        if path.is_file():
            bio=defaultdict(list)
            for r in read(path)['players'].values():
                if r.get('name'):bio[r['name']].append(r)
            for r in people.values():
                choices=bio.get(r['n'],[])
                if len(choices)==1 and len(r['n'])>=6 and not r['n'].endswith('.'):
                    b=choices[0]
                    add_info(r,d=iso(b.get('birthDate')),fed=b.get('country'),bio='tennis')
def stage(public):
    dest=public/'center/data/athletes'
    dest.mkdir(parents=True,exist_ok=True)
    tour=public/'center/data/tour'
    editions=read(tour/'seasons.json.gz')
    report={}
    for code in (*CORE,*EXTRA,'TN','BD'):
        people={};games=[];cats={}
        stats=STATS.get(code,'').split()
        if code in CORE:team_data(code,public,stats,people,games,cats)
        else:
            doc=read(public/'center-feeds'/('EX-'+EXTRA[code]+'.json.gz')) if code in EXTRA else {}
            if code in INDIVIDUAL:
                individual(code,doc,tour,[m for m in editions['seasons'] if m['code']==code],people,games,cats)
            else:squads(code,doc,stats,people,games,cats)
        rows=list(people.values())
        for r in rows:
            if 'x' in r:r['count']=sum(x[2] in ('s','p') for x in r['x'])
        body=pack(dict(built=editions.get('built'),code=code,individual=code in INDIVIDUAL,
                       stats=stats,people=rows,games=games,categories=list(cats)))
        report[code]=dict(people=len(rows),games=len(games),born=sum(bool(r.get('d')) for r in rows),
                          citizenship=sum(bool(r.get('c')) for r in rows),appearances=sum(r['count'] for r in rows),bytes=len(body))
        print('Athletes',code,report[code],flush=True)
        if len(body)>24_000_000:raise ValueError('Athlete packet exceeds asset limit')
        (dest/(code+'.json.gz')).write_bytes(body)
    return report


def handball_bios(read_committed,bootstrap=False):
    import html
    now=int(time.time())
    key=DATA+'handball.json.gz'
    try:old=json.loads(gzip.decompress(read_committed(key)))
    except (KeyError,TypeError,FileNotFoundError):old={}
    if now<old.get('next',0) and not bootstrap:return {}
    src='dist/center-feeds/EX-handball.json.gz'
    squads=json.loads(gzip.decompress(read_committed(src)))['rosters']
    sources=list(dict.fromkeys(s['source'] for s in squads if re.fullmatch(r'https://en\.wikipedia\.org/wiki/[a-zA-Z0-9_%().-]+',s['source'])))
    if not sources:return {}
    start=old.get('start',0)%len(sources)
    links=sources if bootstrap else [sources[start]]
    for link in links:
        try:
            req=Request(link,headers={'User-Agent':'Rallybook/1.0 (sports data; non-commercial reference)'})
            with urlopen(req, timeout=12) as response:page=response.read(5_000_000).decode('utf-8')
            matches=defaultdict(set)
            for tr in re.findall(r'<tr\b[^>]*>(.*?)</tr>',page,re.S|re.I):
                dob=re.search(r'class="bday">(\d{4}-\d\d-\d\d)<',tr)
                if not dob or not iso(dob[1]):continue
                for cell in re.findall(r'<td\b[^>]*>(.*?)</td>',tr[:dob.start()],re.S):
                    matches[norm(html.unescape(re.sub('<[^>]+>','',cell)))].add(dob[1])
            valid={norm(n) for s in squads if s['source']==link for n in s['players']}
            rows={n:next(iter(v)) for n,v in matches.items() if len(n)>4 and n in valid and len(v)==1}
            if rows:old.setdefault('pages',{})[link]=rows
            time.sleep(.25)
        except (OSError,UnicodeError):pass
    old.update(next=now+86400,start=(start+len(links))%len(sources))
    return {key:pack(old)}


def chess_bios(read_committed):
    import zipfile,io
    key=DATA+'chess.json.gz'
    month=datetime.now(timezone.utc).strftime('%Y-%m')
    try:old=json.loads(gzip.decompress(read_committed(key)))
    except (KeyError,FileNotFoundError,TypeError):old={}
    if old.get('month')==month:return {}
    games=json.loads(gzip.decompress(read_committed('dist/center-feeds/EX-chess.json.gz')))['matches']
    targets={str(m.get(k,'')).removeprefix('fide-') for m in games for k in ('aId','bId') if str(m.get(k,'')).startswith('fide-')}
    with urlopen('https://ratings.fide.com/download/standard_rating_list.zip',timeout=30) as res:
        body=res.read(20_000_000)
    found={}
    with zipfile.ZipFile(io.BytesIO(body)) as z:
        if len(z.infolist())!=1 or z.infolist()[0].file_size>190_000_000:return {}
        with z.open(z.namelist()[0]) as f:
            header=f.readline()
            fed=header.index(b'Fed ')
            year=header.index(b'B-day')
            for line in f:
                id=line[:15].strip().decode('ascii','ignore')
                if id not in targets:continue
                c=line[fed:fed+3].decode('ascii','ignore').strip()
                y=line[year:year+4].decode('ascii','ignore')
                if c.isalpha() and len(c)==3:found['fide-'+id]=[c,y if y.isdigit() and '1900'<=y<=month[:4] else '']
    if len(found)<len(old.get('fide',{}))*.8 or not found:return {}
    return {key:pack(dict(month=month,fide=found))}
