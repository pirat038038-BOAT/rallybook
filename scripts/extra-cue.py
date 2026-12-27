"""Public chess broadcasts, UEFA futsal schedules and Snooker.org match pages.

The three collectors contact separate providers. Archive rows are never dropped
on a timeout, partial response, unavailable source, or changed participant IDs.
"""
import argparse
from collections import Counter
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
MAX_BYTES = 12_000_000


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
                if response.status != 200 or urlsplit(response.geturl()).hostname != self.host:
                    raise ValueError('unexpected response')
                raw = response.read(MAX_BYTES+1)
                if len(raw) > MAX_BYTES or not raw:
                    raise ValueError('invalid response size')
            self.successes += 1
            return raw
        except HTTPError as exc:
            if exc.code in (401, 403, 429, 503):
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
            'uefafutsalchampionsleague':'uefachampionsleague'}.get(text, text)


def match_key(m):
    return (key(m['competition']), *sorted((key(m['a']), key(m['b']))))


def merge(rows, fresh, index, initial=False):
    uid = fresh['id']
    old = rows.get(uid)
    if old and (old['provider']!=fresh['provider'] or
                (old['a'],old['b']) != (fresh['a'],fresh['b'])):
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
    rows[uid] = fresh
    index.setdefault(match_key(fresh),set()).add(uid)


def translated(obj, field='name'):
    return tidy((obj or {}).get('translations',{}).get(field,{}).get('EN'))


COMPETITIONS = {'5':('FEURO','futsaleuro'), '27':('UFCL','uefafutsalchampionsleague'),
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
                checkedAt=iso(checked),competition=translated(comp),country='Europe',
                season=str(season),gender='Women' if cid=='2017' else 'Men',
                date=dt,start=iso(start) if start else None,
                a=a['internationalName'],b=b['internationalName'],aId=str(a['id']),bId=str(b['id']),
                score=score,winner=w,status=status,round=translated(m.get('round')),
                venue=translated(stadium),homeAwayVerified=True)


def futsal(reader, backfill):
    year=now().year
    cycle=2026+4*((year-2026+3)//4)
    youth=year+int(year%2==0)
    years=[('27',year+1),('2018',youth),('2017',youth),('5',cycle)]
    if now().month<=6 and not backfill:
        years.insert(0,('27',year))
    if backfill:
        years += [('27',year),('2018',youth-2),('27',year-1)]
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


def clean(text):
    return tidy(unescape(re.sub('<[^>]+>', '', text)))


def snooker_rows(raw, completed, checked):
    try:
        body=raw.decode('utf8')
    except UnicodeDecodeError:
        body=raw.decode('cp1252','replace')
    events = {eid:clean(title) for eid,title in re.findall(
        r'<a class="title" href="/res/index.asp\?event=(\d+)">([^<]+?) \(', body)}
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
        if periods:
            row['periods']=periods
        if 'women' in name.lower():
            row['gender']='Women'
        yield row


def snooker(reader,backfill):
    for page in (24,22):
        raw=reader.get('https://www.snooker.org/res/index.asp?template='+str(page))
        if raw:
            yield from snooker_rows(raw,page==22,now())


def player_name(pgn):
    if ',' in pgn:
        family,given=pgn.split(',',1)
        return tidy(given+' '+family)
    return tidy(pgn)


def chess_rows(raw,tour,rd,checked):
    start=datetime.fromtimestamp(rd['startsAt']/1000,UTC)
    info=tour.get('info') or {}
    location=tidy(info.get('location'))
    country=location.split(',')[-1].strip() if ',' in location else 'World'
    if country in ('Türkiye','Turkiye'):
        country='Turkey'
    if not country or not re.fullmatch(r"[A-Za-z .'-]{2,45}",country):
        country='World'
    competition=re.sub(r'\s*\|\s*Boards? [\d+\-–]+$','',tour['name'],flags=re.I)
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


def chess(reader,backfill,archive):
    raw=reader.get('https://lichess.org/api/broadcast?nb=24')
    if not raw:
        return
    current=now()
    queue=[]
    saved=set(archive.get('settledRounds',[]))
    for line in raw.splitlines():
        doc=json.loads(line)
        for rd in doc.get('rounds',[]):
            if not re.fullmatch(r'[A-Za-z0-9]{8}',rd.get('id','')) or not rd.get('startsAt'):
                continue
            when=datetime.fromtimestamp(rd['startsAt']/1000,UTC)
            if not current-timedelta(days=21)<when<current+timedelta(hours=12):
                continue
            if rd.get('finished') and rd['id'] in saved:
                continue
            priority=0 if when<=current and not rd.get('finished') else 1 if rd.get('finished') else 2
            queue.append((priority,abs((current-when).total_seconds()),doc['tour'],rd))
    for _,__,tour,rd in sorted(queue,key=lambda x:x[:2])[:5 if backfill else 4]:
        raw=reader.get('https://lichess.org/api/broadcast/round/'+rd['id']+'.pgn')
        if not raw:
            continue
        board=list(chess_rows(raw,tour,rd,now()))
        if board and rd.get('finished') and all(r['status']=='completed' for r in board):
            saved.add(rd['id'])
        yield from board
    archive['settledRounds']=sorted(saved)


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
    if not reader.allowed() and path.is_file():
        if stale:
            write(path,archive)
        print(sport,'backoff or time budget')
        return
    stream=(chess(reader,backfill,archive) if sport=='chess' else
            snooker(reader,backfill) if sport=='snooker' else futsal(reader,backfill))
    observed=0
    try:
        for row in stream:
            merge(rows,row,index,initial)
            observed+=1
    except (OSError, UnicodeError, ValueError, KeyError, IndexError, AttributeError, TypeError) as exc:
        print(sport,'partial:',type(exc).__name__,flush=True)
    archive['matches']=sorted(rows.values(),key=lambda m:(m['date'],m.get('start') or '',m['id']))
    if reader.retry>time.time():
        archive['retryAfter']=reader.retry
    elif reader.successes:
        archive.pop('retryAfter',None)
    if reader.successes and observed:
        archive['checkedAt']=iso(now())
    if not archive.get('checkedAt') and rows:
        archive['checkedAt']=max(m['checkedAt'] for m in rows.values())
    if not rows:
        print(sport,'No records available',flush=True)
        return
    if observed or reader.retry or stale or not path.exists():
        write(path,archive)
    print(sport,'received',observed,'requests',reader.attempts,'stored',len(rows),
          dict(Counter(m['status'] for m in rows.values())),flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--refresh',action='store_true')
    mode.add_argument('--backfill',action='store_true')
    args=parser.parse_args()
    policy_file=ROOT/'data/sports-source-backoff.json'
    policy=json.loads(policy_file.read_text()) if policy_file.is_file() else {}
    deadline=time.monotonic()+(220 if args.backfill else 81)
    for sport in ('snooker','futsal','chess'):
        run(sport,args.backfill,policy,deadline)


if __name__=='__main__':
    main()
