"""Public chess broadcasts and archives, UEFA and Polish futsal, Snooker.org.

The three collectors contact separate providers. Archive rows are never dropped
on a timeout, partial response, unavailable source, or changed participant IDs.
"""
import argparse
import runpy
from collections import Counter
import hashlib
from io import BytesIO
from zipfile import ZipFile, BadZipFile
from zoneinfo import ZoneInfo
from datetime import datetime, timedelta, timezone, date
from email.utils import parsedate_to_datetime
from html import unescape
import gzip
import json
from pathlib import Path
import re
import tempfile
import time
import unicodedata
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'dist/center-feeds'
BKK = timezone(timedelta(hours=7))
UTC = timezone.utc
HOST = {'futsal':'match.uefa.com', 'snooker':'www.snooker.org', 'chess':'lichess.org'}
HOST.update(predictionEvents='gamma-api.polymarket.com',predictionHistory='data-api.polymarket.com')
HOST.update(chessBook='1xbet.com')
HOST.update(fideTimes='worldrapidandblitz.fide.com',fideResults='results.fide.com')
HOST.update(twic='theweekinchess.com',poland='www.futsalekstraklasa.pl')
MAX_BYTES = 10_000_000


def now():
    return datetime.now(UTC)


def iso(when):
    return when.astimezone(UTC).isoformat(timespec='seconds').replace('+00:00', 'Z')


def instant(text):
    dt = datetime.fromisoformat(text.replace('Z', '+00:00'))
    if dt.tzinfo is None:
        raise ValueError('missing timezone')
    return dt


def day(when):
    return when.astimezone(BKK).date().isoformat()


def tidy(value):
    return ' '.join(str(value or '').split()).strip()


def valid_name(value):
    return bool(value and len(value) <= 150 and value.lower() not in
                ('bye', '?', 'unknown', 'tba', 'tbd', '-', 'player', 'white', 'black',
                 '__proto__', 'prototype', 'constructor') and not re.match(r'(?:winner|loser) (?:of|match)', value, re.I))


def result(score):
    if score is not None:
        return 'draw' if score[0] == score[1] else 'a' if score[0] > score[1] else 'b'


def pair(values):
    if isinstance(values, (list, tuple)) and len(values) == 2 and all(re.fullmatch(r'\d{1,3}', str(n)) for n in values):
        return list(map(int, values))


def read(path):
    with gzip.open(path, 'rt', encoding='utf8') as f:
        return json.load(f)


def write(path, doc):
    raw = json.dumps(doc, ensure_ascii=False, separators=(',', ':'), sort_keys=True).encode()
    body = gzip.compress(raw, compresslevel=6, mtime=0)
    if len(body) > MAX_BYTES:
        raise ValueError('archive exceeds size budget')
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(body)
    pending = Path(tmp.name)
    pending.chmod(0o644)
    pending.replace(path)


class Reader:
    """Serial, rate-limited calls with per-host backoff persisted across runs."""
    def __init__(self, sport, previous, policy, deadline):
        self.host = HOST[sport]
        self.retry = max(float(policy.get(self.host, {}).get('retryAfter', 0)),
                         float(previous.get('retryAfter', 0)))
        self.deadline = deadline
        self.attempts = self.successes = 0
        self.last = 0

    def allowed(self):
        return self.retry <= time.time() and self.deadline-time.monotonic() > 2

    def get(self, url):
        if not self.allowed():
            return
        if not url.startswith('https://'+self.host+'/'):
            raise ValueError('unexpected source')
        time.sleep(max(0, self.last+(1.5 if self.host=='lichess.org' else .55)-time.monotonic()))
        try:
            self.attempts += 1
            req = Request(url, headers={'User-Agent':'Rallybook/1.0 (sports results archive)'})
            with urlopen(req, timeout=max(1, min(8, self.deadline-time.monotonic()))) as response:
                resolved=urlsplit(response.geturl())
                # Public listing redirects from the book itself may point to
                # its regional site. Never retry against a different endpoint.
                routed=(self.host=='1xbet.com' and resolved.hostname=='1xlite-3808.pro'
                        and resolved.path==urlsplit(url).path)
                if response.status!=200 or resolved.scheme!='https' or (resolved.hostname!=self.host and not routed):
                    raise ValueError('unexpected response')
                raw = response.read(MAX_BYTES+1)
                if len(raw) > MAX_BYTES or not raw:
                    raise ValueError('invalid response size')
            self.successes += 1
            return raw
        except HTTPError as exc:
            if exc.code in (401, 403, 429, 451, 503):
                delay = 3600 if exc.code in (429, 503) else 21600
                retry = exc.headers.get('Retry-After', '')
                try:
                    delay = max(delay, int(retry) if retry.isdigit() else parsedate_to_datetime(retry).timestamp()-time.time())
                except (TypeError, ValueError, OverflowError):
                    pass
                self.retry = int(time.time()+delay+1)
            print(self.host, 'HTTP', exc.code, flush=True)
        except (OSError, ValueError) as exc:
            print(self.host, type(exc).__name__, flush=True)
        finally:
            self.last = time.monotonic()


def prior_rows(sport):
    """Use only retained local snapshots of the old daily archive."""
    for path in sorted((ROOT/'dist/sports-extra'/sport).glob('????-??-??.json.gz')):
        for m in read(path)['matches']:
            score = pair(m.get('score')) if m['status'] == 'completed' else None
            status = 'unconfirmed' if m['status'] == 'completed' and score is None else m['status']
            row = {k:m[k] for k in ('id','provider','source','checkedAt','competition','country',
                                      'date','start','a','b','aId','bId','gender','season','round',
                                      'prices','priceInfo') if m.get(k)}
            row.update(status=status, score=score, winner=result(score))
            periods = m.get('periodScores')
            if score and periods and len(periods)==2 and len(periods[0])==len(periods[1]) and periods[0]:
                parts = [pair(v) for v in zip(*periods)]
                if all(parts):
                    row['periods'] = parts
            yield row


# The older board shortens several UEFA and Snooker.org names. Match only
# complete pairs in the same event, never infer identity from the score alone.
def key(value):
    text = re.sub('[^a-z0-9]', '', unicodedata.normalize('NFKD', value).casefold())
    return {'sportingcp':'sporting','tfkbeitar':'fkbeitar','futsalclubsemey':'semey',
            'fchitkyiv':'hitkiev','l84torino':'l84','barca':'barcelona',
            'sportinganderlecht':'anderlecht','elpozomurcia':'murcia',
            'markjwilliams':'markwilliams','floriannussle':'floriannuessle',
            'cheungkawai':'kawaicheung','gaoyang':'yanggao','martinodonnell':'martinodonnel',
            'ttirapongpaiboon':'tirapongpaiboonthanawat','tomford':'thomasford',
            'alicarter':'allistercarter','ishpreetsinghchadha':'ishpreetchadha',
            'liuyang':'yangliu','jamieclarke':'jamierhysclarke',
            'michalszubarczyk':'michalszubarcyzk',
            'ukchampionshipqual':'ukchampionship','uefafutsalchampionsleague':'uefachampionsleague'}.get(text, text)


def match_key(m):
    if m['competition'].startswith(FIDE_RAPID) and m.get('aId') and m.get('bId'):
        return m['competition'],m.get('round'),m['aId'],m['bId']
    return (key(m['competition']), *sorted((key(m['a']), key(m['b']))))


def merge(rows, fresh, index, initial=False):
    uid = fresh['id']
    old = rows.get(uid)
    if old and (old['provider']!=fresh['provider'] or
                (old['a'],old['b']) != (fresh['a'],fresh['b'])):
        return
    if not old and fresh['provider']=='Lichess' and fresh['competition'].startswith(FIDE_RAPID):
        # A second relay may use a different board URL and player spelling.
        # Keep the organizer's row instead of inserting another pairing.
        if not fresh.get('aId') or not fresh.get('bId') or index.get(match_key(fresh)):
            return
    if not old and fresh['provider'] != 'Lichess':
        candidates = [rows[i] for i in index.get(match_key(fresh), ())
                      if (rows[i]['provider']=='Scores24' or rows[i].get('sourceId')==uid) and
                      abs((date.fromisoformat(rows[i]['date'])-date.fromisoformat(fresh['date'])).days)<=1]
        if len(candidates)==1:
            old = candidates[0]
            fresh['sourceId']=uid
            uid = old['id']
            if key(old['a']) != key(fresh['a']):
                fresh = {**fresh, 'aId':fresh['bId'], 'bId':fresh['aId']}
                if fresh['score'] is not None:
                    fresh['score'] = list(reversed(fresh['score']))
                    fresh['winner'] = result(fresh['score'])
                if fresh.get('periods'):
                    fresh['periods'] = [p[::-1] for p in fresh['periods']]
                fresh.pop('homeAwayVerified', None)
            fresh.update(id=uid, a=old['a'], b=old['b'])
    if old:
        # Once published, the provider is part of the immutable identity.
        if old['provider']!=fresh['provider'] and not initial:
            return
        if old['status']=='completed':
            if old.get('score')!=fresh.get('score') or old.get('winner')!=fresh.get('winner'):
                return
            if old['provider']=='Scores24':
                return
        if old.get('aId') and fresh.get('aId') and old['provider']==fresh['provider'] and (
                old['aId'],old.get('bId'))!=(fresh['aId'],fresh.get('bId')):
            return
        if old.get('start') and not fresh.get('start'):
            fresh.update(start=old['start'],date=old['date'])
        if old.get('periods') and not fresh.get('periods'):
            fresh['periods']=old['periods']
        for k in ('quotes','predictionMarkets','lineups','substitutes','lineupsSource','lineupsCheckedAt','lineupsTried'):
            if k in old:
                fresh[k]=old[k]
    rows[uid] = fresh
    index.setdefault(match_key(fresh),set()).add(uid)


def translated(obj, field='name'):
    return tidy((obj or {}).get('translations',{}).get(field,{}).get('EN'))


COMPETITIONS = {'38':('FFWC','futsalworldcup'), '5':('FEURO','futsaleuro'), '27':('UFCL','uefafutsalchampionsleague'),
                '2017':('WFEURO','womensfutsaleuro'), '2018':('FU19','futsalunder19')}


def uefa_row(m, cid, season, checked):
    tag, league = COMPETITIONS[cid]
    comp = m['competition']
    if comp['code'] != tag or str(comp['id']) != cid or str(m['seasonYear']) != str(season):
        return
    sides = [m['homeTeam'],m['awayTeam']]
    if any(t.get('isPlaceHolder') or not valid_name(t.get('internationalName')) for t in sides):
        return
    a,b = sides
    if a['id']==b['id'] or not str(m['id']).isdigit():
        return
    kickoff = m['kickOffTime']
    start = instant(kickoff['dateTime']) if kickoff.get('dateTime') else None
    dt = day(start) if start else date.fromisoformat(kickoff['date']).isoformat()
    status = {'FINISHED':'completed','UPCOMING':'scheduled','LIVE':'live','POSTPONED':'postponed',
              'CANCELLED':'cancelled'}.get(m['status'],'unconfirmed')
    total = (m.get('score') or {}).get('total',{})
    score = pair([total.get('home'),total.get('away')]) if status in ('completed','live') else None
    if status=='completed' and (not score or (start and start>checked)):
        return
    when = (m.get('winner') or {}).get('match', {})
    w = result(score) if status=='completed' else None
    # A shootout decides the winner even when the match total is tied.
    if w=='draw' and when.get('reason') in ('WIN_PENALTY','WIN_PENALTIES','WIN_SHOOTOUT'):
        wid = when.get('team',{}).get('id')
        w = 'a' if wid==a['id'] else 'b' if wid==b['id'] else None
    stadium = m.get('stadium') or {}
    return dict(id='uefa-futsal-'+str(m['id']),provider='UEFA',
                source='https://www.uefa.com/'+league+'/match/'+str(m['id'])+'/',
                checkedAt=iso(checked),competition=('FIFA World Cup Qualification, UEFA' if cid=='38' and
                  m.get('competitionPhase')=='QUALIFYING' else translated(comp)),
                country='World' if cid=='38' and m.get('competitionPhase')!='QUALIFYING' else 'Europe',
                season=str(season),gender='Women' if cid=='2017' else 'Men',
                date=dt,start=iso(start) if start else None,
                a=a['internationalName'],b=b['internationalName'],aId=str(a['id']),bId=str(b['id']),
                score=score,winner=w,status=status,round=translated(m.get('round')),
                venue=translated(stadium),homeAwayVerified=True,
                stage=m.get('competitionPhase'),lineupAvailable=m.get('lineupStatus') in ('AVAILABLE','TACTICAL_AVAILABLE'))


def futsal(reader, backfill):
    year=now().year
    cycle=2026+4*((year-2026+3)//4)
    youth=year+int(year%2==0)
    years=[('38',cycle+2),('27',year+1),('2018',youth),('2017',youth),('5',cycle)]
    if now().month<=6 and not backfill:
        years.insert(0,('27',year))
    if backfill:
        years += [('27',y) for y in range(year,year-8,-1)]
        years += [('5',y) for y in [2022,2018,2016,2014,2012]]
        years += [('38',y) for y in [2024,2021,2016]]
        years += [('2018',y) for y in [2025,2023,2022,2019]]
        years += [('2017',y) for y in [2023,2022,2019]]
    for cid,sy in years:
        for offset in range(0,400 if backfill else 100,100):
            raw=reader.get(f'https://match.uefa.com/v5/matches?competitionId={cid}&seasonYear={sy}&limit=100&offset={offset}')
            if not raw:
                break
            items=json.loads(raw)
            if not isinstance(items,list):
                break
            checked=now()
            for m in items:
                try:
                    row=uefa_row(m,cid,sy,checked)
                    if row and row['competition']:
                        yield row
                except (KeyError, ValueError, TypeError, AttributeError):
                    continue
            if len(items)<100:
                break



def squad(raw, row):
    """Only attach the official field and bench when both sides and IDs match."""
    match = json.loads(raw)
    if (str(match.get('matchId')) != row['id'].split('-')[-1] or
            match.get('lineupStatus') not in ('AVAILABLE','TACTICAL_AVAILABLE')):
        return
    field,bench=[],[]
    ids=set()
    for side,identity in [('homeTeam','aId'),('awayTeam','bId')]:
        team=match[side]
        if str(team['team']['id'])!=row[identity] or len(team['field'])!=5:
            return
        for key,dest in [('field',field),('bench',bench)]:
            names=[]
            for entry in team.get(key,[]):
                person=entry['player']
                uid=str(person['id'])
                name=tidy(person.get('internationalName'))
                if not uid.isdigit() or uid in ids or not valid_name(name):
                    return
                ids.add(uid)
                names.append(name)
            dest.append(names)
    return field,bench


def enrich_uefa(reader, rows, backfill):
    candidates={}
    for r in rows.values():
        if (r['provider']=='UEFA' and r['status']=='completed' and
                r.get('lineupAvailable') and not r.get('lineups') and
                (not r.get('lineupsTried') or now()-instant(r['lineupsTried'])>timedelta(days=14))):
            candidates.setdefault(r['competition'],[]).append(r)
    for group in candidates.values():
        group.sort(key=lambda r:(r['date'][:4],r.get('round')=='Final',r['date']),reverse=True)
    # A small round-robin budget prevents a single large competition dominating.
    plan=[v[i] for i in range(32) for v in candidates.values() if i<len(v)]
    updated=0
    for r in plan[:78 if backfill else 4]:
        if not reader.allowed():
            break
        url='https://match.uefa.com/v5/matches/'+r['id'].split('-')[-1]+'/lineups'
        raw=reader.get(url)
        if not raw:
            continue
        r['lineupsTried']=iso(now())
        try:
            roster=squad(raw,r)
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
        if roster:
            r.update(lineups=roster[0],substitutes=roster[1],lineupsSource=url,
                     lineupsCheckedAt=r.pop('lineupsTried'))
            updated+=1
    print('UEFA starting fives confirmed',updated,flush=True)
    return updated


POLISH_URL='https://www.futsalekstraklasa.pl/terminarz'
POLISH_NAMES={
    'azs-us-katowice':'Katowice','bsf-abj-bochnia':'Bsf Bochnia','enea-red-dragons-pniewy':'Red Dragons Pniewy',
    'fc-reiter-torun':'Fc  Torun','futsal-swiecie':'Futsal Swiecie','gi-malepszy-leszno':'Malepszy Leszno',
    'jaxan-slask-wroclaw':'Wks Slask Wroclaw','kkf-motus-kazimierza-wielka':'Kazimierza Wielka',
    'rekord-bielsko-biala':'Rekord Bielsko-Biala','texom-eurobus-przemysl':'Przemyśl',
}


def poland(raw, checked):
    """Official league calendar, interpreted in Warsaw with DST, preserving undated times."""
    parts=re.split(r'<div id="round(\d+)"',raw.decode('utf8'))
    for rd,body in zip(parts[1::2],parts[2::2]):
        days=re.split(r'<data>(\d\d\.\d\d\.\d{4})</data>',body)
        for d,block in zip(days[1::2],days[2::2]):
            local=datetime.strptime(d,'%d.%m.%Y')
            # Existing Scores24 round snapshots include renamed teams and
            # postponed fixtures. Keep their identities through the overlap.
            if date(2026,11,26)<=local.date()<=date(2026,12,17):
                continue
            year=str(local.year-int(local.month<=6))
            for card in re.split(r'<div class="teams match-height-\d+">',block)[1:]:
                teams=re.findall(r'<a href="/zespol/([^"]+)"[^>]*?title="([^"]+)"',card)[:2]
                if len(teams)!=2:
                    continue
                (i,a),(j,b)=teams
                a,b=POLISH_NAMES.get(i,clean(a)),POLISH_NAMES.get(j,clean(b))
                if i==j or a==b or not valid_name(a) or not valid_name(b):
                    continue
                score=pair(re.findall(r'<span class="score">(\d+)</span>',card)[:2])
                clock=re.search(r'<div class="gameTime">([0-2]\d:[0-5]\d)</div>',card)
                start=datetime.strptime(d+' '+clock[1],'%d.%m.%Y %H:%M').replace(tzinfo=ZoneInfo('Europe/Warsaw')) if clock else None
                future=start>checked if start else local.date()>checked.astimezone(ZoneInfo('Europe/Warsaw')).date()
                if future:
                    score=None
                uid='fep-'+year+'-'+rd+'-'+hashlib.sha256((i+'|'+j).encode()).hexdigest()[:16]
                yield dict(id=uid,provider='Futsal Ekstraklasa',source=POLISH_URL+'#round'+rd,
                           checkedAt=iso(checked),competition='Ekstraklasa',country='Poland',
                           date=day(start) if start else local.date().isoformat(),start=iso(start) if start else None,
                           a=a,b=b,aId='fep-'+i,bId='fep-'+j,season=year,round=rd,homeAwayVerified=True,
                           status='completed' if score else 'scheduled' if future else 'unconfirmed',
                           score=score,winner=result(score))


def clean(text):
    return tidy(unescape(re.sub('<[^>]+>', '', text)))


def snooker_rows(raw, completed, checked):
    try:
        body=raw.decode('utf8')
    except UnicodeDecodeError:
        body=raw.decode('cp1252','replace')
    events = {eid:clean(title) for eid,title in re.findall(
        r'<a (?:class="title" )?href="/res/index.asp\?event=(\d+)">([^<]+?) \(', body)}
    # Results list timestamps are registration times. Only the upcoming page
    # supplies kickoffs. Keep the event day when a kickoff is unknown.
    for part in re.split(r'<tr\b[^>]*\boneonone\b[^>]*>', body)[1:]:
        line=part.split('</tr>',1)[0]
        event=re.search(r'\?event=(\d+)#r(\d+)"[^>]*>([^<]+)</a>',line)
        people=re.findall(r'\?player=(\d+)"[^>]*>([^<]+)</a>',line)
        stamp=re.search(r'>(\d{4}-\d\d-\d\d \d\d:\d\d:\d\dZ)<',line)
        if not event or event[1] not in events or len(people)!=2 or not stamp:
            continue
        (i,x),(j,y)=people
        a,b=clean(x),clean(y)
        if i==j or not valid_name(a) or not valid_name(b):
            continue
        name=events[event[1]]
        start=instant(stamp[1])
        score=None
        periods=[]
        if completed:
            score=pair(re.findall(r'<td class="(?:score\s+first-score|last-score)"[^>]*>\s*(\d+)\s*</td>',line))
            if not score or start>checked:
                continue
            if key(name)=='shootout':
                if score[0]==score[1]:
                    continue
                periods=[score]
                score=[int(score[0]>score[1]),int(score[1]>score[0])]
            else:
                frames=re.search(r'<p class="framescores">(.*?)</p>',part,re.S)
                if frames:
                    for frame in clean(frames[1]).split(','):
                        found=re.search(r'(\d{1,3})\s*-\s*(\d{1,3})',re.sub(r'\([^)]*\)','',frame))
                        if found:
                            periods.append(list(map(int,found.groups())))
                    if [sum(v[k]>v[1-k] for v in periods) for k in (0,1)]!=score:
                        periods=[]
        uid='snooker-org-'+event[1]+'-'+event[2]+'-'+'-'.join(sorted([i,j]))
        if name=='Shoot Out':
            name='Shoot-Out'
        row=dict(id=uid,provider='Snooker.org',source='https://www.snooker.org/res/index.asp?event='+event[1]+'#r'+event[2],
                 checkedAt=iso(checked),competition=name,country='World',date=day(start),
                 start=None if completed else iso(start),a=a,b=b,aId=i,bId=j,
                 status='completed' if completed else 'scheduled' if start>checked else 'unconfirmed',
                 score=score,winner=result(score),round=clean(event[3]))
        if completed:
            row['detail']='วันที่ลงผลตามเวลาไทย'
        row['season']=str(start.year-int(start.month<6))
        if periods:
            row['periods']=periods
        if 'women' in name.lower():
            row['gender']='Women'
        yield row


def snooker_events(raw):
    """Resolve event IDs from the public season selector; no numeric ID scans."""
    body=raw.decode('cp1252','replace')
    if 'select name="event"' not in body:
        return []
    menu=body.split('select name="event"',1)[1].split('</select>',1)[0]
    scored=[]
    for uid,text in re.findall(r'<option value="(\d+)"[^>]*>([^<]+?) \(',menu):
        title=clean(text).lower()
        if re.search(r'\b(?:group|grp|qual|qualifying)\b| - [a-z]{1,2}$',title):
            continue
        priority=0 if title in ('world championship','masters','uk championship','world seniors championship',
                                  "women's world championship",'players championship','british open',
                                  'german masters','welsh open','tour championship','world grand prix',
                                  'international championship','world open','english open','scottish open',
                                  'china open','wuhan open','shanghai masters','shoot out','champion of champions',
                                  'northern ireland open','hong kong masters','saudi arabia snooker masters') else 1
        scored.append((priority,uid))
    return [uid for _,uid in sorted(scored,key=lambda x:x[0])]


def snooker(reader,backfill):
    base='https://www.snooker.org/res/index.asp?template='
    raw=reader.get(base+'24')
    if raw:
        yield from snooker_rows(raw,False,now())
    latest=reader.get(base+'22')
    if not latest:
        return
    yield from snooker_rows(latest,True,now())
    if not backfill:
        return
    season=now().year-int(now().month<6)
    events=snooker_events(latest)[:29]
    for y,cap in [(season-1,28),(season-2,21),(season-3,8)]:
        raw=reader.get(base+'22&season='+str(y))
        if raw:
            events.extend(snooker_events(raw)[:cap])
    for uid in dict.fromkeys(events):
        if not reader.allowed():
            break
        raw=reader.get(base+'22&event='+uid)
        if raw:
            yield from snooker_rows(raw,True,now())


def player_name(pgn):
    if ',' in pgn:
        family,given=pgn.split(',',1)
        return tidy(given+' '+family)
    return tidy(pgn)


def chess_rows(raw,tour,rd,checked):
    start=datetime.fromtimestamp(rd['startsAt']/1000,UTC)
    info=tour.get('info') or {}
    location=tidy(info.get('location'))
    country=broadcast_country(tour)
    competition=tournament_title(tour)
    # Use only pairing metadata, never copy game notation or commentary.
    # Some relays carry an earlier PGN setup date. The event's published
    # round start is the time reference shared by all boards.
    for game in re.split(r'(?m)(?=^\[Event ")',raw.decode('utf8')):
        props=dict(re.findall(r'(?m)^\[(\w+) "([^"\r\n]*)"\]',game))
        link=props.get('GameURL','')
        if not re.fullmatch(r'https://lichess\.org/broadcast/[a-zA-Z0-9_-]+/[a-zA-Z0-9_-]+/'+rd['id']+r'/[a-zA-Z0-9]{8}',link):
            continue
        a,b=[player_name(props.get(side,'')) for side in ('White','Black')]
        if not valid_name(a) or not valid_name(b) or a==b:
            continue
        score={'1-0':[1,0],'0-1':[0,1],'1/2-1/2':[0.5,0.5]}.get(props.get('Result'))
        if score is not None and start>checked:
            continue
        status=('completed' if score is not None else 'scheduled' if start>checked else
                'live' if not rd.get('finished') and props.get('Result')=='*'
                and checked-start<timedelta(hours=7) and re.search(r'(?m)^1\.\s*\S+',game) else 'unconfirmed')
        row=dict(id='lichess-'+rd['id']+'-'+link.rsplit('/',1)[1],provider='Lichess',source=link,
                 checkedAt=iso(checked),competition=competition,country=country,date=day(start),
                 start=iso(start),a=a,b=b,status=status,score=score,winner=result(score),
                 season=str(start.year),round=rd['name'],venue=location,
                 detail='ฝ่าย A เดินหมากขาว · ฝ่าย B เดินหมากดำ · เวลาเริ่มรอบตามกำหนด')
        if info.get('tc'):
            row['method']=tidy(info['tc'])
        if re.search(r'\bwomen\b',competition,re.I):
            row['gender']='Women'
        if all(re.fullmatch(r'[1-9]\d{0,11}',props.get(side+'FideId','')) for side in ('White','Black')):
            row.update(aId='fide-'+props['WhiteFideId'],bId='fide-'+props['BlackFideId'])
            if row['aId']==row['bId']:
                continue
        ratings=[props.get(side+'Elo','') for side in ('White','Black')]
        if all(x.isdigit() and 100<=int(x)<=4000 for x in ratings):
            row['stats']={'Elo':list(map(int,ratings))}
        yield row


# The tournament organizer publishes round times in Istanbul local time. No
# schedules are synthesized from previous boards or broadcast check times.
FIDE_RAPID='FIDE World Rapid & Blitz Championships 2026 | Rapid | '
FIDE_TIMES='https://worldrapidandblitz.fide.com/schedule'
FIDE_RESULTS='https://results.fide.com/wrbc2026/resultswrbc2026.php?section='


def rapid_times(raw):
    result={}
    for day_text,table in re.findall(r'<caption>Rapid · (\d+ December 2026)</caption>(.*?)</table>',raw.decode('utf8'),re.S):
        for clock,op,women in re.findall(r'<th scope="row">([0-9:]+ [ap]m)</th><td[^>]*>([^<]*)</td><td[^>]*>([^<]*)</td>',table):
            when=datetime.strptime(day_text+' '+clock,'%d %B %Y %I:%M %p').replace(tzinfo=ZoneInfo('Europe/Istanbul'))
            for event,rd in [('Women',women),('Open',op)]:
                if re.fullmatch('Round [0-9]+',rd):
                    result[event,rd]=when
    return result


def fide_cells(table):
    body=table.split('<tbody>',1)[1]
    return [list(map(clean,re.findall(r'<td[^>]*>(.*?)</td>',tr,re.S))) for tr in re.split('<tr>',body,flags=re.I)[1:]]


def rapid_data(raw,section,event,clock,existing,checked):
    """Join published event serials to known participants, requiring an unambiguous FIDE ID."""
    tables=dict(re.findall(r'id="tabs-(\d+)">(<table class="DRRtable">.*?</table>)',raw.decode('utf8'),re.S))
    url=FIDE_RESULTS+section
    title=FIDE_RAPID+event
    members={}
    known={}
    for m in existing:
        if m['competition']!=title or not (m.get('aId') and m.get('bId')):
            continue
        known[m['round'],m['aId'],m['bId']]=m
        for side in ('a','b'):
            members.setdefault(key(m[side]),set()).add((m[side],m[side+'Id']))
    players={}
    standings=[]
    ranked=next(t for t in tables.values() if '<th>Rk.</th>' in t)
    for line in fide_cells(ranked):
        seed,num,name,rating,points=line[0],line[1],line[4],line[5],line[6]
        choices=members.get(key(name),set()) | members.get(key(' '.join(reversed(name.split(',')))),set())
        if len(choices)!=1 or not num.isdigit() or num in players:
            raise ValueError('Ambiguous player')
        fullname,fid=next(iter(choices))
        player=dict(id=fid,team=fullname,seed=int(seed),points=float(points.replace(',','.')),
                    played=0,w=0,l=0,draws=0,rating=int(rating))
        players[num]=player
        standings.append(player)
    if not standings or len({p['id'] for p in standings})!=len(standings) or any(
            r['seed']!=i for i,r in enumerate(standings,1)):
        raise ValueError('Invalid standings')
    rows=[]
    complete=True
    codes={'1-0':[1,0],'0-1':[0,1],'½-½':[.5,.5],'1/2-1/2':[.5,.5],'--+':[0,1],'+--':[1,0]}
    for tab,table in tables.items():
        if '<th>Bo.</th>' not in table:
            continue
        rd='Round '+tab
        start=clock[event,rd]
        seen=set()
        for cells in fide_cells(table):
            if len(cells)!=14 or not cells[1].isdigit() or not cells[-1].isdigit():
                continue
            a,b=players[cells[1]],players[cells[-1]]
            if a==b or seen.intersection((a['id'],b['id'])):
                raise ValueError('Duplicate board')
            seen.update((a['id'],b['id']))
            code=cells[7].replace(' ','')
            score=codes.get(code)
            if score and start>checked:
                raise ValueError('Future result')
            if score:
                for i,p in enumerate((a,b)):
                    p['played']+=1
                    p['draws' if score[0]==score[1] else 'w' if score[i] else 'l']+=1
            prior=known.get((rd,a['id'],b['id']))
            if prior and prior['status']=='completed' and prior['score']!=score:
                complete=False
                continue
            if prior and prior['provider']!='FIDE':
                # Earlier published broadcast fixtures retain their original identities.
                if score and prior['status']!='completed':
                    rows.append({**prior,'checkedAt':iso(checked),'status':'completed',
                                 'score':score,'winner':result(score),'resultSource':url})
                continue
            row=dict(id='fide-wr26-'+section+'-'+tab+'-'+a['id']+'-'+b['id'],
                     provider='FIDE',source=url+'#tabs-'+tab,checkedAt=iso(checked),
                     competition=title,country='Turkey',season='2026',venue='Istanbul, Türkiye',
                     round=rd,date=day(start),start=iso(start),scheduleSource=FIDE_TIMES,
                     a=a['team'],b=b['team'],aId=a['id'],bId=b['id'],
                     status='completed' if score else 'scheduled' if start>checked else 'unconfirmed',
                     score=score,winner=result(score),stats={'Elo':[a['rating'],b['rating']]},
                     detail='ฝ่าย A เดินหมากขาว · ฝ่าย B เดินหมากดำ · เวลาเริ่มรอบตามกำหนด')
            if event=='Women':
                row['gender']='Women'
            if '+' in code:
                row['detail']+=' · ชนะผ่าน'
            rows.append(row)
    # Preserve the organizer's ordering and point values, never infer standings
    # from a partial round. Check the independent board totals before publishing.
    table=None
    if complete and all(r['played'] and r['points']==r['w']+.5*r['draws'] for r in standings):
        table=dict(competition=title,country='Turkey',season='2026',provider='FIDE',
                   source=url,checkedAt=iso(checked),groups=[dict(division='Rapid · '+event,rows=standings)])
    return rows,table


def fide_archive(archive,rows,index,policy,deadline):
    if not date(2026,12,25)<=now().date()<=date(2027,1,4):
        return 0
    times=Reader('fideTimes',archive.get('fideTimes',{}),policy,deadline)
    results=Reader('fideResults',archive.get('fideResults',{}),policy,deadline)
    if not times.allowed() or not results.allowed():
        return 0
    raw=times.get(FIDE_TIMES)
    if times.retry>time.time():
        archive['fideTimes']={'retryAfter':times.retry}
    if not raw:
        return 0
    clock=rapid_times(raw)
    count=0
    for section,event in [('108','Open'),('109','Women')]:
        data=results.get(FIDE_RESULTS+section)
        if not data:
            continue
        try:
            games,table=rapid_data(data,section,event,clock,rows.values(),now())
            for row in games:
                merge(rows,row,index)
                count+=1
            if table:
                previous=archive.get('tables',[])
                old=next((t for t in previous if t['competition']==table['competition']),None)
                def progress(t):
                    return sum(r['played'] for g in t['groups'] for r in g['rows'])
                if not old or progress(table)>=progress(old):
                    archive['tables']=[t for t in previous if t!=old]+[table]
        except (StopIteration,ValueError,TypeError,IndexError,KeyError,AttributeError) as error:
            print('FIDE',event,type(error).__name__)
    if results.retry>time.time():
        archive['fideResults']={'retryAfter':results.retry}
    return count


CHESS_BOOK='https://1xbet.com/en/line/chess'
CHESS_LINK=re.compile(r'/en/line/chess/[0-9]+-[a-z0-9-]+/[0-9]+-[a-z0-9-]+')


def book_board(raw,path):
    """Read only public, server-rendered literals. Never execute page scripts."""
    if not CHESS_LINK.fullmatch(path):
        return
    html=raw.decode('utf8')
    marker='codeToEval:"window.__BETTING_APP__='
    pos=html.index(marker)+len('codeToEval:')
    payload=json.JSONDecoder().raw_decode(html,pos)[0].split(';(window.serverData=',1)[0]
    # Empty Set metadata and an unbounded UI limit are outside the literal
    # subset. The serializer emits both as unquoted constants.
    payload=payload.replace('new Set([])','[]').replace('Infinity','null')
    decode=runpy.run_path(str(ROOT/'scripts/nuxt-literal.py'))['decode']
    state=decode(payload.replace('window.__BETTING_APP__','window.__NUXT__',1).rstrip(';')+';')
    games=state['pinia']['game']['gamesById']
    for g in games.values():
        if (g['sportName']=='Chess' and g['periodName']=='match' and
                not any(g.get(k) for k in ('isDummy','isSubGame','hasScores','isLong')) and
                path=='/en/line/chess/'+g['champNameForUrl']+'/'+g['gameNameForUrl'] and
                path.split('/')[-1].startswith(str(g['permanentId'])+'-')):
            return g


def person(value):
    # Names may be published in either family-name or given-name order.
    name=' '.join(sorted(key(p) for p in value.split()))
    return {'ivanchuk vassily':'ivanchuk vasyl'}.get(name,name)


def board_prices(board,row,checked,path):
    if row['status']!='scheduled' or not row.get('start') or instant(row['start'])<=checked:
        return []
    if int(instant(row['start']).timestamp())!=board['startUnixTimestamp']:
        return []
    title=board['champName']
    if not row['competition'].startswith(FIDE_RAPID) or not re.search(r'\bworld rapid\b',title,re.I):
        return []
    if (row.get('gender')=='Women')!=bool(re.search(r'\bwomen',title,re.I)):
        return []
    if not re.search(r'\b'+re.escape(row['round'])+r'\b',title,re.I):
        return []
    names=[person(board[k+'OpponentName']) for k in ('first','second')]
    participants=[person(row[k]) for k in ('a','b')]
    reverse=participants==names[::-1]
    if len(set(names))!=2 or not reverse and participants!=names:
        return []
    out=[]
    # Published group 1 = 1/X/2, 8 = 1X/12/X2 and 2 = handicap.
    # Accept an explicit, matching zero handicap only. Never estimate a line.
    for group,market,types in [(1,'1x2',[1,2,3]),(8,'dc',[4,5,6]),(2,'ah',[7,8])]:
        data=board.get('marketGroups',{}).get(str(group),[])
        if len(data)!=1 or data[0]['groupId']!=group:
            continue
        events=data[0]['events']
        if len(events)!=len(types) or any(len(e)!=1 for e in events):
            continue
        options=[e[0] for e in events]
        if [e['type'] for e in options]!=types or any(e.get('blocked') or e.get('isBlocked') for e in options):
            continue
        if market=='ah' and any(e.get('eventParams',{}).get('params')!=['(0)'] for e in options):
            continue
        prices=[e['cf'] for e in options]
        if not all(type(c) in (float,int) and 1<c<=10000 for c in prices):
            continue
        if any(float(e['cfView'])!=e['cf'] for e in options):
            continue
        if reverse:
            prices.reverse()
        out.append(dict(market=market,prices=prices,phase='pre',at=None,
                        provider='1xBet',book='1xBet',source='https://1xbet.com'+path,
                        checkedAt=iso(checked),**({'line':0} if market=='ah' else {})))
    return out


def price_changes(row,observations):
    added=0
    for q in observations:
        prior=next((x for x in reversed(row.get('quotes',[])) if all(
            x.get(k)==q.get(k) for k in ('market','line','book','phase','source'))),None)
        if prior and (prior['prices']==q['prices'] or instant(prior['checkedAt'])>=instant(q['checkedAt'])):
            continue
        row.setdefault('quotes',[]).append(q)
        added+=1
    return added


def chess_prices(archive,rows,policy,deadline):
    upcoming=[m for m in rows.values() if m['status']=='scheduled' and m.get('start') and
              m['competition'].startswith(FIDE_RAPID) and instant(m['start'])>now()]
    if not upcoming:
        return 0
    book=Reader('chessBook',archive.get('chessBook',{}),policy,min(deadline,time.monotonic()+18))
    board=book.get(CHESS_BOOK)
    count=0
    if board:
        paths=dict.fromkeys(re.findall(r'<a href="(/en/line/chess/[^"]+)"',board.decode('utf8','replace')))
        for path in [p for p in paths if CHESS_LINK.fullmatch(p) and 'world-rapid' in p][:10]:
            data=book.get('https://1xbet.com'+path)
            if not data:
                continue
            try:
                g=book_board(data,path)
                if not g:
                    continue
                checked=now()
                matches=[(m,q) for m in upcoming if (q:=board_prices(g,m,checked,path))]
                if len(matches)==1:
                    count+=price_changes(*matches[0])
            except (ValueError,TypeError,KeyError,AttributeError,IndexError,RecursionError) as exc:
                print('Incomplete chess board',type(exc).__name__)
    if book.retry>time.time():
        archive['chessBook']={'retryAfter':book.retry}
    print('Chess book',book.attempts,'requests,',count,'new pre-match prices',flush=True)
    return count


# Prediction-market contracts are recorded separately from decimal sportsbook
# prices. Use the original public Yes price and timestamp without conversion.
WCH_SEARCH='https://gamma-api.polymarket.com/public-search?q=Sindarov%20Gukesh&limit_per_type=16'
WCH_HISTORY='https://data-api.polymarket.com/v2/prices-history?token_id='
WCH_PLAYERS={'fide-14205483':('jsinda','Javokhir Sindarov'),'fide-46616543':('gdomma','Gukesh Dommaraju')}


def prediction_history(row,event,reader):
    if (row['competition']!='WCh 2026' or row['status']!='completed' or row.get('predictionMarkets') or
            {row.get('aId'),row.get('bId')}!=set(WCH_PLAYERS) or not re.fullmatch(r'\d+\.1',row['round'])):
        return []
    a,b=[WCH_PLAYERS[row[k+'Id']] for k in ('a','b')]
    slug='chess-'+a[0]+'-'+b[0]+'-'+row['date']+'-r'+row['round'].split('.')[0]
    if (slug!=event['slug'] or not event.get('closed') or len(event['markets'])!=3 or
            [m['groupItemTitle'] for m in event['markets']]!=[a[1],'Draw',b[1]]):
        return []
    selections=['a','draw','b']
    starts={instant(m['gameStartTime']) for m in event['markets']}
    if len(starts)!=1:
        return []
    start=starts.pop()
    if start.date().isoformat()!=row['date'] or start>now():
        return []
    tokens=[]
    for selection,m in zip(selections,event['markets']):
        if (not m.get('closed') or json.loads(m['outcomes'])!=['Yes','No'] or
                json.loads(m['outcomePrices'])!=(['1','0'] if row['winner']==selection else ['0','1'])):
            return []
        token=json.loads(m['clobTokenIds'])[0]
        if not re.fullmatch(r'\d{30,90}',token):
            return []
        tokens.append(token)
    if len(set(tokens))!=3:
        return []
    markets=[]
    for side,token in zip(selections,tokens):
        data=reader.get(WCH_HISTORY+token+'&interval=max&fidelity=60')
        if not data:
            return []
        points={}
        for point in json.loads(data)['data']:
            when=datetime.fromtimestamp(point['timestamp'],UTC)
            value=point['price']
            span=point['resolution_seconds']
            if (not isinstance(span,int) or span<=0 or when+timedelta(seconds=span)>start or
                    type(value) not in (int,float) or not 0<value<1):
                continue
            points[iso(when)]=dict(at=iso(when),price=value,resolutionSeconds=span)
        if not points:
            return []
        markets.append(dict(provider='Polymarket',source='https://polymarket.com/event/'+slug,
                            selection=side,checkedAt=iso(now()),observations=[points[t] for t in sorted(points)]))
    return markets


def backfill_predictions(archive,rows,policy,deadline):
    meta=Reader('predictionEvents',archive.get('predictionEvents',{}),policy,deadline)
    times=Reader('predictionHistory',archive.get('predictionHistory',{}),policy,deadline)
    wanted=[r for r in rows.values() if r['competition']=='WCh 2026' and not r.get('predictionMarkets')]
    if not wanted or not times.allowed():
        return 0
    raw=meta.get(WCH_SEARCH)
    count=0
    if raw:
        events=json.loads(raw)['events']
        for row in wanted:
            for event in events:
                try:
                    predictions=prediction_history(row,event,times)
                    if predictions:
                        row['predictionMarkets']=predictions
                        count+=1
                        break
                except (ValueError,KeyError,TypeError,IndexError,OverflowError):
                    continue
    for key,client in [('predictionEvents',meta),('predictionHistory',times)]:
        if client.retry>time.time():
            archive[key]={'retryAfter':client.retry}
    return count



def tournament_title(tour):
    # Separate broadcast channels for board ranges represent one event.
    return re.sub(r'\s*\|\s*Boards? [\d+\-–]+$','',tidy(tour.get('name')),flags=re.I)


def broadcast_country(tour):
    location=tidy((tour.get('info') or {}).get('location'))
    country=location.rsplit(',',1)[-1].strip()
    if country in ('Türkiye','Turkiye'):country='Turkey'
    if ',' not in location and country not in SITES.values():return 'World'
    return country if re.fullmatch(r"[A-Za-z .'-]{2,45}",country) else 'World'


def broadcast_rounds(raw):
    for line in raw.splitlines():
        try:
            packet=json.loads(line)
            tour=packet['tour']
            if not isinstance(tour,dict) or not isinstance(packet.get('rounds'),list):continue
            if not valid_name(tournament_title(tour)):continue
            for rd in packet['rounds']:
                if (not isinstance(rd,dict) or not re.fullmatch(r'[A-Za-z0-9]{8}',str(rd.get('id','')))
                        or type(rd.get('startsAt')) is not int or not 946684800000<=rd['startsAt']<4102444800000):
                    continue
                yield tour,rd,datetime.fromtimestamp(rd['startsAt']/1000,UTC)
        except (TypeError,ValueError,KeyError,AttributeError):
            continue


def chess_calendar(rounds,previous,checked):
    """Include actual upcoming Bangkok round dates before pairings are available.
    Consecutive days form a span. Gaps between league weekends stay empty.
    """
    fresh={}
    known=set()
    today=day(checked)
    for tour,rd,start in rounds:
        url=tour.get('url')
        if (not isinstance(url,str) or not re.fullmatch(r'https://lichess\.org/broadcast/[a-zA-Z0-9_-]+/[a-zA-Z0-9]{8}',url)
                or url.rsplit('/',1)[-1]!=tour.get('id')):continue
        title=tournament_title(tour)
        if not valid_name(title) or re.search(r'[<>]|https?://',title):continue
        country=broadcast_country(tour)
        known.add(url)
        if start<=checked or rd.get('finished') or rd.get('ongoing'):continue
        group=fresh.setdefault((title,country),{})
        date_key=start.astimezone(BKK).date()
        # Prefer the first board range when multiple channels overlap.
        if date_key not in group or re.search(r'\bBoards? 1[-–]',tour['name'],re.I):
            group[date_key]=url
    results=[]
    for (league,country),days in fresh.items():
        last=None
        for date_key,url in sorted(days.items()):
            if not last or date_key-last!=timedelta(days=1) or results[-1]['source']!=url:
                results.append(dict(date=str(date_key),end=str(date_key),league=league,provider='Lichess',
                                    country=country,source=url))
            else:
                results[-1]['end']=str(date_key)
            last=date_key
    # Broadcast lists are capped. Retain scheduled tours which fell outside
    # this page while retiring finished tours and replacing rescheduled dates.
    for row in previous:
        if (row['source'] not in known and row['end']>=today
                and (row['league'],row.get('country','World')) not in fresh):
            results.append(row)
    return sorted(results,key=lambda r:(r['date'],r['league'],r['source']))


def chess(reader,backfill,archive):
    raw=reader.get('https://lichess.org/api/broadcast?nb=64')
    if not raw:return
    current=now()
    rounds=list(broadcast_rounds(raw))
    if not rounds:return
    archive['futureTours']=chess_calendar(rounds,archive.get('futureTours',[]),current)
    saved=set(archive.get('settledRounds',[]))
    live,done,future=[],[],[]
    for tour,rd,when in rounds:
        if not current-timedelta(days=21)<when<current+timedelta(days=2):continue
        if rd.get('finished') and rd['id'] in saved:continue
        target=done if rd.get('finished') else future if when>current else live
        target.append((abs((current-when).total_seconds()),tour,rd))
    for items in (live,done,future):
        items.sort(key=lambda x:x[0])
    # Reserve one slot for published pairings near the next start. Rotate
    # among concurrent channels without increasing PGN requests per cycle.
    hour=int(current.timestamp()//3600)
    near=[x for x in future if x[0]<12*3600] or future[:1]
    priority=near[hour%len(near):hour%len(near)+1] if near else []
    queue={x[2]['id']:x for x in priority+live+done+future}
    work=list(queue.values())
    if not backfill:
        # Reserve room for tomorrow even on a crowded day. Preserve the
        # pairing rotation and live-first order within each Thai date.
        dates=(day(current),day(current+timedelta(days=1)))
        by_day={rd['id']:day(when) for _,rd,when in rounds}
        today=[x for x in work if by_day[x[2]['id']]==dates[0]]
        tomorrow=[x for x in work if by_day[x[2]['id']]==dates[1]]
        work=today[:3 if tomorrow else 4]+tomorrow+[x for x in work if by_day[x[2]['id']] not in dates]
    for _,tour,rd in work[:5 if backfill else 4]:
        raw=reader.get('https://lichess.org/api/broadcast/round/'+rd['id']+'.pgn')
        if not raw:continue
        board=list(chess_rows(raw,tour,rd,now()))
        if board and rd.get('finished') and all(r['status']=='completed' for r in board):
            saved.add(rd['id'])
        yield from board
    archive['settledRounds']=sorted(saved)


# PGN site codes are FIDE federations. They identify the playing site, not
# either player's nationality. Online or unspecified sites stay under World.
SITES=dict(item.split(':',1) for item in (
    'ARG:Argentina|ARM:Armenia|AUS:Australia|AUT:Austria|AZE:Azerbaijan|BAN:Bangladesh|BEL:Belgium|'
    'BIH:Bosnia and Herzegovina|BLR:Belarus|BOL:Bolivia|BRA:Brazil|BUL:Bulgaria|CAN:Canada|'
    'CHI:Chile|CHN:China|COL:Colombia|CRC:Costa Rica|CRO:Croatia|CUB:Cuba|CYP:Cyprus|CZE:Czech Republic|'
    'DEN:Denmark|ECU:Ecuador|EGY:Egypt|ENG:England|ESP:Spain|EST:Estonia|FIN:Finland|FRA:France|'
    'GEO:Georgia|GER:Germany|GRE:Greece|HKG:Hong Kong|HON:Honduras|HUN:Hungary|INA:Indonesia|'
    'IND:India|IRI:Iran|IRL:Ireland|ISL:Iceland|ISR:Israel|ITA:Italy|JPN:Japan|KAZ:Kazakhstan|'
    'KGZ:Kyrgyzstan|KOR:South Korea|LAT:Latvia|LTU:Lithuania|LUX:Luxembourg|MAS:Malaysia|MEX:Mexico|'
    'MGL:Mongolia|MKD:North Macedonia|NED:Netherlands|NOR:Norway|NZL:New Zealand|PAR:Paraguay|'
    'PER:Peru|PHI:Philippines|POL:Poland|POR:Portugal|QAT:Qatar|ROU:Romania|RSA:South Africa|'
    'RUS:Russia|SCO:Scotland|SIN:Singapore|SLO:Slovenia|SRB:Serbia|SUI:Switzerland|SVK:Slovakia|'
    'SWE:Sweden|THA:Thailand|TUR:Turkey|UAE:United Arab Emirates|UKR:Ukraine|URU:Uruguay|USA:USA|'
    'UZB:Uzbekistan|VIE:Vietnam|WLS:Wales').split('|'))


def metadata(raw,issue):
    # Stream tags only. No archive extraction, notation, openings or commentary.
    headers={b'Event',b'Site',b'Date',b'Round',b'White',b'Black',b'Result',
             b'WhiteFideId',b'BlackFideId',b'WhiteElo',b'BlackElo',b'TimeControl',b'SourceTitle'}
    with ZipFile(BytesIO(raw)) as package:
        item=package.getinfo('twic'+issue+'.pgn')
        if item.file_size>65_000_000:
            raise ValueError('oversized PGN')
        with package.open(item) as stream:
            tags={}
            for line in stream:
                if line.startswith(b'['):
                    k,_,value=line[1:].partition(b' ')
                    if k in headers:
                        v=value.strip()
                        if v.startswith(b'"') and v.endswith(b'"]') and len(v)<256:
                            try:
                                text=v[1:-2].decode('utf-8')
                            except UnicodeDecodeError:
                                text=v[1:-2].decode('cp1252','replace')
                            tags[k.decode()]=tidy(text)
                elif tags:
                    # Older issues omit the attribution tag. Exact ZIP member
                    # names are checked above against the publisher's index.
                    if not tags.get('SourceTitle') or tags['SourceTitle']=='The Week in Chess '+issue:
                        yield tags
                    tags={}


def twic_row(tags,issue,checked,names):
    score={'1-0':[1,0],'0-1':[0,1],'1/2-1/2':[0.5,0.5]}.get(tags.get('Result'))
    event=tags.get('Event','')
    place=tags.get('Site','')
    rd=tags.get('Round','')
    try:
        played=date.fromisoformat(tags['Date'].replace('.','-'))
    except (KeyError,ValueError):
        return
    if not score or played>checked.date() or not valid_name(event) or not rd or '?' in rd:
        return
    ids=[tags.get(side+'FideId','') for side in ('White','Black')]
    if ids[0]==ids[1] or not all(re.fullmatch('[1-9][0-9]{2,11}',x) for x in ids):
        return
    white,black=['fide-'+i for i in ids]
    a=names.get(white) or player_name(tags.get('White',''))
    b=names.get(black) or player_name(tags.get('Black',''))
    if a==b or not valid_name(a) or not valid_name(b):
        return
    identity='|'.join((str(played),white,black,rd,key(event)))
    row=dict(id='twic-'+hashlib.sha256(identity.encode()).hexdigest()[:22],
             source='https://theweekinchess.com/html/twic'+issue+'.html',
             provider='TWIC',checkedAt=iso(checked),competition=event,
             country=SITES.get(place.split(' ')[-1],'World'),venue=place,
             season=str(played.year),round=rd,date=played.isoformat(),start=None,
             a=a,b=b,aId=white,bId=black,score=score,status='completed',winner=result(score),
             detail='วันแข่งตามสถานที่จัด · A ขาว · B ดำ')
    ratings=[tags.get(side+'Elo','') for side in ('White','Black')]
    if all(x.isdigit() and 100<=int(x)<=4000 for x in ratings):
        row['stats']={'Elo':list(map(int,ratings))}
    control=tags.get('TimeControl','')
    if re.fullmatch(r'[0-9:+/]+',control):
        row['method']=control
    return row


def twic(reader,archive,backfill):
    if not reader.allowed():
        return
    info=archive.setdefault('twic',{})
    if not backfill and info.get('checkedAt') and now()-instant(info['checkedAt'])<timedelta(hours=12):
        return
    raw=reader.get('https://theweekinchess.com/twic')
    if not raw:
        return
    ids=sorted(set(re.findall(r'https://theweekinchess.com/zips/twic(\d{4})g\.zip',raw.decode('utf8','ignore'))),reverse=True)
    if not ids:
        return
    info['checkedAt']=iso(now())
    done=set(info.get('issues',[]))
    names={}
    occupied=set()
    for m in archive['matches']:
        if m.get('aId') and m.get('bId'):
            for key_id in ('a','b'):
                names.setdefault(m[key_id+'Id'],m[key_id])
            if m['provider']!='TWIC':
                occupied.add((m['date'],m['aId'],m['bId']))
    selected={1673,1674,1647,1648,1639,1640,1625,1605,1668,1669}
    picks=[0,1,13,26,39,52,65,76]+[i for i,x in enumerate(ids) if int(x) in selected]
    for n in (picks if backfill else [0]):
        if n>=len(ids) or ids[n] in done:
            continue
        issue=ids[n]
        raw=reader.get('https://theweekinchess.com/zips/twic'+issue+'g.zip')
        if not raw:
            continue
        grouped={}
        checked=now()
        try:
            for tags in metadata(raw,issue):
                row=twic_row(tags,issue,checked,names)
                if row and (row['date'],row['aId'],row['bId']) not in occupied:
                    grouped.setdefault((row['competition'],row['venue']),{})[row['id']]=row
        except (BadZipFile,KeyError,ValueError,OSError) as error:
            print('TWIC',issue,type(error).__name__)
            continue
        if not grouped:
            continue
        # Budget complete event blocks in source order, giving preference to
        # over-the-board venues. Do not silently cut an event to fit the limit.
        budget=400 if int(issue) in selected else 4550
        left=budget
        def priority(group):
            row=next(iter(group.values()))
            major=re.search(r'\b(?:WCh|World Ch|Candidates|Norway Chess|FIDE|Grand Chess|World Cup|Tata Steel|World Blitz)',row['competition'],re.I)
            return not major,row['country']=='World'
        for group in sorted(grouped.values(),key=priority):
            if len(group)>left:
                continue
            left-=len(group)
            for row in group.values():
                names.setdefault(row['aId'],row['a'])
                names.setdefault(row['bId'],row['b'])
                yield row
        done.add(issue)
        info['issues']=sorted(done)
        print('TWIC',issue,'selected',budget-left,flush=True)


def run(sport,backfill,policy,deadline):
    path=OUT/('EX-'+sport+'.json.gz')
    initial=not path.is_file()
    archive=read(path) if not initial else {'sport':sport,'matches':[]}
    if archive.get('sport')!=sport:
        raise ValueError('Wrong archive '+sport)
    rows={m['id']:m for m in archive['matches']}
    stale=False
    for m in rows.values():
        if m['status']=='live' and now()-instant(m['checkedAt'])>timedelta(hours=2):
            m.update(status='unconfirmed',score=None,winner=None)
            stale=True
        if m['status']=='scheduled' and m['date'] < day(now()) and (
                not m.get('start') or now()-instant(m['start'])>timedelta(hours=8)):
            m['status']='unconfirmed'
            stale=True
    if len(rows)!=len(archive['matches']):
        raise ValueError('Duplicate prior match ID')
    if not rows and sport!='chess':
        for row in prior_rows(sport):
            if row['id'] not in rows or rows[row['id']]['status']!='completed':
                if row['status']=='scheduled' and row['date']<day(now()):
                    row['status']='unconfirmed'
                if row['competition']=='UEFA Champions League':
                    row['competition']='UEFA Futsal Champions League'
                rows[row['id']]=row
    index={}
    for entry in rows.values():
        index.setdefault(match_key(entry),set()).add(entry['id'])
    reader=Reader(sport,archive,policy,deadline)
    if sport=='snooker' and not reader.allowed() and path.is_file():
        if stale:
            write(path,archive)
        print(sport,'backoff or time budget')
        return
    previous_tours=archive.get('futureTours')
    stream=(chess(reader,backfill,archive) if sport=='chess' else
            snooker(reader,backfill) if sport=='snooker' else futsal(reader,backfill))
    observed=0
    try:
        for row in stream:
            merge(rows,row,index,initial)
            observed+=1
    except (OSError, UnicodeError, ValueError, KeyError, IndexError, AttributeError, TypeError) as exc:
        print(sport,'partial:',type(exc).__name__,flush=True)
    if sport=='chess':
        try:
            observed+=fide_archive(archive,rows,index,policy,deadline)
        except (ValueError,KeyError,TypeError) as exc:
            print('FIDE partial:',type(exc).__name__)
        observed+=chess_prices(archive,rows,policy,deadline)
        other=Reader('twic',archive.get('twic',{}),policy,deadline)
        for row in twic(other,archive,backfill):
            entry=rows.get(row['id'])
            if not entry:
                rows[row['id']]=row
                observed+=1
        if backfill:
            try:
                observed+=backfill_predictions(archive,rows,policy,deadline)
            except (ValueError,KeyError,TypeError) as exc:
                print('Prediction history partial:',type(exc).__name__)
        if other.retry>time.time():
            archive.setdefault('twic',{})['retryAfter']=other.retry
    if sport=='futsal':
        other=Reader('poland',archive.get('poland',{}),policy,deadline)
        raw=other.get(POLISH_URL)
        if raw:
            try:
                for row in poland(raw,now()):
                    merge(rows,row,index,initial)
                    observed+=1
            except (ValueError,UnicodeError,KeyError) as exc:
                print('Poland partial:',type(exc).__name__)
        if other.retry>time.time():
            archive.setdefault('poland',{})['retryAfter']=other.retry
    if sport=='futsal' and reader.allowed():
        observed+=enrich_uefa(reader,rows,backfill)
    archive['matches']=sorted(rows.values(),key=lambda m:(m['date'],m.get('start') or '',m['id']))
    if reader.retry>time.time():
        archive['retryAfter']=reader.retry
    elif reader.successes:
        archive.pop('retryAfter',None)
    new_calendar=archive.get('futureTours')!=previous_tours
    if observed or new_calendar:
        archive['checkedAt']=iso(now())
    if not archive.get('checkedAt') and rows:
        archive['checkedAt']=max(m['checkedAt'] for m in rows.values())
    if not rows:
        print(sport,'No records available',flush=True)
        return
    waiting=any(archive.get(k,{}).get('retryAfter',0)>time.time() for k in ('fideTimes','fideResults','chessBook','predictionEvents','predictionHistory'))
    supplemental=sport in ('chess','futsal') and (other.retry or other.successes)
    if observed or new_calendar or reader.retry or stale or waiting or supplemental or not path.exists():
        write(path,archive)
    print(sport,'received',observed,'primary requests',reader.attempts,'stored',len(rows),
          dict(Counter(m['status'] for m in rows.values())),flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--refresh',action='store_true')
    mode.add_argument('--backfill',action='store_true')
    args=parser.parse_args()
    policy_file=ROOT/'data/sports-source-backoff.json'
    policy=json.loads(policy_file.read_text()) if policy_file.is_file() else {}
    deadline=time.monotonic()+(540 if args.backfill else 81)
    # During short hourly runs, leave time for later providers even when
    # an earlier source times out. All collectors retain their previous data.
    for sport,reserve in (('snooker',56),('futsal',32),('chess',0)):
        run(sport,args.backfill,policy,deadline-(0 if args.backfill else reserve))


if __name__=='__main__':
    main()
