"""Refresh the public UFC, ONE and professional boxing archives.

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
import re
import time
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'dist/center-feeds'
UTC = timezone.utc
THAI = timezone(timedelta(hours=7))
ESPN = 'https://site.api.espn.com/apis/site/v2/sports/mma/'
ONE = 'https://www.onefc.com/events/'
BOX = 'https://www.boxingscene.com'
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
        self.seen, self.errors = set(), []
        self.deadline = time.monotonic() + (360 if full else 65)
        self.host = urlsplit({'mma':ESPN,'muaythai':ONE,'boxing':BOX}[sport]).hostname
        self.retry = 0
        policy = ROOT / 'data/sports-source-backoff.json'
        if policy.exists():
            self.retry = json.loads(policy.read_bytes()).get(self.host,{}).get('retryAfter',0)
        if self.previous.get('retryAfter'):
            self.retry = max(self.retry,instant(self.previous['retryAfter']).timestamp())

    def read(self, url):
        if time.monotonic() > self.deadline or self.retry>time.time():
            return
        check(url.startswith('https://'+self.host+'/'))
        try:
            req = Request(url,headers={'User-Agent':'Rallybook/1.0'})
            with urlopen(req,timeout=9) as response:
                check(response.geturl().startswith('https://'+self.host+'/'))
                raw = response.read(12_000_001)
                check(len(raw)<=12_000_000)
                return raw.decode('utf-8'),now()
        except (OSError,ValueError) as ex:
            self.errors.append([url,type(ex).__name__,getattr(ex,'code',None)])
            if isinstance(ex,HTTPError) and ex.code in (401,403,429):
                self.retry = time.time()+3600
                retry = ex.headers.get('Retry-After','') if ex.headers else ''
                try:
                    until = time.time()+int(retry) if re.fullmatch(r'\d{1,9}',retry) else parsedate_to_datetime(retry).timestamp()
                    self.retry = max(self.retry,until)
                except SKIP:
                    pass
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
        row = dict(id=key,provider=provider,source=source,checkedAt=iso(stamp),country=country or 'World',
                   competition=competition,date=str(local),start=kickoff,status=status,
                   a=a,b=b,aId=aid,bId=bid,score=None,winner=winner,season=str(local.year))
        row.update({k:v for k,v in extra.items() if v})
        self.rows[key] = row
        self.seen.add(key)

    def save(self):
        if not self.seen:
            print(self.sport,'no verified updates; retaining prior archive',self.errors[:2],flush=True)
            if not self.rows or not self.errors or self.retry<=time.time():
                return bool(self.rows)
            doc = dict(self.previous)
        else:
            rows = sorted(self.rows.values(),key=lambda r:(r['date'],r['start'] or '',r['id']))
            doc = dict(sport=self.sport,matches=rows,checkedAt=iso(now()),lastRun=dict(
                accepted=len(self.seen),unavailable=len(self.errors)))
        if self.retry>time.time():
            doc['retryAfter']=iso(datetime.fromtimestamp(self.retry,UTC))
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
    active=['ufc','pfl']
    names={'ufc':'UFC','pfl':'PFL','bellator':'Bellator'}
    work=[(lg,season) for lg in active]
    if now().month>=10:
        work.extend((lg,season+1) for lg in active)
    if feed.full:
        work.extend(('ufc',y) for y in range(season-1,max(2014,season-12),-1))
        work.extend(('pfl',y) for y in range(season-1,max(2020,season-6),-1))
        work.extend(('bellator',y) for y in range(2024,2018,-1))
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
                    feed.add('espn-'+league+'-'+identity(fight['id']),'ESPN',url,stamp,when,people,status,winner,
                             competition,text((arena.get('address') or {}).get('country')),venue=text(arena.get('fullName')),
                             round=str(rounds) if status=='completed' and rounds else None,stage=name,division=weight,
                             gender='Women' if weight.startswith('W ') else None)
                except SKIP:
                    continue


def one_links(body):
    return list(dict.fromkeys(re.findall(r'href="(https://www\.onefc\.com/events/[a-z0-9-]+/)"',body)))


def one_event(feed, url, body, stamp):
    head=re.search(r'data-timestamp="(\d{10})"\s+data-pattern="M j(?:, Y| \(D\) g:iA T)"[^>]*></div>\s*</div>\s*'
                   r'<div class="event-location">(.*?)</div>\s*<h3[^>]*>(.*?)</h3>',body,re.S)
    if not head:
        return
    venue,title=text(head[2]),text(head[3])
    country=next((c for city,c in (('Bangkok','Thailand'),('Tokyo','Japan'),('Saitama','Japan'),
            ('Singapore','Singapore'),('Denver','USA'),('Lumpinee','Thailand')) if city in venue),'World')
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
        except SKIP:
            continue


def muaythai(feed):
    home=feed.read(ONE)
    if not home:
        return
    links=one_links(home[0])
    recent=links[-12:]
    if feed.full:
        for index in range(2,10):
            more=feed.read(ONE+f'page/{index}/')
            if more:recent+=one_links(more[0])
        work=links[:13]+recent
    else:
        offset=(now().toordinal()*24+now().hour)*3%max(len(links),1)
        work=links[:6]+recent[:4]+(links+links)[offset:offset+3]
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
    for route in ('results','schedule'):
        response=feed.read(BOX+'/'+route)
        if not response:
            continue
        try:
            listings=schema(response[0],'CollectionPage')['mainEntity']['itemListElement']
            urls=[r['url'] for r in listings if r.get('sport')=='Boxing' and r.get('@type')=='SportsEvent'
                  and re.fullmatch(r'https://www\.boxingscene\.com/events/[a-z0-9-]+',r.get('url',''))]
            if not feed.full and urls:
                offset=(now().toordinal()*24+now().hour)*2%len(urls)
                urls=urls[:4]+(urls+urls)[offset:offset+2]
            work.extend((url,route=='results') for url in urls)
        except SKIP:
            continue
    visited=set()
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


def run(sport,full):
    feed=Collector(sport,full)
    {'mma':mma,'boxing':boxing,'muaythai':muaythai}[sport](feed)
    return feed.save()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    group=parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--refresh',action='store_true')
    group.add_argument('--backfill',action='store_true')
    args=parser.parse_args()
    # Each archive has one distinct provider with sequential page requests.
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
