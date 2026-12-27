"""Join retained snapshots and free provider updates using the Sports Center schema.
Only the deployment copy is written. Missing scores, odds and sides stay unknown.
"""
import datetime as dt
from collections import defaultdict, Counter
from pathlib import Path
import hashlib, json, gzip, re, runpy, unicodedata
from zoneinfo import ZoneInfo

TZ = ZoneInfo('Asia/Bangkok')
SPORTS = {'BV':'beachvolleyball','BS':'baseball','IH':'hockey','AF':'americanfootball','TT':'tabletennis'}
ROOT = Path(__file__).resolve().parents[1]
LABELS = runpy.run_path(str(ROOT/'scripts/center-canonical.py'))['LABELS']
LABELS.update({'USA / Canada':'สหรัฐฯ / แคนาดา','Unknown':'ไม่ระบุประเทศ','World':'นานาชาติ',
               'Dominican Republic':'สาธารณรัฐโดมินิกัน','Europe':'ยุโรป','Puerto Rico':'เปอร์โตริโก'})
MAJOR = {'IH':('NHL','USA / Canada'),'BS':('MLB','USA / Canada'),'AF':('NFL','USA')}
TITLES = {'MLB':'MLB','MAJOR LEAGUE BASEBALL':'MLB','NHL':'NHL','NATIONAL HOCKEY LEAGUE':'NHL',
          'NATIONAL FOOTBALL LEAGUE':'NFL','NFL':'NFL'}
ORIGIN = {'USA / Canada':'North America','USA':'North America','Canada':'North America',
          'Dominican Republic':'North America','Puerto Rico':'North America','Cuba':'North America',
          'Venezuela':'South America','Mexico':'North America','Australia':'Oceania','Brazil':'South America','Argentina':'South America',
          'Japan':'Asia','Thailand':'Asia','China':'Asia','Taiwan':'Asia','South Korea':'Asia',
          'World':'World','International':'World','Russia':'Europe / Asia'}
ORIGIN.update(dict.fromkeys('Germany Poland Italy Czechia Ukraine Austria Spain Sweden Belgium Norway France Finland Switzerland Europe'.split(),'Europe'))
ORIGIN.update({'Czech Republic':'Europe','United Kingdom':'Europe'})
ALIASES = {'United States':'USA','United States of America':'USA','International':'World','Czechia':'Czech Republic'}
def read(path):
    with gzip.open(path,'rt',encoding='utf-8') as fp:
        return json.load(fp)

def text(v):
    return ' '.join(v.split())[:220] if isinstance(v,str) else ''

def norm(v):
    return re.sub(r'[^\w]+','',unicodedata.normalize('NFKD',v).casefold())

def digest(v,size=14):
    return hashlib.sha256(v.encode()).hexdigest()[:size].upper()

def stamp(v):
    try:
        t=dt.datetime.fromisoformat(v.replace('Z','+00:00'))
        return t.astimezone(dt.timezone.utc) if t.tzinfo else None
    except (ValueError,AttributeError,TypeError,OverflowError):
        return None

def iso(t):
    return t.isoformat(timespec='milliseconds').replace('+00:00','Z') if t else None

def pair(v):
    if isinstance(v,(list,tuple)) and len(v)==2 and all(re.fullmatch(r'\d{1,3}',str(i)) for i in v):
        return list(map(int,v))

def score(s,r,final):
    v=pair(r.get('score'))
    if not v or r.get('conflict') or r.get('sourceConflicts'):return
    hi,lo=max(v),min(v)
    if s=='BV' and (hi>2 or final and (hi!=2 or lo==2)):return
    if s=='TT' and (hi>7 or final and (hi==lo or hi<2)):return
    if s in ('IH','BS','AF') and hi>({'AF':199,'IH':50,'BS':99}[s]):return
    return v

# World and continental championships keep a single cross-season identity.
# City-specific Beach Pro Tour events are catalogued under their host.
HOSTS={'Alanya':'Turkey','Xiamen':'China','Saquarema':'Brazil','Shangluo':'China',
       'Tlaxcala':'Mexico','Ostrava':'Czech Republic','Bhubaneswar':'India','Brasilia':'Brazil',
       'João Pessoa':'Brazil','Montréal':'Canada','Gstaad':'Switzerland','Itapema':'Brazil',
       'Nayarit':'Mexico','Nuvali':'Philippines','Rio de Janeiro':'Brazil','Hamburg':'Germany'}
ORIGIN.update({'India':'Asia','Turkey':'Europe / Asia','Philippines':'Asia','Asia':'Asia'})
LABELS.update({'Asia':'เอเชีย','India':'อินเดีย','Philippines':'ฟิลิปปินส์'})

def league(s,r):
    name=text(r.get('competition'))
    nation=text(r.get('country')) or 'Unknown'
    if s=='BV':
        nation=next((v for k,v in HOSTS.items() if k in name),nation)
        if 'Olympic' in name or 'World Champ' in name:nation='World'
        if name.startswith('AVC '):nation='Asia'
    nation=ALIASES.get(nation,nation)
    gender={'men':'Men','male':'Men','women':'Women','female':'Women','mixed':'Mixed','m':'Men','w':'Women'}.get(text(r.get('gender')).lower(),'Unknown')
    if s in MAJOR and TITLES.get(name.upper())==MAJOR[s][0]:
        name,nation=MAJOR[s]
        gender='Men'
        code=s+name
    else:
        if re.search(r'\bwomen\b',name,re.I):gender='Women'
        if re.search(r'\bmixed\b',name,re.I):gender='Mixed'
        code=s+digest('|'.join((nation,gender,norm(name))),9)
    cup=bool(re.search(r'world cup|championship|premier12|tournament|grand slam|finals|olympic|open\b',name,re.I))
    if s=='BS' and name in ('World Baseball Classic','World Baseball Classic Qualifiers','Caribbean Series'):cup=True
    if s=='TT' and 'Pokal' in name:cup=True
    kind='Tournament' if cup or s=='BV' else 'League'
    if s=='TT' and not re.search(r'league|liga|series|setka cup|tt cup',name,re.I):kind='Tournament'
    return dict(id=code,name=name,country=nation,continent=ORIGIN.get(nation,'Unknown'),gender=gender,
                kind=kind,level='1' if s in MAJOR and name==MAJOR[s][0] else '-',sport=s,code=code,
                partial=True,primary=True)

def normalize(s,r,now):
    native=text(r.get('id'))
    a,b=(text(r.get(k)) for k in ('a','b'))
    utc=stamp(r.get('start'))
    checked=stamp(r.get('checkedAt'))
    if not native or not a or not b or a==b or not text(r.get('competition')) or not text(r.get('provider')):return
    if any(x in ('TBD','TBD TBD','TBA','-','Unknown','__proto__','constructor','prototype') for x in (a,b)):return
    date=r.get('date')
    if not isinstance(date,str) or not re.fullmatch(r'(?:19|20)\d\d-\d\d-\d\d',date):return
    if not utc or utc.astimezone(TZ).date().isoformat()!=date:return
    info=league(s,r)
    code=info['code']
    start=int(date[:4])
    if s=='IH':start-=int(date[5:7]<'07')
    if s=='AF':start-=int(date[5:7]<'03')
    y=str(r.get('season',''))[:4]
    if not re.fullmatch(r'(?:19|20)\d\d',y) or abs(int(y)-start)>1:y=str(start)
    status=r.get('status','unconfirmed')
    if status not in ('live','scheduled','completed','cancelled','postponed'):status='unconfirmed'
    if r.get('conflict') or r.get('sourceConflicts') or r.get('timeValid') is False:status='unconfirmed'
    ft=live=None
    if status=='completed':
        if checked and utc<=min(now,checked):ft=score(s,r,True)
        if ft is None:status='unconfirmed'
    if status=='live':
        if checked and utc<=now and dt.timedelta(0)<=now-checked<dt.timedelta(hours=2):live=score(s,r,False)
        if live is None:status='unconfirmed'
    if status=='scheduled' and utc<now-dt.timedelta(hours=8):status='unconfirmed'
    key=code+'/'+y+'/'+digest(native)
    g=dict(id=key,nativeId=native,home=a,away=b,date=date,utc=iso(utc),sport=s,season=y,code=code,
           provider=text(r.get('provider')),sourceStatus=status,checkedAt=iso(checked),ft=ft,live=live)
    if r.get('neutral') is True:g['neutral']=True
    elif r.get('homeAwayVerified') is True or (r.get('matchMetadata') or {}).get('homeAwayVerified') is True:g['neutral']=False
    else:g['unverifiedSides']=True
    if r.get('knockout'):g['knockout']=True
    if text(r.get('referee') or r.get('ref')):g['ref']=text(r.get('referee') or r.get('ref'))
    for k in ('stage','group','clock','round'):
        if text(r.get(k)):g[k]=text(r[k])
    if g.get('round') and s=='AF':
        g['stage']=' · '.join(filter(None,(g.get('stage'),g['round'])))
    ps=r.get('periods') or []
    raw=r.get('periodScores') or []
    if not ps and len(raw)==2 and all(isinstance(x,list) for x in raw):ps=list(zip(*raw))
    if ps and len(ps)<=40 and all(pair(p) for p in ps) and (ft or live):
        ps=[pair(p) for p in ps]
        totals=[sum(int(p[i]>p[1-i]) if s in ('TT','BV') else p[i] for p in ps) for i in [0,1]]
        if totals==(ft or live) or live:g['periods']=ps
    for k in ('stadium','referee','city','venueAddress','country'):
        if text(r.get(k)):g[k]=text(r[k])
    for k in ('attendance','capacity'):
        if isinstance(r.get(k),int) and r[k]>0:g[k]=r[k]
    return info,g

def ranks(games):
    # Only earlier Bangkok dates count. Never feed the current outcome back into a pregame rank.
    from itertools import groupby
    table=defaultdict(lambda:[0,0,0,0])
    for _,group in groupby(games,key=lambda g:g['date']):
        today=list(group)
        order=sorted(table,key=lambda t:(-table[t][0]/table[t][1],-table[t][2],-table[t][3],t))
        places={t:i+1 for i,t in enumerate(order)}
        for g in today:
            g['rank']=[places.get(g['home']),places.get(g['away'])]
            if not g['ft'] or g.get('knockout'):continue
            for i,t in enumerate([g['home'],g['away']]):
                diff=g['ft'][i]-g['ft'][1-i]
                row=table[t]
                row[0]+=1 if diff>0 else .5 if diff==0 else 0
                row[1]+=1
                row[2]+=diff
                row[3]+=g['ft'][i]

# Separate archives retain stable IDs, including when a country or provider expands.
ADDITIONAL={'BV':['international'],'BS':['minors','global'],'IH':['global','intl'],'AF':['global','history'],'TT':['international']}

def collect(public,s,now):
    root=public/'center-feeds'
    docs={}
    for kind in ['main','extra',*ADDITIONAL[s]]:
        feed=root/(s+('' if kind=='main' else '-'+kind)+'.json.gz')
        if not feed.exists():continue
        part=read(feed)
        if part.get('sport')!=s:raise ValueError('Incorrect archive '+str(feed))
        docs[kind]=part
    doc=dict(teamsBySeason={},tables={},redirects={})
    for part in docs.values():
        for item in part.get('tables',[]):
            if item.get('competition') and item.get('season'):
                doc['tables'][league(s,item)['code'],str(item['season'])]=item
    if s=='BV':
        doc['calendar']=docs.get('main',{}).get('calendar',{})
    doc['checkedAt']=max((part.get('checkedAt') or '' for part in docs.values()),default='')
    accepted={}
    skipped=0
    def priority(g):
        return (bool(g['ft']),bool(g['live']),g.get('checkedAt') or '')
    def sources():
        for p in sorted((public/'sports-extra'/SPORTS[s]).glob('????-??-??.json.gz')):
            for r in read(p).get('matches',[]):yield 'extra',r
        for kind,part in docs.items():
            for r in part.get('matches',[]):yield kind,r
    for kind,raw in sources():
        record=normalize(s,raw,now)
        if not record:skipped+=1;continue
        meta,g=record
        old=accepted.get(g['nativeId'])
        if not old or priority(g)>=priority(old[1]):
            accepted[g['nativeId']]=(meta,g,raw)
        teams=docs.get(kind,{}).get('teams',{})
        for side in ('a','b'):
            t=teams.get(raw[side])
            if t and str(t.get('id'))==str(raw.get(side+'Id')):
                doc['teamsBySeason'][g['code'],g['season'],raw[side]]=t
    # Preserve the ESPN ID and never combine odds from a conflicting score.
    removed=set()
    def alias(previous,current):
        removed.add(previous['nativeId'])
        for key in ('id','nativeId'):
            if previous[key]!=current['id']:doc['redirects'][previous[key]]=current['id']
    if s=='AF':
        nfl={(g['date'],g['home'],g['away']):v for v in accepted.values() for g in [v[1]] if g['code']=='AFNFL' and g['provider']=='ESPN'}
        for _,old,raw in accepted.values():
            if old['provider']!='nflverse':continue
            match=accepted.get('espn-football-'+str(raw.get('espnId'))) or nfl.get((old['date'],old['home'],old['away']))
            if not match:continue
            _,g,r=match
            alias(old,g)
            if any(old[x]!=g[x] for x in ('date','home','away','season')):continue
            if g['ft']!=old['ft']:continue
            if raw.get('odds'):r.setdefault('odds',[{},{}])[0].update(raw['odds'][0])
            if old.get('ref') and not g.get('ref'):g['ref']=old['ref']
            if raw.get('startingQBs'):r['startingQBs']=raw['startingQBs']
    # Use participant identities and date, avoiding broad date-based deletions.
    pool=defaultdict(list)
    def key(meta,g):
        if s=='AF' and meta['name'].startswith('NCAA'):return 'college',g['date']
        return g['code'],g['date']
    for meta,g,_ in accepted.values():
        if g['provider'] in ('ESPN','MLB Stats API'):pool[key(meta,g)].append(g)
    for meta,g,_ in accepted.values():
        if g['provider']!='Scores24':continue
        choices=pool[key(meta,g)]
        if not choices:continue
        def confidence(t):
            diff=abs((stamp(t['utc'])-stamp(g['utc'])).total_seconds())
            same=diff<=3600
            teams={norm(g['home']),norm(g['away'])}&{norm(t['home']),norm(t['away'])}
            result=g['ft'] and t['ft'] and sorted(g['ft'])==sorted(t['ft'])
            if len(teams)==2 and (same or result):return 6+int(same)
            if teams and (same or result):return 4+int(same)
            if result and same:return 3
            return 0
        ranked=sorted(((confidence(t),t)for t in choices),key=lambda x:x[0],reverse=True)
        if ranked[0][0] and (len(ranked)==1 or ranked[1][0]<ranked[0][0]):
            alias(g,ranked[0][1])
    events={}
    for meta,g,r in sorted(accepted.values(),key=lambda x:priority(x[1])):
        if g['nativeId'] in removed:continue
        identity=(g['code'],g['utc'],norm(g['home']),norm(g['away']))
        if identity in events:alias(events[identity][1],g)
        events[identity]=(meta,g,r)
    events=sorted(events.values(),key=lambda x:(x[1]['utc'],x[1]['id']))
    runpy.run_path(str(ROOT/'scripts/primary-winner.py'))['supplement'](s,events,now,globals())
    return doc,events,skipped


def details(g,r):
    s=g["sport"]
    d={k:g[k] for k in ('id','home','away','date','code','season','ft','provider','sport')}
    for k in ('startingQBs','lineups','odds','priceTrail','stats','bookmakers','formation','priceTimes','priceSources'):
        if r.get(k):d[k]=r[k]
    if text(r.get('source')).startswith('https://'):d['source']=text(r['source'])
    if g['sport']=='TT' and not d.get('lineups') and g.get('ft') and r.get('discipline')=='singles':
        d['lineups']=[[dict(name=t,starter=True,gamesWon=g['ft'][i])] for i,t in enumerate([g['home'],g['away']])]
    for i,players in enumerate(d.get('lineups',[])):
        for p in players:
            if s in ('AF','BS','IH') and g['provider']=='ESPN':p['appeared']=True
            if g['ft'] and s in ('BV','TT') and i<2:p['gamesWon' if s=='TT' else 'setsWon']=g['ft'][i]
    return d

def bundle(public,s,now,write):
    feed,events,skipped=collect(public,s,now)
    dest=public/'center/data'
    asof=iso(now)
    recorded=max((g['checkedAt'] or '' for _,g,_ in events),default=None)
    checked=max(filter(None,[iso(stamp(feed.get('checkedAt'))),recorded]),default=None)
    sources=Counter()
    cat=dict(asOf=asof,sport=s,primary=True,leagues={},registry=[],countryLabels={},countryAliases={},
             leagueAliases={},matchAliases={},reversedAliases=[],detailDays=[],days={},checked=checked,lastSuccess=recorded)
    if s=='BV':
        cat['calendar']=[dict(slug=k,first=v['start'],last=v['end'],name=text(v.get('name')) or ('João Pessoa · Brazil' if k.endswith('/joao-pessoa-2027') else k.split('/')[-1].replace('-',' ').title())) for k,v in feed.get('calendar',{}).items()
                         if re.fullmatch(r'[a-z0-9-]+/[a-z0-9-]+',k)
                         and re.fullmatch(r'20\d\d-\d\d-\d\d',v.get('start') or '')
                         and re.fullmatch(r'20\d\d-\d\d-\d\d',v.get('end') or '') and v['end']>=now.astimezone(TZ).date().isoformat()]
        planned=ROOT/'data/primary-winner/calendar.json'
        if planned.is_file():
            by_slug={c['slug']:c for c in cat['calendar']}
            for cup in json.loads(planned.read_text()):
                link=re.fullmatch(r'https://www\.volleyballworld\.com/beachvolleyball/competitions/([a-z0-9-]+/[a-z0-9-]+)(?:/schedule)?/?',cup['source'])
                if not link or cup['code']!='BV' or cup['end']<now.astimezone(TZ).date().isoformat():continue
                by_slug.setdefault(link[1],dict(slug=link[1],first=cup['date'],last=cup['end'],name=text(cup['league'])))
            cat['calendar']=sorted(by_slug.values(),key=lambda r:r['first'])
    tablePath=public/'center-feeds/tables.json.gz'
    snapshots=read(tablePath)['tables'] if tablePath.is_file() else {}
    groups=defaultdict(list)
    teams=feed['teamsBySeason']
    days=defaultdict(list)
    refs={}
    archive=[]
    ids=set()
    data={}
    for meta,g,r in events:
        k,y=meta['code'],g['season']
        if k not in cat['leagues']:
            cat['registry'].append(meta)
            cat['leagues'][k]={**meta,'seasons':{}}
            c=meta['country']
            cat['countryLabels'][c]=LABELS.get(c,c)
        if g['id'] in ids:raise ValueError('Duplicate game '+g['id'])
        ids.add(g['id'])
        refs[g['nativeId']]=[g['date'],g['id']]
        sources[g['provider']]+=1
        groups[k,y].append(g)
        logos=[{'logo':teams.get((g['code'],g['season'],g[k]),{}).get('logo')} for k in ('home','away')]
        if any(t['logo'] for t in logos):g['teamInfo']=logos
        days[g['date']].append(g)
        data[g['id']]=details(g,r)
        if g['ft']:
            comp=meta['country']+' / '+meta['name'].replace(' · ',' – ')+{'Women':' (หญิง)','Men':' (ชาย)','Mixed':' (ผสม)'}.get(meta['gender'],'')
            archive.append([g['date'],g['home'],g['away'],*g['ft'],None,None,g['id'],comp,g['provider']])
    stats=cat['coverage']=dict(matches=len(ids),finished=len(archive),leagues=len(cat['leagues']),registry=len(cat['registry']),
        seasons=len(groups),timedMatches=0,linkedMatches=0,verifiedRankMatches=0,rejected=skipped,sources=dict(sources))
    for (k,y),rows in groups.items():
        members=sorted({m[side] for m in rows for side in ('home','away')})
        clubs={}
        for name in members:
            info=teams.get((k,y,name),{})
            if info:
                club={key:info[key] for key in ('id','country','fullName','founded','city','stadium','venueAddress','clubAddress','capacity','logo','rosterSeason') if info.get(key)}
                if (str(info.get('rosterSeason'))[:4]==y or s in ('BV','TT')) and info.get('roster'):club['roster']=info['roster']
                clubs[name]=club
        ranks(rows)
        facts={m['id']:data[m['id']] for m in rows}
        def count(*fields):return sum(any(d.get(k) for k in fields) for d in facts.values())
        pack=k+'Y'+y
        label=y+'/'+str(int(y)+1)[-2:] if s=='IH' and not re.search(r'Olympic|World Cup',cat['leagues'][k]['name']) or s=='BS' and k!='BSMLB' and rows[-1]['date'][:4]>y else y
        season=dict(first=rows[0]['date'],last=rows[-1]['date'],total=len(rows),played=sum(bool(m['ft']) for m in rows),
                    pack=pack,teams=members,label=label,partial=True,timed=count('priceTrail','priceTimes'),rosters=count('lineups'),
                    profiles=len(clubs),ranked=sum(all(m['rank']) for m in rows),stats=count('stats'),priced=count('odds','priceTrail'),timelines=0)
        season.update(upcoming=sum(m['sourceStatus']=='scheduled' and stamp(m['utc'])>now for m in rows),
                      participants=len(members),sources=sorted({g['provider'] for g in rows}),
                      registered=sum(len(c.get('roster') or []) for c in clubs.values()))
        stats['timedMatches']+=season['timed']
        stats['linkedMatches']+=season['priced']
        if y in snapshots.get(k,{}):season['sourceTable']='ESPN'
        cat['leagues'][k]['seasons'][y]=season
        fixture=dict(code=k,season=y,sport=s,label=label,asOf=asof,checked=checked,rows=rows,clubs=clubs,partial=True)
        table=feed['tables'].get((k,y))
        if table and table.get('groups') and all(t['team'] in members for group in table['groups'] for t in group['rows']):
            fixture['table']=table
            season['sourceTable']=table['provider']
        write(dest/'pack'/(pack+'.json.gz'),{k+'/'+y:dict(league=fixture,details=dict(games=facts,books={}))})
    cat['matchAliases']={a:b for a,b in feed['redirects'].items() if b in ids and a not in ids}
    bins=defaultdict(dict)
    for date,rows in days.items():
        leagues={k:{f:v for f,v in cat['leagues'][k].items() if f!='seasons'} for k in {g['code'] for g in rows}}
        when=max((m['checkedAt'] or '' for m in rows),default=None) or checked
        cat['days'][date]=dict(total=len(rows),played=sum(bool(m['ft']) for m in rows),live=sum(bool(m['live']) for m in rows),competitions=len(leagues),checked=when)
        bins[date[:4] if s in ('BV','AF') else date[:7]][date]={s:dict(asOf=asof,checked=when,rows=rows,leagues=leagues,sourceIds={m['nativeId']:m['id'] for m in rows})}
    for month,records in bins.items():
        write(dest/'dates'/(s+month+'.json.gz'),records)
    default=s+MAJOR[s][0] if s in MAJOR else ''
    def latest(k):
        seasons=cat['leagues'][k]['seasons'].values()
        recent=max((x['last'] for x in seasons if x['played']),default='')
        return recent,sum(x['played'] for x in seasons)
    cat['defaultCode']=default if default in cat['leagues'] else max(cat['leagues'],key=latest,default=None)
    for key,doc in [('catalog',cat),('history',dict(sport=s,asOf=asof,rows=archive)),('refs',refs)]:
        write(dest/key/(s+'.json.gz'),doc)
    return stats

def build(public,write,now=None):
    now=now or dt.datetime.now(dt.timezone.utc)
    return {s:bundle(public,s,now,write) for s in SPORTS}
