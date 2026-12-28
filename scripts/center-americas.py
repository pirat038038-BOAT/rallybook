"""Public ESPN schedules, rosters, scoreboards and verified game facts.

--backfill loads regular seasons and postseason, --refresh updates nearby
dates. Match dates refer to Bangkok, kickoff timestamps to UTC.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from itertools import chain
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from threading import Event
import argparse, gzip, json, os, re, tempfile, time

OUT = Path(__file__).resolve().parents[1]/'dist/center-feeds'
THAI = timezone(timedelta(hours=7))
UTC = timezone.utc
SPORTS = {'AF':('football','nfl'), 'IH':('hockey','nhl'), 'BS':('baseball','mlb')}
MAX_BYTES = 18_000_000

def now():
    return datetime.now(UTC)

def iso(t):
    return t.astimezone(UTC).isoformat(timespec='seconds').replace('+00:00','Z')

def instant(s):
    t=datetime.fromisoformat(s.replace('Z','+00:00'))
    if not t.tzinfo: raise ValueError('No timezone')
    return t.astimezone(UTC)

def api(s):
    return 'https://site.api.espn.com/apis/site/v2/sports/'+'/'.join(SPORTS[s])+'/'

def target(s,t):
    return t.year+int(s=='IH' and t.month>=8)-int(s=='AF' and t.month<3)

def priority_days(t):
    # Both Thai dates straddle earlier source dates. The middle board
    # serves both days and only needs to be requested once.
    today=t.astimezone(THAI).date()
    return (today,today-timedelta(days=1),today+timedelta(days=1))

def remaining_urls(s,t,teams,full):
    base=api(s)
    year=target(s,t)
    if full:
        for n in teams:
            yield base+'teams/'+n
            yield base+'teams/'+n+'/roster'
        yrs=[year,year-1]
        if s=='BS' and t.month>=9:yrs.insert(1,year+1)
        for y in yrs:
            if s=='AF':
                for kind,weeks in [(2,18),(3,5)]:
                    for w in range(1,weeks+1):
                        yield base+f'scoreboard?dates={y}&seasontype={kind}&week={w}'
            else:
                for n in teams:
                    yield base+f'teams/{n}/schedule?season={y}&seasontype=2'
                if y<year or (y==year and ((s=='BS' and t.month>=9) or (s=='IH' and 4<=t.month<8))):
                    for n in teams:
                        yield base+f'teams/{n}/schedule?season={y}&seasontype=3'
    # The three priority boards have already been requested on refresh.
    slot=int(t.timestamp()//3600)
    offsets=range(-6,9) if full else (-2 if slot%3==0 else 2,3+slot%7,10+slot%22)
    if not full:t=t.astimezone(THAI)
    for offset in offsets:
        yield base+'scoreboard?dates='+(t+timedelta(days=offset)).strftime('%Y%m%d')

class Reader:
    def __init__(self):
        self.blocked=Event()
        self.errors=[]

    def get(self,url):
        if self.blocked.is_set():return None
        try:
            req=Request(url,headers={'Accept':'application/json','User-Agent':'Rallybook/1.0'})
            with urlopen(req,timeout=14) as res:
                if not res.geturl().startswith('https://site.api.espn.com/'):
                    raise ValueError('unexpected origin')
                data=res.read(10_000_001)
                if len(data)>10_000_000:raise ValueError('oversized')
                z=json.loads(data)
                if not isinstance(z,dict):raise ValueError('not an object')
            return z,iso(now())
        except (OSError,ValueError,HTTPError) as exc:
            self.errors.append((url,str(exc)[:90]))
            if isinstance(exc,HTTPError) and exc.code in (401,403,429):
                self.blocked.set()
        finally:
            time.sleep(0.18)
        return None

    def batch(self,jobs):
        with ThreadPoolExecutor(3) as pool:
            for i in range(0,len(jobs),6):
                batch=jobs[i:i+6]
                for url,pair in zip(batch,pool.map(self.get,batch)):
                    if pair:yield url,*pair
                if self.blocked.is_set():break

def teams_list(s,doc):
    groups=doc['sports'][0]['leagues'][0]
    if groups.get('abbreviation','').lower()!=SPORTS[s][1]:raise ValueError('wrong competition')
    return {str(t['id']):t for item in groups['teams'] for t in [item['team']]
            if str(t.get('id','')).isdigit() and t.get('isActive',True) and not t.get('isAllStar')}

def text(v):
    if isinstance(v,str) and len(v)<180 and not re.search(r'[<>\x00-\x1f]|https?://',v):
        return v.strip()
    return ''

def image(v):
    if isinstance(v,str) and re.fullmatch(r'https://a\.espncdn\.com/i/(?:teamlogos|venues|headshots)/[A-Za-z0-9/_.-]{1,170}\.(?:png|jpg|webp)',v):
        return v

def compact(row):
    return {k:v for k,v in row.items() if v is not None and v!='' and v!=[] and v!={}}

def count(v):
    if isinstance(v,dict):
        v=v.get('value',v.get('displayValue'))
    if re.fullmatch(r'\d{1,6}(?:\.0+)?',str(v)):return int(float(v))

def venue_fields(venue):
    address=venue.get('address') or {}
    street=', '.join(text(address.get(k)) for k in ['address1','city','state','zipCode','country'] if text(address.get(k)))
    return compact(dict(stadium=text(venue.get('fullName')),venueAddress=street,
        capacity=count(venue.get('capacity')) or None,
        stadiumImage=next((image(i.get('href')) for i in venue.get('images',[]) if image(i.get('href'))),None)))

def team_fields(t):
    title=text(t['displayName'])
    cn='Canada' if re.match(r'Toronto |Winnipeg |Montreal |Montréal |Calgary |Vancouver |Edmonton |Ottawa ',title) else 'USA'
    return compact(dict(id=str(t['id']),fullName=title,city=text(t.get('location')),country=cn,
        abbreviation=text(t.get('abbreviation')),logo=image(t.get('logo')) or
        next((image(i.get('href')) for i in t.get('logos',[]) if image(i.get('href'))),None)))

def player(a):
    return compact(dict(id=str(a['id']),name=text(a.get('displayName') or a.get('fullName')),
        position=text((a.get('position') or {}).get('abbreviation')),number=text(a.get('jersey')),
        headshot=image((a.get('headshot') or {}).get('href'))))

def profile(s,z,url,stamp,team):
    t=z['team']
    if str(t['id'])!=team['id'] or text(t['displayName'])!=team['fullName']:return
    if url.endswith('/roster'):
        players={}
        for group in z.get('athletes',[]):
            for a in group.get('items',[]):
                if not a.get('id') or not a.get('displayName'):continue
                p=player(a)
                if p.get('name'):players[p['id']]=p
        if players:
            season=z.get('season') or {}
            team.update(roster=list(players.values()),rosterSeason=text(season.get('displayName')),
                        rosterSource=url,rosterCheckedAt=stamp)
    else:
        venue=(t.get('franchise') or {}).get('venue') or {}
        team.update(venue_fields(venue),source=url,checkedAt=stamp)
        if text((venue.get('address') or {}).get('city')):
            team['city']=text(venue['address']['city'])

def decimal(v):
    if str(v).upper() in ('EVEN','EV','EVENS'):return 2.0
    if not re.fullmatch(r'[+-]?\d{3,6}',str(v)):return None
    n=int(v)
    if abs(n)>=100:return round(1+(n/100 if n>0 else -100/n),5)

def line(v):
    if re.fullmatch(r'[ou]?[+-]?\d{1,4}(?:\.\d{1,2})?',str(v)):
        return float(str(v).lstrip('ou'))

def odds(m,items,stamp):
    # ESPN's open and close fields for past games lack quote times.
    # Timestamp only prices actually observed before kickoff.
    if m['status'] not in ('completed','scheduled'):return
    for phase in ('open','close'):
        sheet={}
        for q in items or []:
            book=text((q.get('provider') or {}).get('name'))
            if not re.fullmatch(r'[\w .-]{2,36}',book) or book in ('constructor','prototype','__proto__'):continue
            if any(str((((q.get(side+'TeamOdds') or {}).get('team') or {}).get('id') or m[k]))!=m[k]
                   for side,k in [('home','aId'),('away','bId')]):continue
            v=[None]*9
            for section,a,b,h,i,j in [('moneyline','home','away',None,0,2),
                    ('pointSpread','home','away',3,4,5),('total','over','under',8,6,7)]:
                both=q.get(section) or {}
                first=(both.get(a) or {}).get(phase) or {}
                second=(both.get(b) or {}).get(phase) or {}
                x,y=decimal(first.get('odds')),decimal(second.get('odds'))
                if not x or not y:continue
                if h:
                    aa,bb=line(first.get('line')),line(second.get('line'))
                    if aa is None or bb is None or aa!=(-bb if h==3 else bb):continue
                    v[h]=aa
                v[i],v[j]=x,y
            if any(v):sheet['DK' if book=='DraftKings' else book]=v
        if not sheet:continue
        if m['status']=='completed' or phase=='open':
            m.setdefault('odds',[{},{}])[int(phase=='close')]=sheet
        elif instant(stamp)<instant(m['start']):
            m['priceTrail']=[dict(phase='pre',at=stamp,quotes=sheet)]

def lines(m,sides):
    if not m['score']:return
    data=[]
    for side in sides:
        parts=side.get('linescores') or []
        row=[count(x) for x in parts]
        if not row:return
        if m['competition']=='MLB' and side['homeAway']=='home' and row[-1] is None and str(parts[-1].get('displayValue','')).lower()=='x':
            row[-1]=0
        if None in row:return
        data.append(row)
    if len(data[0])==len(data[1]) and [sum(a) for a in data]==m['score']:
        m['periods']=[list(p) for p in zip(*data)]

def parse(s,e,teams,url,stamp):
    if not str(e.get('id','')).isdigit() or len(e['competitions'])!=1:return
    q=e['competitions'][0]
    if str(q['id'])!=str(e['id']):return
    season=e['season']
    stype=int(season.get('type') or e.get('seasonType',{}).get('type') or 0)
    if stype not in (2,3):return
    year=int(season['year'])-int(s=='IH')
    start=instant(e['date'])
    if not (2000<=year<=2099) or abs(year-start.year)>1:return
    rivals={c['homeAway']:c for c in q['competitors']}
    sides=[rivals['home'],rivals['away']]
    a,b=[str(c['team']['id']) for c in sides]
    if a==b or a not in teams or b not in teams:return
    state=q['status']['type']
    status={'pre':'scheduled','in':'live','post':'completed'}.get(state.get('state'),'unconfirmed')
    name=state.get('name','')
    if 'POSTPONED' in name:status='postponed'
    elif 'CANCEL' in name:status='cancelled'
    elif 'SUSPEND' in name or 'DELAYED' in name:status='unconfirmed'
    if status=='completed' and not state.get('completed'):return
    if status in ('completed','live') and start>instant(stamp):return
    score=[count(c.get('score')) for c in sides] if status in ('completed','live') else None
    if score and (None in score or max(score)>200):return
    if status=='completed':
        if s!='AF' and score[0]==score[1]:return
        if any(isinstance(c.get('winner'),bool) and c['winner']!=(score[i]>score[1-i]) for i,c in enumerate(sides)):return
    slug,league=SPORTS[s]
    m=dict(id='espn-'+slug+'-'+str(e['id']),provider='ESPN',competition=league.upper(),
        country='USA' if s=='AF' else 'USA / Canada',gender='Men',
        date=start.astimezone(THAI).date().isoformat(),start=iso(start),checkedAt=stamp,source=url,
        a=teams[a]['fullName'],b=teams[b]['fullName'],aId=a,bId=b,season=str(year),status=status,
        score=score,homeAwayVerified=True,stage='Postseason' if stype==3 else 'Regular season',
        knockout=stype==3,timeValid=q.get('timeValid') is not False)
    if isinstance(q.get('neutralSite'),bool):m['neutral']=q['neutralSite']
    if s=='AF' and (e.get('week') or {}).get('number'):m['round']='Week '+str(e['week']['number'])
    if text(state.get('shortDetail')):m['statusDetail']=text(state['shortDetail'])
    if status=='live' and m.get('statusDetail'):m['clock']=m['statusDetail']
    if count(q.get('attendance')):m['attendance']=count(q['attendance'])
    m.update(venue_fields(q.get('venue') or {}))
    lines(m,sides)
    odds(m,q.get('odds'),stamp)
    return m

def enrich(m,z,url,stamp):
    """Merge a box score only when ID, ordered teams, kickoff and result agree."""
    q=z['header']['competitions'][0]
    if not m['id'].endswith('-'+str(q['id'])) or instant(q['date'])!=instant(m['start']):return
    sides={x['homeAway']:x for x in q['competitors']}
    pair=[sides['home'],sides['away']]
    ids=[m['aId'],m['bId']]
    if [str(c['id']) for c in pair]!=ids or not q['status']['type']['completed']:return
    if [count(c['score']) for c in pair]!=m['score']:return
    facts=z.get('gameInfo') or {}
    extra=venue_fields(facts.get('venue') or {})
    if count(facts.get('attendance')):extra['attendance']=count(facts['attendance'])
    refs=[text(r.get('displayName') or r.get('fullName')) for r in facts.get('officials') or []]
    if any(refs):extra['referee']=', '.join(filter(bool,refs))
    box=z.get('boxscore') or {}
    observed={}
    for row in box.get('teams') or []:
        data={}
        for stat in row.get('statistics') or []:
            cats={'batting':{'hits','homeRuns','walks','strikeouts','stolenBases','RBIs'},'fielding':{'errors'}}
            for field in stat.get('stats') or [stat]:
                label=field.get('name')
                if field is not stat and label not in cats.get(stat.get('name'),set()):continue
                if label not in {'hits','homeRuns','walks','strikeouts','stolenBases','RBIs','errors',
                        'penalties','penaltyMinutes','blockedShots','shotsTotal','faceoffsWon','powerPlayGoals','takeaways',
                        'firstDowns','totalYards','netPassingYards','rushingYards','turnovers','interceptions'}:continue
                value=count(field.get('displayValue'))
                if value is not None:data[label]=value
        observed[str(row['team']['id'])]=data
    if set(observed)==set(ids):
        extra['stats']={k:[observed[i][k] for i in ids] for k in sorted(set.intersection(*(set(x) for x in observed.values())))}
    appearances={}
    for row in box.get('players') or []:
        group={}
        for sheet in row.get('statistics') or []:
            for person in sheet.get('athletes') or []:
                a=person.get('athlete') or {}
                if not a.get('id') or not a.get('displayName') or person.get('didNotPlay'):continue
                p=group.setdefault(a['id'],player(a))
                if isinstance(person.get('starter'),bool):
                    p['starter']=p.get('starter',False) or person['starter']
                pos=text((person.get('position') or {}).get('abbreviation')) or p.get('position')
                if pos:p['pos']=pos
                for k,v in zip(sheet.get('keys') or [],person.get('stats') or []):
                    if k in ('goals','assists','homeRuns','hits','RBIs','passingYards','rushingYards','receivingYards') and count(v) is not None:
                        p[k]=str(count(v))
        appearances[str(row['team']['id'])]=list(group.values())
    if set(appearances)==set(ids) and all(appearances.values()):
        # NFL and NHL box scores list participants without naming starters.
        extra['lineups']=[appearances[i] for i in ids]
    m.update(compact(extra),detailSource=url,detailCheckedAt=stamp)
    lines(m,pair)
    odds(m,z.get('pickcenter'),stamp)

def merge(old,m):
    if not old:return m
    if any(m[k]!=old[k] for k in ('id','season','aId','bId','competition')):return old
    if old['status']=='completed' and (m['status']!='completed' or old['score']!=m['score']):return old
    if m['checkedAt']<old['checkedAt'] and m['status']!='completed':return old
    if old['start']!=m['start']:
        if old['status']=='completed':return old
        return m
    trail=list(old.get('priceTrail') or [])
    for tick in m.get('priceTrail',[]):
        if not trail or trail[-1]['quotes']!=tick['quotes']:trail.append(tick)
    result={**old,**m}
    if m['status']!='live':result.pop('clock',None)
    if old.get('score')!=m['score'] and not m.get('periods'):result.pop('periods',None)
    if trail:result['priceTrail']=trail[:1]+trail[-31:] if len(trail)>32 else trail
    return result

def save(path,doc):
    raw=json.dumps(doc,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()
    payload=gzip.compress(raw,compresslevel=7,mtime=0)
    if len(payload)>MAX_BYTES:raise ValueError('feed exceeds asset limit')
    path.parent.mkdir(exist_ok=True,parents=True)
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        f.write(payload)
        os.fchmod(f.fileno(),0o644)
    os.replace(f.name,path)
    return len(payload)

def update(s,r,full,t,priority):
    path=OUT/(s+'.json.gz')
    old=json.loads(gzip.decompress(path.read_bytes())) if path.exists() else {'sport':s}
    if old['sport']!=s:raise ValueError('feed mismatch')
    matches={m['id']:m for m in old.get('matches',[])}
    teams={v['id']:v for v in old.get('teams',{}).values()}
    source=api(s)+'teams?limit=100'
    listing=r.get(source) if full or not teams else None
    if listing:
        info,ts=listing
        for n,team in teams_list(s,info).items():
            fields=team_fields(team)
            if not fields.get('fullName'):continue
            teams[n]={**{'source':source,'checkedAt':ts},**teams.get(n,{}),**fields}
    if not teams:
        print(s,'no teams available, existing data retained',flush=True)
        return False
    jobs=list(remaining_urls(s,t,teams,full))
    if not full:
        # Keep two team requests per run. Alternate a team profile with
        # its season schedule, so newly announced later games also arrive.
        ids=sorted(teams)
        slot=int(t.timestamp()//3600)
        n=ids[slot%len(ids)]
        jobs.append(api(s)+'teams/'+n+'/roster')
        n=ids[(slot//2)%len(ids)]
        extra=api(s)+'teams/'+n
        if slot%2:
            year=target(s,t)
            if s=='BS' and t.month>=10:year+=1
            extra+=f'/schedule?season={year}&seasontype=2'
        jobs.append(extra)
    changed=set()
    for u,z,ts in chain(priority,r.batch(jobs)):
        if '/teams/' in u and '/schedule?' not in u:
            n=u.split('/teams/')[1].split('/')[0]
            try:profile(s,z,u,ts,teams[n])
            except (ValueError,KeyError,TypeError,AttributeError):continue
        for e in z.get('events') or []:
            try:
                m=parse(s,e,teams,u,ts)
                if not m:continue
                # Schedule pages supplement future fixtures only. They must
                # not overwrite a box score or a more precise daily board.
                if '/schedule?' in u and (m['status']!='scheduled' or
                        instant(m['start'])<t+timedelta(days=3) or m['id'] in changed):continue
                matches[m['id']]=merge(matches.get(m['id']),m)
                changed.add(m['id'])
            except (ValueError,TypeError,KeyError,AttributeError,IndexError):
                continue
    # Verify recent box scores and progressively fill older missing facts.
    examples=[g for g in matches.values() if g['status']=='completed' and not g.get('detailSource')]
    examples.sort(key=lambda m:m['start'],reverse=True)
    extras={api(s)+'summary?event='+g['id'].split('-')[-1]:g for g in examples[:20 if full else 3]}
    for u,z,ts in r.batch(list(extras)):
        try:enrich(extras[u],z,u,ts)
        except (ValueError,TypeError,KeyError,AttributeError,IndexError):continue
        if extras[u].get('detailSource'):changed.add(extras[u]['id'])
    if not changed:
        print(s,'no new records, existing data retained',flush=True)
        return bool(matches)
    rows=sorted(matches.values(),key=lambda g:(g['start'],g['id']))
    document=dict(sport=s,checkedAt=iso(now()),matches=rows,teams={v['fullName']:v for v in teams.values()})
    size=save(path,document)
    print(s,len(rows),'games',len(teams),'teams',sum(len(t.get('roster',[])) for t in teams.values()),'players',
          len(changed),'checked',size,'bytes',flush=True)
    return True

def refresh(sports,reader,full):
    t=now()
    priority={s:[] for s in sports}
    if not full:
        # Give every sport a turn before rotating dates, rosters and box scores.
        jobs={api(s)+'scoreboard?dates='+day.strftime('%Y%m%d'):s
              for day in priority_days(t) for s in sports}
        for url,doc,stamp in reader.batch(list(jobs)):
            priority[jobs[url]].append((url,doc,stamp))
    return [update(s,reader,full,t,priority[s]) for s in sports]

def main():
    cli=argparse.ArgumentParser(description=__doc__)
    group=cli.add_mutually_exclusive_group()
    group.add_argument('--backfill',action='store_true')
    group.add_argument('--refresh',action='store_true')
    cli.add_argument('--sport',choices=SPORTS)
    opt=cli.parse_args()
    reader=Reader()
    ok=refresh([opt.sport] if opt.sport else SPORTS,reader,opt.backfill)
    if reader.errors:
        print(len(reader.errors),'unavailable responses; prior snapshots retained',reader.errors[:2])
    if not all(ok):raise SystemExit(1)

if __name__=='__main__':
    main()
