"""Public dated boards, tournament tables and decimal prices. No authentication.
The displayed aggregate has no bookmaker or issue time. Archive each *change*
with its real observation time, and never relabel it as a closing quote.
"""
from collections import defaultdict
from datetime import datetime, timezone, timedelta
from pathlib import Path
import re,json,math,time,unicodedata
from urllib.request import urlopen,Request
from urllib.parse import urlencode
from urllib.error import HTTPError

ROOT=Path(__file__).resolve().parents[1]
BASE='https://scores24.live'
SPORTS=('futsal','rugby','handball','cricket','snooker','mma','boxing')
UTC=timezone.utc
THAI=timezone(timedelta(hours=7))
def iso(t):return t.astimezone(UTC).isoformat(timespec='seconds').replace('+00:00','Z')
def instant(t):
    dt=datetime.fromisoformat(t.replace('Z','+00:00'))
    if not dt.tzinfo:raise ValueError('Missing timezone')
    return dt

def query(body,id,sport=None,day=None):
    m=re.search(r'window\.__REACT_QUERY_STATE__=JSON\.parse\(("(?:[^"\\]|\\.)*")\)',body)
    if not m:return []
    for q in json.loads(json.loads(m[1]))['queries']:
        key=q['queryKey'][0]
        if not isinstance(key,dict) or key.get('_id')!=id:continue
        if day:
            dates=key['query'].get('date_between[]',[])
            if key['path'].get('sportSlug')!=sport or dates!=[day+' 00:00:00',day+' 23:59:59']:continue
        if q['state'].get('status')=='success':return q['state']['data']['data']
    return []

def board(s,body,day,checked):
    for g in query(body,'sportLeagues',s,day):
        league=g['league']
        if league.get('sportSlug')!=s:continue
        for m in g['matches']:
            if m.get('sportSlug')!=s or m['leagueSlug']!=league['slug'] or len(m['teams'])!=2:continue
            if not re.fullmatch(r'[\w-]{1,180}',m['slug']) or not re.fullmatch(r'[\w-]+',str(m['id'])):continue
            yield dict(m,boardCountry=(league.get('country') or {}).get('name') or 'World',
                       competition=league['name'],checked=checked,link=f"{BASE}/en/{s}/m-{m['slug']}")

def quote(m,row,checked):
    s=m['sportSlug']
    if str(m['id'])!=str(row.get('id')) or row.get('slug')!=m['slug'] or row.get('sport_slug')!=s:return
    vals={v['name']:v['value'] for v in row['markets'] if v['name'] in ('w1','x','w2')}
    if len(vals)!=sum(v['name'] in ('w1','x','w2') for v in row['markets']):return
    if set(vals) not in ({'w1','w2'},{'w1','x','w2'}):return
    if any(type(v) not in (int,float) or not 1<v<=10000 for v in vals.values()):return
    if s=='futsal' and 'x' not in vals:return
    phase='archive' if m['isFinished'] else 'live' if m['isLive'] else 'pre'
    if phase=='pre' and instant(checked)>=instant(m['matchDate']):return
    return dict(book='Scores24 · รวม',market='1x2' if 'x' in vals else 'ha',
                prices=[vals[k] for k in ('w1','x','w2') if k in vals],phase=phase,checkedAt=checked,at=None,
                provider='Scores24',source=m['link'])

def fixture(m):
    # The UEFA and Polish collectors own those competitions.
    if m['boardCountry'] in ('Poland','World','Europe','International') or 'uefa' in m['leagueSlug']:return
    a,b=m['teams']
    start=instant(m['matchDate'])
    if a['name']==b['name'] or not a.get('id') or not b.get('id'):return
    out=dict(id='scores24-futsal-'+str(m['id']),provider='Scores24',source=m['link'],competition=m['competition'],
             country=m['boardCountry'],checkedAt=m['checked'],date=str(start.astimezone(THAI).date()),start=iso(start),
             a=a['name'],b=b['name'],aId=str(a['id']),bId=str(b['id']),leagueSlug=m['leagueSlug'])
    if m['isFinished'] and m['status']['name'].lower()=='ended' and start<instant(m['checked']):
        periods={p['type']:list(map(int,p['value'].split(':'))) for p in m['resultScores']
                 if re.fullmatch(r'\d{1,2}:\d{1,2}',p.get('value') or '')}
        if 'FT' not in periods:return
        x,y=periods['FT']
        winner='a' if x>y else 'b' if x<y else 'draw'
        if m.get('winner')!={'a':1,'b':2,'draw':3}[winner] and not (winner=='draw' and m.get('winner')==0):return
        out.update(score=[x,y],winner=winner,status='completed')
        if all(k in periods for k in ('1','2')) and list(map(sum,zip(periods['1'],periods['2'])))==[x,y]:
            out['periods']=[periods['1'],periods['2']]
    elif m['isLive'] and start<=instant(m['checked']):out['status']='live'
    elif m['status']['name'].replace('_',' ').lower()=='not started' and start>instant(m['checked']):out['status']='scheduled'
    elif m['status']['name'].lower() in ('postponed','cancelled'):out['status']=m['status']['name'].lower()
    else:return
    return out

def table_url(slug):return BASE+'/en/futsal/l-'+slug+'/standings'
def table(slug,body,checked):
    data=query(body,'leaguesStandings')
    if not data or data['uniqueTournament']!=slug:return
    groups=[]
    for g in data['tables']:
        rows=[]
        for r in g['items']:
            if r.get('sportSlug')!='futsal' or r.get('leagueSlug')!=slug:break
            row=dict(id=str(r['team']['id']),team=r['team']['name'],seed=r['position'],played=r['matchesTotal'],
                     w=r['winTotal'],l=r['lossTotal'],draws=r['drawTotal'],points=r['pointsTotal'],
                     scored=r['goalsForTotal'],allowed=r['goalsAgainstTotal'])
            if row['played']!=sum(row[k] for k in ('w','l','draws')):break
            rows.append(row)
        if len(rows)!=len(g['items']) or not any(r['played'] for r in rows):continue
        if sorted(r['seed'] for r in rows)!=list(range(1,len(rows)+1)) or len({r['id'] for r in rows})!=len(rows):continue
        groups.append(dict(division=g['leagueTableName'],rows=sorted(rows,key=lambda r:r['seed'])))
    if groups:return dict(provider='Scores24',source=table_url(slug),checkedAt=checked,season=data['season'],groups=groups)

RUGBY={'sectionpaloise':'pau','asmclermontauvergne':'clermont','castresolympique':'castres',
       'beglesbordeaux':'bordeaux','montpellierherault':'montpellier','avironbayonne':'bayonne',
       'usapperpignan':'perpignan','lyonolympiqueuniversitaire':'lyon','rugbyclubvannes':'vannes',
       'larochelle':'staderochelais','racingmetro92':'racing92','stadefrancaisparis':'stadefrancais',
       'stadetoulousain':'toulouse','bathrugby':'bath','leicestertigers':'leicester'}
def name(s,n):
    key=''.join(c for c in unicodedata.normalize('NFKD',n.casefold()) if c.isalnum())
    return RUGBY.get(key,key) if s=='rugby' else key

def attach(m,q):
    history=m.setdefault('quotes',[])
    prev=next((p for p in reversed(history) if p['book']==q['book'] and p['market']==q['market']),None)
    if prev and (instant(prev['checkedAt'])>=instant(q['checkedAt']) or (prev['prices'],prev['phase'])==(q['prices'],q['phase'])):return
    history.append(q)

def apply(doc,bundle):
    s=doc['sport']
    old={m['id']:m for m in doc['matches']}
    lookup=defaultdict(list)
    for m in old.values():
        if m.get('start'):lookup[iso(instant(m['start'])),name(s,m['a']),name(s,m['b'])].append(m)
    finals=defaultdict(list)
    if s=='snooker':
        for m in old.values():
            if m['status']=='completed' and m.get('score') and not m.get('start'):
                finals[name(s,m['a']),name(s,m['b'])].append(m)
    for item in bundle['boards'].get(s,{}).values():
        try:
            a,b=(name(s,t['name']) for t in item['teams'])
            t=iso(instant(item['matchDate']))
            reverse=False
            if s=='futsal' and (new:=fixture(item)):
                prior=old.get(new['id'])
                if prior:
                    if any(prior.get(k)!=new[k] for k in ('a','b','aId','bId')) or prior.get('leagueSlug',new['leagueSlug'])!=new['leagueSlug']:continue
                    if prior['status']=='completed' and (prior['score']!=new.get('score') or prior['date']!=new['date']):continue
                    if instant(prior['checkedAt'])<=instant(new['checkedAt']):prior.update(new)
                elif lookup[t,a,b] or lookup[t,b,a]:continue
                else:old[new['id']]=new;lookup[t,a,b].append(new)
                target=old[new['id']]
            else:
                # Both exact participant keys AND kickoff time required; ambiguity fails closed.
                forward,back=lookup[t,a,b],lookup[t,b,a]
                if s=='snooker' and item.get('isFinished') and not (forward or back):
                    # Some results only carry a calendar day. Require an exact
                    # tournament, date in UTC/Thailand, score AND unique pair.
                    score=next((v['value'] for v in item['resultScores'] if v['type']=='FT'),None)
                    if not score or not re.fullmatch(r'\d+:\d+',score):continue
                    score=list(map(int,score.split(':')))
                    days={t[:10],str(instant(t).astimezone(THAI).date())}
                    def fits(m,points):
                        return (m['date'] in days and m['score']==points and
                            name(s,m['competition'].split(' - Group ')[0].removesuffix(' Qual'))==name(s,item['competition']))
                    forward=[m for m in finals[a,b] if fits(m,score)]
                    back=[m for m in finals[b,a] if fits(m,score[::-1])]
                if not a or not b or a==b or len(forward)+len(back)!=1:continue
                target=(forward or back)[0]
                reverse=bool(back)
            if item.get('quote'):
                q=item['quote']
                if reverse:q=dict(q,prices=q['prices'][::-1])
                attach(target,q)
        except (KeyError,TypeError,ValueError,IndexError):continue
    if s=='futsal':
        tables={(r['competition'],r['country'],r['season']):r for r in doc.get('tables',[])}
        for slug,tab in bundle['tables'].items():
            members=[m for m in old.values() if m.get('leagueSlug')==slug]
            if not members:continue
            names={m[k+'Id']:m[k] for m in members for k in ('a','b')}
            if not all(names.get(r['id'])==r['team'] for g in tab['groups'] for r in g['rows']):continue
            comp,c=members[0]['competition'],members[0]['country']
            tables[comp,c,tab['season']]=dict(tab,competition=comp,country=c)
        doc['tables']=list(tables.values())
        doc['matches']=sorted(old.values(),key=lambda m:(m['date'],m.get('start') or '',m['id']))
        doc['checkedAt']=max([doc['checkedAt'],*(m['checkedAt'] for m in old.values())],key=instant)
        if bundle.get('retryAfter'):doc['marketRetryAfter']=bundle['retryAfter']
    return doc


def handball(body,checked):
    from html import unescape
    from zoneinfo import ZoneInfo
    # Public default Central European dates, DST aware. A second fixture source
    # must independently agree to the minute and identify both teams in order.
    for r in re.findall(r'<tr [^>]*data-dt=.*?</tr>',body,re.S):
        pair=re.search(r'<a href="(/handball/[\w/-]+/)"><span>([^<]+)</span> - <span>([^<]+)</span></a>',r)
        prices=re.findall(r'data-odd="(\d+(?:\.\d+)?)"',r)
        if not pair or len(prices)!=3 or r.count("my_selections_click('1x2', 'handball'")!=3:continue
        if not all(1<float(p)<=10000 for p in prices):continue
        d=re.search(r'data-dt="([\d,]+)"',r)
        if not d:continue
        start=datetime.strptime(d[1],'%d,%m,%Y,%H,%M').replace(tzinfo=ZoneInfo('Europe/Prague'))
        if start<=instant(checked):continue
        aliases={'Ystads W':'Ystads IF Women','Metzingen W':'TuS Metzingen','Onnereds':'Onnered'}
        teams=[dict(name=aliases.get(n,re.sub(' W$',' Women',n))) for n in map(unescape,pair.groups()[1:])]
        yield pair[1],dict(matchDate=iso(start),teams=teams,quote=dict(provider='BetExplorer',
             book='BetExplorer · รวม',market='1x2',prices=list(map(float,prices)),phase='pre',at=None,
             source='https://www.betexplorer.com'+pair[1],checkedAt=checked))

def board_plan(now):
    today=now.astimezone(THAI).date()
    slot=int(now.timestamp()//3600)
    start=slot%len(SPORTS)
    sports=SPORTS[start:]+SPORTS[:start]
    # Scores24 spans UTC dates. Cover Thai today and tomorrow across all
    # sports before any individual league's recovery or market requests.
    for delta in (0,-1,1):
        for s in sports:
            yield s,str(today+timedelta(days=delta))
    # Keep the same rotating request slots. Use them for near, longer
    # forward and historical dates in turn.
    near=(2,-2,3,-3,4,-7,5,-14,6,-30,7)
    for s in sports:
        index=SPORTS.index(s)
        if s in ('futsal','snooker'):
            turn=slot+index
            offsets=(near[turn%len(near)],8+turn//2%24 if turn%2 else -2-turn//2%730)
        elif slot%5==(index-2)%5:
            turn,phase=divmod(slot//5,3)
            offsets=((near[turn%len(near)],8+turn%24,-8-turn%365)[phase],)
        else:continue
        for delta in dict.fromkeys(offsets):
            yield s,str(today+timedelta(days=delta))

def harvest(prior):
    bundle={'boards':{s:{} for s in SPORTS},'tables':{}}
    deadline=time.monotonic()+80
    paused={}
    def fetch(url):
        host=url.split('/')[2]
        if time.monotonic()>=deadline or host in paused:return
        time.sleep(.8)
        try:
            req=Request(url,headers={'User-Agent':'Rallybook/1.0'})
            with urlopen(req,timeout=7) as stream:
                if stream.url.split('/')[2]!=host:return
                b=stream.read(5_000_000)
                if len(b)>=5_000_000:return
                return b.decode(),iso(datetime.now(UTC))
        except HTTPError as exc:
            if exc.code in (401,403,429):
                delay=exc.headers.get('Retry-After','')
                paused[host]=time.time()+max(3600,int(delay) if delay.isdigit() else 21600)
        except (OSError,ValueError):pass

    now=datetime.now(UTC)
    try:policy=json.loads((ROOT/'data/sports-source-backoff.json').read_bytes())
    except (ValueError,OSError):policy={}
    for host in ('scores24.live','www.betexplorer.com'):
        expires=max(policy.get(host,{}).get('retryAfter',0),prior.get(host,0))
        if expires>time.time():paused[host]=expires
    data=fetch('https://www.betexplorer.com/handball/next/')
    if data:
        try:bundle['boards']['handball'].update(handball(*data))
        except (ValueError,KeyError,TypeError):pass
    for s,day in board_plan(now):
        data=fetch(f'{BASE}/en/{s}/{day}')
        if data:
            try:
                for m in board(s,data[0],day,data[1]):bundle['boards'][s][m['slug']]=m
            except (KeyError,ValueError,TypeError,IndexError):continue
    # Request a bounded number of market pages per run.
    slot=int(now.timestamp()//3600)
    # Rotate the first sport too, so slow responses at one provider do
    # not repeatedly deprive the same league of its next fixtures.
    start=slot%len(SPORTS)
    for s in SPORTS[start:]+SPORTS[:start]:
        rows=bundle['boards'][s]
        want=[m for m in rows.values() if m.get('hasOdds')]
        chunks=[want[n:n+18] for n in range(0,len(want),18)]
        for n in sorted({0,slot%max(1,len(chunks))} if chunks else set()):
            args=[('lang','en'),('audience','en')]+[(f'slugs[{s}][{i}]',m['slug']) for i,m in enumerate(chunks[n])]
            data=fetch(BASE+'/rapi/localized/matches/markets?'+urlencode(args))
            if not data:continue
            try:
                for r in json.loads(data[0])['data']:
                    if (m:=rows.get(r['slug'])):m['quote']=quote(m,r,data[1])
            except (ValueError,TypeError,KeyError):continue
    slugs=sorted({m['leagueSlug'] for m in bundle['boards']['futsal'].values()
                  if re.fullmatch('[a-z0-9-]+',m['leagueSlug'])})
    for i in range(min(4,len(slugs))):
        slug=slugs[(slot+i)%len(slugs)]
        data=fetch(table_url(slug))
        if not data:continue
        try:
            if (t:=table(slug,*data)):bundle['tables'][slug]=t
        except (KeyError,ValueError,IndexError,TypeError):continue
    bundle['retryAfter']=paused
    return bundle
