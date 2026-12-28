"""Refresh public MMA, Muay Thai, professional boxing and odds archives.

Read only public scoreboards, event cards and rendered results. A posted
event start is never described as the ring-walk time of an individual bout.
Usage: python3 scripts/extra-combat.py --refresh | --backfill
"""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
import gzip
import hashlib
import html
import json
import os
from pathlib import Path
from threading import Lock
import re
import time
import unicodedata
from html.parser import HTMLParser
from urllib.error import HTTPError
from urllib.parse import urlsplit, unquote
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'dist/center-feeds'
UTC = timezone.utc
THAI = timezone(timedelta(hours=7))
ESPN = 'https://site.api.espn.com/apis/site/v2/sports/mma/'
ONE = 'https://www.onefc.com/events/'
BOX = 'https://www.boxingscene.com'
CORE='https://sports.core.api.espn.com/v2/sports/mma/leagues/ufc/events/'
WIKI='https://en.wikipedia.org/wiki/'
PBO='https://www.proboxingodds.com/'
BFO='https://www.bestfightodds.com/'
BFO_LOCK=Lock()
BFO_PAUSE=0
BFO_SHARED={}
SKIP = (AttributeError, TypeError, ValueError, KeyError, IndexError, OverflowError)


def now():
    return datetime.now(UTC)


def iso(t):
    return t.astimezone(UTC).isoformat(timespec='seconds').replace('+00:00','Z')


def instant(s):
    stamp = datetime.fromisoformat(s.replace('Z','+00:00'))
    if stamp.tzinfo is None:
        raise ValueError('Missing timezone')
    return stamp.astimezone(UTC)


def text(raw):
    if not isinstance(raw,str):
        return ''
    v = ' '.join(html.unescape(re.sub(r'<[^>]*>',' ',raw)).split())
    if len(v)>185 or re.search(r'[<>\x00-\x1f]|https?://',v):
        return ''
    return v


def check(value):
    if not value:
        raise ValueError('Insufficient evidence')


def digest(*keys):
    return hashlib.sha256('|'.join(keys).encode()).hexdigest()[:22]


def identity(value):
    check(re.fullmatch(r'[a-zA-Z0-9_-]{1,140}',str(value or '')))
    return str(value)


def archive(path):
    if not path.exists():
        return {}
    return json.loads(gzip.decompress(path.read_bytes()))


class Collector:
    def __init__(self, sport, full):
        self.sport, self.full = sport, full
        self.path = OUT / ('EX-'+sport+'.json.gz')
        self.previous = archive(self.path)
        check(self.previous.get('sport',sport)==sport)
        self.rows = {r['id']:r for r in self.previous.get('matches',[])}
        for row in self.rows.values():
            if row['country']=='US':row['country']='USA'
        self.seen, self.errors = set(), []
        self.deadline = time.monotonic() + (850 if full else 72)
        self.host = urlsplit({'mma':ESPN,'muaythai':ONE,'boxing':BOX}[sport]).hostname
        self.retry = 0
        self.pauses = dict(self.previous.get('providerBackoff',{}))
        policy = ROOT / 'data/sports-source-backoff.json'
        if policy.exists():
            for host,state in json.loads(policy.read_bytes()).items():
                if host in {self.host,*(urlsplit(v).hostname for v in (CORE,WIKI,PBO,BFO))}:
                    self.pauses[host]=max(self.pauses.get(host,0),state.get('retryAfter',0))
            self.retry=self.pauses.get(self.host,0)
        if self.previous.get('retryAfter'):
            self.retry = max(self.retry,instant(self.previous['retryAfter']).timestamp())

    def read(self,url):
        # MMA and Muay Thai share the same archive and rate limits.
        global BFO_PAUSE
        if not url.startswith(BFO):return self._read(url)
        with BFO_LOCK:
            host=urlsplit(BFO).hostname
            BFO_PAUSE=max(BFO_PAUSE,self.pauses.get(host,0))
            if BFO_PAUSE>time.time():
                self.pauses[host]=BFO_PAUSE
                return
            if url in BFO_SHARED:return BFO_SHARED[url]
            response=self._read(url)
            if response and url in (BFO,BFO+'sitemap-events.xml'):
                BFO_SHARED[url]=response
            BFO_PAUSE=max(BFO_PAUSE,self.pauses.get(host,0))
            return response

    def _read(self, url):
        host=urlsplit(url).hostname
        check(host in {self.host,*(urlsplit(v).hostname for v in (CORE,WIKI,PBO,BFO))})
        if time.monotonic() > self.deadline or self.pauses.get(host,0)>time.time() or (host==self.host and self.retry>time.time()):
            return
        check(url.startswith('https://'+host+'/'))
        try:
            req = Request(url,headers={'User-Agent':'Rallybook/1.0'})
            with urlopen(req,timeout=9) as response:
                check(response.geturl().startswith('https://'+host+'/'))
                raw = response.read(12_000_001)
                check(len(raw)<=12_000_000)
                return raw.decode('utf-8'),now()
        except (OSError,ValueError) as ex:
            self.errors.append([url,type(ex).__name__,getattr(ex,'code',None)])
            if isinstance(ex,HTTPError) and ex.code in (401,403,429):
                until = time.time()+3600
                retry = ex.headers.get('Retry-After','') if ex.headers else ''
                try:
                    until = time.time()+int(retry) if re.fullmatch(r'\d{1,9}',retry) else parsedate_to_datetime(retry).timestamp()
                    until = max(time.time()+3600,until)
                except SKIP:
                    pass
                self.pauses[host]=until
                if host==self.host:self.retry=until
        finally:
            time.sleep(.42)

    def add(self, key, provider, source, stamp, when, pair, status, winner, competition, country, **extra):
        check(len(pair)==2 and status in ('scheduled','completed','cancelled','postponed','unconfirmed','live'))
        (aid,a),(bid,b) = [(identity(i),text(n)) for i,n in pair]
        check(aid!=bid and a!=b and a and b and all(
            v.lower() not in ('tbd','tba','opponent tba','to be announced','unknown','bye','-') for v in (a,b)))
        check(winner in (None,'a','b','draw','nc') and (status=='completed' or winner is None))
        if isinstance(when,datetime):
            check(when.tzinfo)
            local = when.astimezone(THAI).date()
            kickoff = iso(when)
            if status=='completed':
                check(when<=stamp)
            if status=='scheduled' and when<stamp-timedelta(hours=8):
                status='unconfirmed'
            extra['timeBasis']='event'
            extra['detail']='เวลาเริ่มรายการ'
        else:
            local,kickoff=when,None
            check(status!='completed' or local<=stamp.astimezone(THAI).date())
            if status=='scheduled' and local<stamp.astimezone(THAI).date():
                status='unconfirmed'
            extra['timeBasis']='host_date'
            extra['detail']='วันที่ท้องถิ่นของรายการ · ยังไม่ระบุเวลา'
        old = self.rows.get(key)
        if not old and provider=='BoxingScene':
            # Recent cards usually arrive before career tables. If a late
            # listing follows an imported bout, retain the original ID.
            names={normalized(a),normalized(b)}
            check(not any(r['date']==str(local) and names=={normalized(r['a']),normalized(r['b'])}
                          for r in self.rows.values()))
        if old:
            check(old['provider']==provider)
            if (aid,bid)==(old['bId'],old['aId']):
                aid,bid = bid,aid
                a,b = b,a
                winner = {'a':'b','b':'a'}.get(winner,winner)
            if provider=='BoxingScene' and {a,b}=={old['a'],old['b']} and any(
                    i.startswith('bx-name-') for i in (aid,bid,old['aId'],old['bId'])):
                if a==old['b']:
                    winner={'a':'b','b':'a'}.get(winner,winner)
                aid,bid=old['aId'],old['bId']
            check((aid,bid)==(old['aId'],old['bId']))
            a,b=old['a'],old['b']
            if old['status']=='completed':
                check(status=='completed' and (old.get('winner') is None or winner==old['winner']))
                check(old['date']==str(local))
            if old['status']=='live' and status=='scheduled':
                return
        if country=='US':country='USA'
        row = dict(id=key,provider=provider,source=source,checkedAt=iso(stamp),country=country or 'World',
                   competition=competition,date=str(local),start=kickoff,status=status,
                   a=a,b=b,aId=aid,bId=bid,score=None,winner=winner,season=str(local.year))
        row.update({k:v for k,v in extra.items() if v})
        if old:
            if 'quotes' in old:row['quotes']=old['quotes']
            if old.get('start')==row.get('start'):
                for k in ('method','methodSource','methodCheckedAt','aCountry','bCountry','aRecord','bRecord','eventId'):
                    if k in old and k not in row:row[k]=old[k]
        self.rows[key] = row
        self.seen.add(key)

    def save(self):
        if not self.seen:
            print(self.sport,'no verified updates; retaining prior archive',self.errors[:2],flush=True)
            if not self.rows or not self.errors or not any(t>time.time() for t in self.pauses.values()):
                return bool(self.rows)
            doc = dict(self.previous)
        else:
            rows = sorted(self.rows.values(),key=lambda r:(r['date'],r['start'] or '',r['id']))
            doc = dict(sport=self.sport,matches=rows,checkedAt=iso(now()),lastRun=dict(
                accepted=len(self.seen),unavailable=len(self.errors)))
        if self.retry>time.time():
            doc['retryAfter']=iso(datetime.fromtimestamp(self.retry,UTC))
        doc['providerBackoff']={k:v for k,v in self.pauses.items() if v>time.time()}
        payload=gzip.compress(json.dumps(doc,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode(),mtime=0)
        check(len(payload)<=18_000_000)
        self.path.parent.mkdir(parents=True,exist_ok=True)
        tmp=self.path.with_suffix('.tmp')
        tmp.write_bytes(payload)
        os.replace(tmp,self.path)
        print(self.sport,len(self.rows),'events',len(self.seen),'observed',
              Counter(r['status'] for r in self.rows.values()),self.errors[:2],flush=True)
        return True


def mma(feed):
    season=now().year
    active=['ufc','pfl','lfa']
    names={'ufc':'UFC','pfl':'PFL','bellator':'Bellator','wec':'WEC','pride':'PRIDE','strikeforce':'Strikeforce',
           'affliction':'Affliction','ifl':'IFL','rfa':'RFA','dream':'DREAM','lfa':'LFA','ksw':'KSW','ofc':'ONE Championship'}
    work=[(lg,season) for lg in active]
    if now().month>=10:
        work.extend((lg,season+1) for lg in active)
    if feed.full:
        for lt,first,last in [('ufc',1993,season-1),('pfl',2018,season-1),('lfa',2017,season-1),('bellator',2009,2024),
                              ('strikeforce',2006,2013),('wec',2001,2010),('pride',1997,2007),
                              ('affliction',2008,2009),('ifl',2006,2008),('rfa',2012,2016),('dream',2008,2012)]:
            work.extend((lt,y) for y in range(last,first-1,-1))
    for league,year in work:
        url=ESPN+league+'/scoreboard?dates='+str(year)
        response=feed.read(url)
        if not response:
            continue
        body,stamp=response
        try:
            doc=json.loads(body)
            check(doc['leagues'][0]['slug']==league)
        except SKIP:
            continue
        for event in doc.get('events',[]):
            name=text(event.get('name'))
            competition=names[league]
            if league=='ufc' and "Contender Series" in name:
                competition="Dana White's Contender Series"
            for fight in event.get('competitions',[]):
                try:
                    check(name and fight['id'] and fight['timeValid'] is not False)
                    state=fight['status']['type']
                    status={'pre':'scheduled','post':'completed','in':'live'}[state['state']]
                    if 'CANCEL' in state['name']:status='cancelled'
                    if 'POSTPON' in state['name']:status='postponed'
                    players=fight['competitors']
                    check(len(players)==2 and all(c['type']=='athlete' for c in players))
                    people=[(c['id'],c['athlete']['displayName']) for c in players]
                    winner=None
                    if status=='completed':
                        check(state.get('completed') is True)
                        wins=[i for i,c in enumerate(players) if c.get('winner') is True]
                        if len(wins)==1:
                            winner='ab'[wins[0]]
                        elif 'draw' in str(state.get('detail')).lower():
                            winner='draw'
                        elif 'no contest' in str(state.get('detail')).lower():
                            winner='nc'
                    arena = fight.get('venue') or {}
                    weight = text((fight.get('type') or {}).get('abbreviation'))
                    rounds = fight['status'].get('period')
                    when=instant(fight['date'])
                    check(abs(year-when.year)<=1)
                    key='espn-'+league+'-'+identity(fight['id'])
                    feed.add(key,'ESPN',url,stamp,when,people,status,winner,
                             competition,text((arena.get('address') or {}).get('country')),venue=text(arena.get('fullName')),
                             round=str(rounds) if status=='completed' and rounds else None,stage=name,division=weight,
                             gender='Women' if weight.startswith('W ') else None,eventId=identity(event['id']))
                    row=feed.rows[key]
                    for side in ('a','b'):
                        athlete=next(p for p in players if str(p['id'])==row[side+'Id'])
                        country=text((athlete['athlete'].get('flag') or {}).get('alt'))
                        record=next((text(k.get('summary')) for k in athlete.get('records',[]) if k.get('name')=='overall'),None)
                        if country and country.lower() not in ('default','unknown','n/a'):row[side+'Country']=country
                        if record and re.fullmatch(r'\d+(-\d+){1,3}',record):row[side+'Record']=record
                except SKIP:
                    continue


    # Older ESPN cards can contain the same result under two different
    # competition IDs. Keep both when the outcome differs, e.g. the 1997
    # Sakuraba/Silveira no-contest and the actual rematch on the same card.
    existing={x['id'] for x in feed.previous.get('matches',[])}
    seen=set()
    for key in sorted(feed.rows,key=lambda k:(k not in existing,k)):
        r=feed.rows[key]
        if r['provider']!='ESPN':continue
        result=r.get('winner')
        signature=(r['date'],r.get('stage'),tuple(sorted((r['a'],r['b']))),r['status'],
                   r[result] if result in ('a','b') else result,r.get('round'))
        if key not in existing and signature in seen:
            feed.seen.discard(key)
            del feed.rows[key]
        seen.add(signature)


def one_links(body):
    return list(dict.fromkeys(re.findall(r'href="(https://www\.onefc\.com/events/[a-z0-9-]+/)"',body)))


def one_event(feed, url, body, stamp):
    head=re.search(r'data-timestamp="(\d{10})"\s+data-pattern="M j(?:, Y| \(D\) g:iA T)"[^>]*></div>\s*</div>\s*'
                   r'<div class="event-location">(.*?)</div>\s*<h3[^>]*>(.*?)</h3>',body,re.S)
    if not head:
        return
    venue,title=text(head[2]),text(head[3])
    country=next((c for city,c in (('Bangkok','Thailand'),('Tokyo','Japan'),('Saitama','Japan'),
            ('Singapore','Singapore'),('Denver','USA'),('Lumpinee','Thailand'),('Manila','Philippines'),
            ('Kuala Lumpur','Malaysia'),('Jakarta','Indonesia'),('Beijing','China'),('Shanghai','China'),
            ('Guangzhou','China'),('Lusail','Qatar'),('Yokohama','Japan'),('Macau','Macao'),
            ('Ho Chi Minh City','Vietnam')) if city in venue),'World')
    start = datetime.fromtimestamp(int(head[1]),UTC)
    series = 'ONE Championship'
    chunks = re.split(r'(?=<div class="(?:event-matchup\b|block-header is-minor))',body)
    for chunk in chunks:
        if chunk.startswith('<div class="block-header'):
            slot=re.search(r'<h3 class="title">\s*([^<]+)<div\s+data-timestamp="(\d{10})"',chunk)
            if slot:
                start=datetime.fromtimestamp(int(slot[2]),UTC)
                series=text(slot[1]) or 'ONE Championship'
            continue
        if not chunk.startswith('<div class="event-matchup'):
            continue
        try:
            division=text(re.search(r'<div class="title">(.*?)</div>',chunk,re.S)[1])
            if not re.search(r'\bMuay Thai\b',division,re.I):
                continue
            versus=re.search(r'<tr class="vs">(.*?)</tr>',chunk,re.S)[1]
            fighters=re.findall(r'<a href="https://www\.onefc\.com/athletes/([a-z0-9-]+)/"[^>]*>(.*?)</a>',versus,re.S)
            check(len(fighters)==2)
            wins=[]
            method=None
            for index,(slug,_) in enumerate(fighters,1):
                face=re.search(r'<a class="face face'+str(index)+r'" href="https://www\.onefc\.com/athletes/([a-z0-9-]+)/"[^>]*>(.*?)</a>',chunk,re.S)
                check(face and face[1]==slug)
                if 'is-win' in face[2] and re.search(r'<em>\s*WIN\s*</em>',face[2],re.I):
                    wins.append('ab'[index-1])
                    label=re.search(r'<span class="opacity-50 d-none[^"]*">(.*?)</span>',face[2],re.S)
                    if label:method=text(label[1])
            winner=None
            if len(wins)==1:
                winner=wins[0]
            elif re.search(r'<em>\s*DRAW\s*</em>',chunk,re.I):
                winner='draw'
            elif re.search(r'<em>\s*(?:NO CONTEST|NC)\s*</em>',chunk,re.I):
                winner='nc'
            check(winner or start>stamp)
            status='completed' if winner else 'scheduled'
            competition=next((k for k in ('ONE Friday Fights','ONE Fight Night','ONE Samurai','The Inner Circle')
                              if k.lower() in series.lower()), 'ONE Championship')
            if competition=='ONE Championship':
                competition=next((k for k in ('ONE Friday Fights','ONE Fight Night','ONE Samurai','The Inner Circle')
                                  if k.lower() in title.lower()),competition)
            r=re.search(r'\(R(\d+)\)',method or '')
            bout='one-mt-'+digest(str(start.astimezone(THAI).date()),*sorted(s for s,n in fighters))
            feed.add(bout,'ONE Championship',url,stamp,start,fighters,status,winner,competition,country,
                     stage=title,venue=venue,division=division,method=re.sub(r'\s*\(R\d+\)','',method or ''),
                     round=r[1] if r else None,gender='Women' if 'women' in division.lower() else None)
            flags=re.search(r'<td>([^<]+)</td>\s*<th>Country</th>\s*<td>([^<]+)</td>',chunk)
            if flags:
                row=feed.rows[bout]
                for i,(slug,_) in enumerate(fighters,1):
                    if text(flags[i]):row[('a' if slug==row['aId'] else 'b')+'Country']=text(flags[i])
        except SKIP:
            continue


def card_priority(feed):
    # A single event page can include multiple bouts. Recheck its earliest
    # priority date before rotating other pages with the same request budget.
    today=now().astimezone(THAI).date()
    dates={str(today):0,str(today+timedelta(days=1)):1}
    ranks={}
    for row in feed.rows.values():
        if row['date'] in dates:
            url=row['source']
            ranks[url]=min(ranks.get(url,2),dates[row['date']])
    return dates,ranks

def prioritize_cards(links,work,ranks):
    priority=sorted((url for url in links if ranks.get(url,2)<2),key=ranks.get)
    return list(dict.fromkeys(priority+work))[:len(set(work))]

def muaythai(feed):
    home=feed.read(ONE)
    if not home:
        return
    links=one_links(home[0])
    recent=links[-12:]
    if feed.full:
        for index in range(2,39):
            more=feed.read(ONE+f'page/{index}/')
            if more:recent+=one_links(more[0])
        work=links[:13]+recent
    else:
        offset=(now().toordinal()*24+now().hour)*3%max(len(links),1)
        work=links[:6]+recent[:4]+(links+links)[offset:offset+3]
        _,ranks=card_priority(feed)
        work=prioritize_cards(links,work,ranks)
    for url in dict.fromkeys(work):
        response=feed.read(url)
        if not response:
            continue
        try:
            one_event(feed,url,*response)
        except SKIP:
            continue


def schema(body, kind):
    for raw in re.findall(r'<script type="application/ld\+json">(.*?)</script>',body,re.S):
        value=json.loads(raw)
        if isinstance(value,dict) and value.get('@type')==kind:
            return value
    raise ValueError('Missing public event data')


def boxing_card(feed, url, result, body, stamp):
    event=schema(body,'SportsEvent')
    check(event['sport']=='Boxing' and event['url']==url)
    location=event.get('location') or {}
    country=text((location.get('address') or {}).get('addressCountry'))
    when=instant(event['startDate']) if 'T' in event['startDate'] else date.fromisoformat(event['startDate'])
    stage=text(event.get('name'))
    if result:
        blocks=body.split('<div class="text-center!">')[1:]
    else:
        blocks=re.findall(r'<li class="text-zinc-300 font-medium">(.*?)</li>',body,re.S)
    for block in blocks:
        try:
            target=re.search(r'href="(/fights/[a-z0-9-]+)"',block)
            check(target)
            link_start=block.rfind('<a ',0,target.start())
            check(link_start>0)
            content=block[:link_start]
            people=re.findall(r'<a[^>]*href="/fighters/([a-z0-9-]+)"[^>]*>(.*?)</a>',content,re.S)
            # Some fighters have a visible name but no linked profile.
            # Keep the synthetic ID limited to this bout to avoid merging namesakes.
            if len(people)<2:
                names=re.search(r'card-title">(.*?)</div>',content,re.S)[1] if result else content
                pieces=re.split(r'<span class="(?:text-hoverRed|text-xs text-zinc-400)">(?:defeats|vs)</span>',names)
                check(len(pieces)==2)
                labels=[text(v) for v in pieces]
                check(all(labels))
                linked={text(n):code for code,n in people}
                people=[(linked.get(n,'bx-name-'+digest(target[1],n)),n) for n in labels]
            check(len(people)==2)
            method=rounds=winner=division=None
            if result:
                label=text(re.search(r'<div class="text-zinc-300 font-semibold[^"]*">(.*?)</div>',content,re.S)[1])
                decision=re.search(r'<span class="text-hoverRed">([^<]+)</span>',content)
                if decision and decision[1]=='defeats':
                    winner='a'
                elif 'draw' in label.lower():
                    winner='draw'
                elif 'no contest' in label.lower():
                    winner='nc'
                else:
                    continue
                match=re.fullmatch(r'(.+?) in round (\d+)',label,re.I)
                if match:method,rounds=match.groups()
                else:method=label
            else:
                check(re.search(r'>vs</span>',content))
                facts=re.search(r'data-bout-facts="">([^<]*)</p>',block)
                if facts:
                    match=re.search(r'(\d+) rounds?',facts[1])
                    if match:rounds=match[1]
                title=re.search(r'<p class="[^"]*text-hoverRed">([^<]+)</p>',block)
                if title:division=text(title[1])
            cards=re.findall(r'<span class="border [^"]+">(\d{1,3}-\d{1,3})</span>',content)
            if cards and method:
                method+=' · '+', '.join(cards)
            key='boxing-'+digest(target[1])
            # Keep published fighter order if the results page leads with
            # the winner. For recent cards, use the bout URL's native order.
            slug=target[1].split('/')[-1]
            if slug.startswith(people[1][0]+'-vs-'+people[0][0]):
                people.reverse()
                if winner=='a':winner='b'
            feed.add(key,'BoxingScene',url,stamp,when,people,'completed' if result else 'scheduled',winner,
                     'Professional Boxing',country,stage=stage,venue=text(location.get('name')),method=method,
                     round=rounds,division=division,boutUrl=BOX+target[1])
        except SKIP:
            continue


def boxing(feed):
    work=[]
    dates,ranks=card_priority(feed)
    for route in ('results','schedule'):
        response=feed.read(BOX+'/'+route)
        if not response:
            continue
        try:
            listings=schema(response[0],'CollectionPage')['mainEntity']['itemListElement']
            urls=[]
            for r in listings:
                if r.get('sport')!='Boxing' or r.get('@type')!='SportsEvent':continue
                url=r.get('url','')
                if not re.fullmatch(r'https://www\.boxingscene\.com/events/[a-z0-9-]+',url):continue
                urls.append(url)
                try:
                    value=r['startDate']
                    day=instant(value).astimezone(THAI).date() if 'T' in value else date.fromisoformat(value)
                    ranks[url]=dates.get(str(day),2)
                except SKIP:pass
            if not feed.full and urls:
                offset=(now().toordinal()*24+now().hour)*2%len(urls)
                original=urls[:4]+(urls+urls)[offset:offset+2]
                urls=prioritize_cards(urls,original,ranks)
            work.extend((url,route=='results') for url in urls)
        except SKIP:
            continue
    visited=set()
    if not feed.full:work.sort(key=lambda item:ranks.get(item[0],2))
    for url,result in work:
        if url in visited:
            continue
        visited.add(url)
        response=feed.read(url)
        if not response:
            continue
        try:
            boxing_card(feed,url,result,*response)
        except SKIP:
            continue



def normalized(value):
    return ''.join(k for k in unicodedata.normalize('NFKD',value).lower() if k.isalnum())


def quote(feed,row,book,market,prices,phase,provider,url,stamp,line=None):
    if not book or book in ('Kalshi','Polymarket') or len(prices)!=2:
        return
    if not all(type(p) in (float,int) and 1<p<5000 for p in prices):
        return
    if phase=='pre' and (row['status']!='scheduled' or
            (instant(row['start'])<=stamp if row['start'] else date.fromisoformat(row['date'])<=stamp.date())):
        return
    quotes=row.setdefault('quotes',[])
    record=dict(book=book,market=market,prices=prices,provider=provider,source=url,
                checkedAt=iso(stamp),at=None,phase=phase)
    if line is not None:record['line']=line
    last=next((q for q in reversed(quotes) if all(q[k]==record[k] for k in ('book','provider','market','phase'))),None)
    if last and instant(last['checkedAt'])>=instant(record['checkedAt']):return
    if not last or last['prices']!=prices or last.get('line')!=line:
        quotes.append(record)
        feed.seen.add(row['id'])


def ufc_line(feed,row,url,body,stamp):
    if row['status'] not in ('completed','scheduled'):
        return
    for q in json.loads(body).get('items',[]):
        try:
            # Athlete order in the event is independent of away/home odds fields.
            checked={}
            for side in ('homeAthleteOdds','awayAthleteOdds'):
                code=re.search(r'/mma/athletes/(\d+)(?:\?|$)',q[side]['athlete']['$ref'])[1]
                checked[code]=q[side]
            x,y=checked[row['aId']],checked[row['bId']]
            check(urlsplit(q['$ref']).path.startswith(urlsplit(url).path+'/'))
            book=text(q['provider']['name'])
            phases=[('open','open'),('close','close') if row['status']=='completed' else ('current','pre')]
            for key,phase in phases:
                a,b=x.get(key) or {},y.get(key) or {}
                def record(market,prices,line=None):
                    quote(feed,row,book,market,prices,phase,'ESPN',url,stamp,line)
                if a.get('moneyLine') and b.get('moneyLine'):
                    record('ha',[a['moneyLine']['decimal'],b['moneyLine']['decimal']])
                totals=q.get(key) or {}
                if totals.get('over') and totals.get('under') and totals.get('total'):
                    limit=float(totals['total']['alternateDisplayValue'])
                    if 0<limit<=5:
                        record('ou',[totals['over']['decimal'],totals['under']['decimal']],limit)
                if all(s.get('pointSpread') and s.get('spread') for s in (a,b)):
                    lines=[float(v['pointSpread']['alternateDisplayValue']) for v in (a,b)]
                    if lines[0]==-lines[1] and abs(lines[0])<100:
                        record('ah',[a['spread']['decimal'],b['spread']['decimal']],lines[0])
        except SKIP:
            continue


def ufc_prices(feed):
    pending=[r for r in feed.rows.values() if r.get('eventId') and r['id'].startswith('espn-ufc-')]
    future=sorted((r for r in pending if r['status']=='scheduled'),key=lambda r:r['start'])
    past=sorted((r for r in pending if r['status']=='completed' and not r.get('method')),
                key=lambda r:r['start'],reverse=True)
    if not feed.full:
        offset=(now().toordinal()*24+now().hour)*7%max(len(future),1)
        future=(future+future)[offset:offset+7]
    archive=past[:72 if feed.full else 3]
    if feed.full:
        # Verify same-day rematches explicitly, even in older seasons.
        fights=Counter((r['date'],frozenset((r['aId'],r['bId']))) for r in pending)
        archive+=[r for r in past[72:] if fights[r['date'],frozenset((r['aId'],r['bId']))]>1]
    for row in future+archive:
        root=CORE+identity(row['eventId'])+'/competitions/'+identity(row['id'].split('-')[-1])
        response=feed.read(root+'/odds')
        if response:
            try:ufc_line(feed,row,root+'/odds',*response)
            except SKIP:pass
        if row['status']=='completed':
            response=feed.read(root+'/status')
            if response:
                try:
                    obj=json.loads(response[0])
                    check(obj['type']['completed'] is True and urlsplit(obj['$ref']).path==urlsplit(root+'/status').path)
                    method=text(obj['result']['displayName'])
                    check(method)
                    row.update(method=method,methodSource=root+'/status',methodCheckedAt=iso(response[1]))
                    feed.seen.add(row['id'])
                except SKIP:
                    continue


def public_lines(feed,url,body,stamp,archive_day=None,index=None):
    # Match only unique, exact fighter pairs on the stated event day.
    # The first and second rows use an explicit sportsbook and matchup ID.
    archived=archive_day is not None or url.startswith(PBO+'events/')
    if index is None:
        index={}
        for row in feed.rows.values():
            if row['status']!=('completed' if archived else 'scheduled'):
                continue
            key=frozenset((normalized(row['a']),normalized(row['b'])))
            if len(key)==2:index.setdefault(key,[]).append(row)
    for chunk in body.split('<div class="table-header">')[1:]:
        try:
            if url.startswith(PBO):
                event_day=date.fromisoformat(re.search(r'href="/events/(\d{4}-\d\d-\d\d)-\d+"',chunk[:500])[1])
                if archived:check(url.startswith(PBO+'events/'+str(event_day)+'-'))
            elif archive_day:
                check(chunk.startswith('<a href="/'+url[len(BFO):]+'"'))
                event_day=archive_day
            else:
                value=text(re.search(r'class="table-header-date">([^<]+)',chunk[:650])[1])
                value=re.sub(r'(?<=\d)(st|nd|rd|th)\b','',value)
                event_day=datetime.strptime(value+' '+str(stamp.year),'%B %d %Y').date()
                if event_day<stamp.date()-timedelta(days=1):event_day=event_day.replace(year=stamp.year+1)
            table=re.search(r'<table class="odds-table">(.*?)</table>',chunk,re.S)[1]
            books={i:text(v) for i,v in re.findall(r'<th scope="col" data-b="(\d+)">(.*?)</th>',table,re.S)
                   if re.fullmatch(r'[\w .-]{2,36}',text(v))}
            pairs={}
            for tr in re.findall(r'<tr\b[^>]*>(.*?)</tr>',table,re.S):
                title=re.search(r'<span class="t-b-fcc">([^<]+)</span>',tr)
                if not title:continue
                name=normalized(text(title[1]))
                for book,side,i,amount in re.findall(
                        r'data-li="\[(\d+),([12]),(\d+)\]"><span id="oID\d+"[^>]*>([+-]\d+)</span>',tr):
                    price=public_price(amount)
                    if book not in books or not price:continue
                    sides=pairs.setdefault((book,i),{})
                    if side in sides:sides['duplicate']=True
                    else:sides[side]=name,price
            for (code,_),sides in pairs.items():
                if set(sides)!=set('12'):continue
                byname=dict(sides.values())
                if len(byname)!=2:continue
                matches=index.get(frozenset(byname),[])
                candidates=[r for r in matches if match_day(r,event_day)]
                if len(candidates)!=1:continue
                r=candidates[0]
                quote(feed,r,books[code],'ha',[byname[normalized(r[k])] for k in ('a','b')],
                      'archive' if archived else 'pre','Pro Boxing Odds' if url.startswith(PBO) else 'BestFightOdds',
                      url,stamp)
        except SKIP:
            continue



def past_index(feed):
    index={}
    for row in feed.rows.values():
        if row['status']!='completed':continue
        key=frozenset(normalized(row[k]) for k in 'ab')
        if len(key)==2:index.setdefault(key,[]).append(row)
    return index


def match_day(row,day):
    # Host calendar day can differ from UTC by one day at most, but only
    # when that exact event time falls on it in a real timezone.
    if not row.get('start'):return day==date.fromisoformat(row['date'])
    start=instant(row['start'])
    return (start-timedelta(hours=12)).date()<=day<=(start+timedelta(hours=14)).date()


def public_price(value):
    if not re.fullmatch(r'[+-]\d+',value) or abs(int(value))<100:return
    odds=int(value)
    return round(1+(odds/100 if odds>0 else -100/odds),5)


def career_prices(feed,url,body,stamp,index):
    """Import explicit Open and only unambiguous Closing range cells.
    A card date or observation time never substitutes for price issue time.
    """
    provider='Pro Boxing Odds' if url.startswith(PBO) else 'BestFightOdds'
    if not re.search(r'>Open</th>\s*<th[^>]*\bcolspan="3"[^>]*>Closing range</th>',body):return
    for chunk in body.split('<tr class="event-header item-mobile-only-row">')[1:]:
        try:
            header,rest=chunk.split('</tr>',1)
            event=re.search(r'<a href="(/events/[a-z0-9-]+)">(.+?)</a>([^<]*)</td>',header)
            check(event)
            shown=text(event[2] if url.startswith(PBO) else event[3])
            day=datetime.strptime(re.sub(r'(?<=\d)(st|nd|rd|th)\b','',shown),'%b %d %Y').date()
            if url.startswith(PBO):check(event[1].startswith('/events/'+str(day)+'-'))
            else:check((feed.sport=='muaythai')==event[1].startswith('/events/one-'))
            rows=re.findall(r'<tr(?: class="main-row")?><th class="oppcell"><a href="(/fighters/[\w-]+)">([^<]+)</a></td>(.*?)</tr>',rest,re.S)
            check(len(rows)==2 and url.endswith(rows[0][0]))
            outcomes={}
            for _,label,html_row in rows:
                cells=re.findall(r'<td class="moneyline"[^>]*>(.*?)</td>',html_row,re.S)
                check(len(cells)==3)
                outcomes[normalized(text(label))]=[public_price(text(v)) for v in cells]
            candidates=[r for r in index.get(frozenset(outcomes),()) if match_day(r,day)]
            check(len(candidates)==1)
            row=candidates[0]
            opening,lower,upper=zip(*(outcomes[normalized(row[k])] for k in 'ab'))
            if all(opening):
                quote(feed,row,provider+' · รวม','ha',list(opening),'open',provider,url,stamp)
            # Both ends of the displayed range must agree for each fighter.
            if lower==upper and all(lower):
                quote(feed,row,provider+' · รวม','ha',list(lower),'close',provider,url,stamp)
        except SKIP:
            continue


def profile_urls(root,body,day,index):
    paths={normalized(text(n)):root+slug for slug,n in re.findall(
        r'<a href="/(fighters/[a-z0-9-]+)"><span class="t-b-fcc">([^<]+)</span>',body)}
    for key,rows in index.items():
        if not key.issubset(paths):continue
        candidates=[r for r in rows if match_day(r,day)]
        if len(candidates)==1:
            yield paths[normalized(candidates[0]['a'])]


def rotate(values,n):
    if len(values)<=n:return values
    offset=(now().toordinal()*24+now().hour)*n%len(values)
    return (values+values)[offset:offset+n]


def market_boards(feed):
    """Use linked public event cards and rotate past profiles hourly."""
    root=PBO if feed.sport=='boxing' else BFO
    live=feed.read(root)
    if live:public_lines(feed,root,*live)
    index=past_index(feed)
    events=[]
    if root==PBO:
        response=feed.read(PBO+'archive')
        if not response:return
        for slug,day in re.findall(r'href="/(events/(\d{4}-\d{2}-\d{2})-\d+)"',response[0]):
            try:events.append((PBO+slug,date.fromisoformat(day)))
            except ValueError:continue
    else:
        response=feed.read(BFO+'sitemap-events.xml')
        if not response:return
        event_days={instant(r['start']).date() for r in feed.rows.values()
                    if r['status']=='completed' and r.get('start')}
        for slug,raw in re.findall(
                r'<loc>https://www\.bestfightodds\.com/events/([a-z0-9-]+)</loc>\s*<lastmod>(\d{4}-\d\d-\d\d)</lastmod>',response[0]):
            if feed.sport=='muaythai' and not slug.startswith('one-'):continue
            if feed.sport=='mma' and not slug.startswith(('ufc-','pfl-','lfa-','bellator-')):continue
            try:day=date.fromisoformat(raw)
            except ValueError:continue
            if not any(day+timedelta(days=n) in event_days for n in (0,1,-1)):continue
            events.append((BFO+'events/'+slug,day))
    events=list(dict.fromkeys(events))
    if feed.full:events=events[:125 if feed.sport=='muaythai' else 20]
    else:events=list(dict.fromkeys(events[:1]+rotate(events,1)))
    profiles=[]
    for url,day in events:
        response=feed.read(url)
        if not response:continue
        if root==BFO:
            # lastmod is only a discovery hint. Require the displayed day too.
            head=re.search(r'<div class="table-header"><a href="([^"]+)".{1,250}?class="table-header-date">([^<]+)',response[0])
            if not head or BFO+head[1].lstrip('/')!=url:continue
            shown=re.sub(r'(?<=\d)(st|nd|rd|th)\b','',text(head[2]))
            if shown!=day.strftime('%B ')+str(day.day):continue
        public_lines(feed,url,*response,archive_day=day,index=index)
        profiles.extend(profile_urls(root,response[0],day,index))
    profiles=list(dict.fromkeys(profiles))
    limit=150 if feed.sport=='muaythai' else 90
    for url in (profiles[:limit] if feed.full else rotate(profiles,4)):
        response=feed.read(url)
        if response:career_prices(feed,url,*response,index)


# Historical results table under "Professional boxing record". Read factual
# result fields only and keep the contributor/licence reference on each row.
BOXERS="""Oleksandr_Usyk Tyson_Fury Anthony_Joshua Deontay_Wilder Wladimir_Klitschko Vitali_Klitschko
Joseph_Parker Daniel_Dubois Fabio_Wardley Dillian_Whyte Andy_Ruiz_Jr. Lawrence_Okolie
David_Haye Zhilei_Zhang Filip_Hrgovi%C4%87 Joe_Joyce_(boxer) Artur_Beterbiev
Dmitry_Bivol Gilberto_Ram%C3%ADrez Canelo_%C3%81lvarez Gennady_Golovkin David_Benavidez
Caleb_Plant Jermall_Charlo Jermell_Charlo Errol_Spence_Jr. Terence_Crawford
Keith_Thurman Shakur_Stevenson Ryan_Garcia Gervonta_Davis Vasiliy_Lomachenko
Devin_Haney Te%C3%B3fimo_L%C3%B3pez Isaac_Cruz Jorge_Linares Roman_Gonzalez_(boxer)
Juan_Francisco_Estrada Naoya_Inoue Junto_Nakatani Kazuto_Ioka Kenshiro_Teraji
Takuma_Inoue Nonito_Donaire Boxing_career_of_Manny_Pacquiao Srisaket_Sor_Rungvisai
Khaosai_Galaxy Pongsaklek_Wonjongkam Knockout_CP_Freshmart Wanheng_Menayothin
Samart_Payakaroon Chatchai_Sasakul Veeraphol_Sahaprom Muhammad_Ali Mike_Tyson
George_Foreman Evander_Holyfield Lennox_Lewis Joe_Frazier Floyd_Mayweather_Jr.
Oscar_De_La_Hoya Sugar_Ray_Leonard Roberto_Dur%C3%A1n Marvin_Hagler Thomas_Hearns
Roy_Jones_Jr. Bernard_Hopkins Julio_C%C3%A9sar_Ch%C3%A1vez Juan_Manuel_M%C3%A1rquez
Marco_Antonio_Barrera Erik_Morales Ricky_Hatton Amir_Khan_(boxer) Chris_Eubank_Jr.
Joe_Calzaghe Carl_Froch Claressa_Shields Katie_Taylor Amanda_Serrano Chantelle_Cameron
Savannah_Marshall Mikaela_Mayer Alycia_Baumgardner Natasha_Jonas Lauren_Price
Skye_Nicolson Seniesa_Estrada Cecilia_Br%C3%A6khus Jessica_McCaskill Laila_Ali
Christy_Martin_(boxer) Nicola_Adams Delfine_Persoon Ramla_Ali Mary_Kom Caroline_Dubois_(boxer)
Ebanie_Bridges Nina_Hughes_(boxer) Jake_Paul Tommy_Fury""".split()

class ProRecord(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows=[]
        self.row=[]
        self.cell=None
        self.sup=False

    def handle_starttag(self,tag,attrs):
        if tag=='tr':self.row=[]
        if tag in ('td','th'):self.cell=[]
        if tag=='sup':self.sup=True

    def handle_endtag(self,tag):
        if tag=='sup':self.sup=False
        if tag in ('td','th') and self.cell is not None:
            self.row.append(text(''.join(self.cell)))
            self.cell=None
        if tag=='tr' and self.row:self.rows.append(self.row)

    def handle_data(self,value):
        if self.cell is not None and not self.sup:self.cell.append(value)


def local_date(value):
    value=re.sub(r'\bSept\b','Sep',value).replace('.','')
    for fmt in ('%d %b %Y','%d %B %Y','%b %d, %Y','%B %d, %Y'):
        try:
            return datetime.strptime(value,fmt).date()
        except ValueError:
            continue
    raise ValueError('Unrecognised date')


COUNTRIES=set('''USA England Mexico Scotland Wales Ireland Thailand Japan Germany Spain Canada Italy France
Australia Finland Philippines China Ukraine Argentina Russia Kazakhstan Denmark Hungary Cuba Poland
Indonesia Colombia Panama Brazil Belgium Sweden Netherlands Nicaragua Ghana Venezuela Monaco Switzerland
Austria Romania Turkey Uzbekistan Singapore Malaysia Croatia Guam Jamaica Ecuador Cambodia Nigeria Bahamas
Egypt Latvia Bulgaria Norway Gibraltar Zaire Curaçao Macao Samoa'''.split()) | {
    'South Korea','South Africa','Dominican Republic','Puerto Rico','Saudi Arabia','United Kingdom',
    'United Arab Emirates','Costa Rica','New Zealand','Northern Ireland','West Germany'}


def wiki_boxing(feed):
    offset=(now().toordinal()*24+now().hour)*2%len(BOXERS)
    names=BOXERS if feed.full else (BOXERS+BOXERS)[offset:offset+2]
    events={(x['date'],normalized(x[k])) for x in feed.rows.values() for k in ('a','b')}
    for slug in names:
        url=WIKI+slug
        response=feed.read(url)
        if not response:continue
        body,stamp=response
        section=body.split('id="Professional_boxing_record"',1)
        if len(section)!=2:continue
        name=unquote(slug).replace('_',' ').removesuffix(' (boxer)').removeprefix('Boxing career of ')
        for table in re.findall(r'<table\b.*?</table>',section[1].split('</section>',1)[0],re.S):
            if 'Opponent' not in table or 'Location' not in table:continue
            parser=ProRecord()
            parser.feed(table)
            header=None
            for cells in parser.rows:
                try:
                    if {'Opponent','Date','Result','Location','Type'}<=set(cells):
                        header=cells
                        continue
                    if not header:continue
                    fields=dict(zip(header,cells))
                    day=local_date(fields['Date'])
                    opponent=fields['Opponent']
                    win={'Win':'a','Loss':'b','Draw':'draw','NC':'nc'}[fields['Result']]
                    venue=fields['Location']
                    country=venue.rsplit(',',1)[-1].strip()
                    if country in ('U.S.','U.S','US','U.S.A.','United States'):country='USA'
                    if country not in COUNTRIES:country='World'
                    labels=[normalized(n) for n in (name,opponent)]
                    if any((str(day+timedelta(days=delta)),n) in events for n in labels for delta in (-1,0,1)):continue
                    key='wiki-box-'+digest(str(day),*sorted(labels))
                    pair=[('wp-'+digest(normalized(n)),n) for n in (name,opponent)]
                    rounds=next((v for k,v in fields.items() if k.startswith('Round')),None)
                    record=fields.get('Record','').replace('–','-')
                    feed.add(key,'Wikipedia',url,stamp,day,pair,'completed',win,'Professional Boxing',country,
                             venue=venue,method=fields['Type'],round=rounds,
                             aRecord=record if re.fullmatch(r'\d+(-\d+){1,3}',record) else None,
                             credit='Wikipedia contributors · CC BY-SA 4.0')
                    events.update((str(day),n) for n in labels)
                except SKIP:
                    continue
            if header:break


def run(sport,full):
    feed=Collector(sport,full)
    {'mma':mma,'boxing':boxing,'muaythai':muaythai}[sport](feed)
    if sport=='boxing':wiki_boxing(feed)
    market_boards(feed)
    if sport=='mma':
        ufc_prices(feed)
    return feed.save()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    group=parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--refresh',action='store_true')
    group.add_argument('--backfill',action='store_true')
    args=parser.parse_args()
    # Honor the longer stored cooldown before starting either concurrent
    # reader of the shared archive.
    global BFO_PAUSE
    BFO_SHARED.clear()
    for sport in ('mma','muaythai'):
        try:
            saved=archive(OUT/('EX-'+sport+'.json.gz'))
            BFO_PAUSE=max(BFO_PAUSE,saved.get('providerBackoff',{}).get(urlsplit(BFO).hostname,0))
        except (OSError,ValueError,TypeError,EOFError,AttributeError):
            # Keep the unaffected collectors running even after local damage.
            BFO_PAUSE=max(BFO_PAUSE,time.time()+60)
    # Shared BFO reads are serialized separately by Collector.read.
    with ThreadPoolExecutor(max_workers=3) as executor:
        tasks={executor.submit(run,s,args.backfill):s for s in ('mma','boxing','muaythai')}
        valid=0
        for task,sport in tasks.items():
            try:
                valid+=bool(task.result())
            except Exception as exc:
                print('Retained combat archive',sport,type(exc).__name__,flush=True)
    if not valid:
        raise SystemExit('No verified combat archive available')


if __name__=='__main__':
    main()
