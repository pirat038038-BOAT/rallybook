"""Daily, dated singles entry lists. An entry rank is not the match-week ranking."""
import datetime as dt
import gzip
import json
import pathlib
import re
import runpy
import subprocess
from zoneinfo import ZoneInfo

PARSER = runpy.run_path(str(pathlib.Path(__file__).with_name('refresh-entries.py')))
PATH = 'dist/daily/entry-ranks.json.gz'
TZ = ZoneInfo('Asia/Bangkok')
TOURS = {'atp':'men','wta':'women'}
LEVELS = {'atp125':'ATP Challenger','gs':'Grand Slam','finals':'Finals'}
COURTS = {'Hardcourt':'HARD','Claycourt':'CLAY','Grass':'GRASS','Carpet':'CARPET'}


def download(tour):
    if tour not in TOURS:
        raise ValueError('Invalid entry tour')
    return subprocess.run(['curl','--fail','--silent','--max-time','18','--max-filesize','3000000',
                           PARSER['BASE']+'data-'+tour+'.js'], check=True, capture_output=True).stdout.decode()


def static_snapshot(body, tour, now):
    # The public entry list is now a static data file. Accept the exact
    # wrapper and a JSON object only. Never execute remote JS.
    header = 'window.TTT_LISTS = window.TTT_LISTS || {};'
    prefix = 'window.TTT_LISTS.' + tour + ' = '
    data = body.strip().removeprefix(header).strip()
    if tour not in TOURS or not data.startswith(prefix) or not data.endswith(';'):
        raise ValueError('Unexpected entry file')
    doc = json.loads(data[len(prefix):-1])
    published = dt.datetime.fromisoformat(doc['updated'])
    if (doc['tour'] != tour or not published.tzinfo or published > now or
            published.utcoffset() != published.astimezone(ZoneInfo('America/New_York')).utcoffset()):
        raise ValueError('Invalid entry tour or source publication')
    events = []
    for week in doc['weeks']:
        for tier, items in week['tiers'].items():
            for event in items:
                events.append((week['date'], tier, event))
    return dict(source=PARSER['BASE']+tour, events=events), published


def legacy_snapshot(body, tour, now):
    today = now.astimezone(TZ).date()
    raw = PARSER['parse_snapshot'](body, PARSER['BASE']+tour, today)
    stamp = re.search(r'updated\s+([A-Za-z]+ \d{1,2}, 20\d\d at \d{1,2}:\d{2} [AP]M) (EST|EDT)',body)
    if not stamp:
        raise ValueError('Missing entry timestamp')
    published = dt.datetime.strptime(stamp[1],'%b %d, %Y at %I:%M %p').replace(tzinfo=ZoneInfo('America/New_York'))
    if published.tzname()!=stamp[2] or published>now or published.date().isoformat()!=raw['sourceDate']:
        raise ValueError('Invalid source date')
    return raw, published


def parse(body, tour, now):
    today = now.astimezone(TZ).date()
    legacy = body.lstrip().startswith('<')
    raw, published = (legacy_snapshot if legacy else static_snapshot)(body, tour, now)
    events = {}
    previous = None
    for value,tier,event in raw['events']:
        week = dt.date.fromisoformat(value)
        # Provider uses a single season heading across the Dec/Jan boundary.
        if legacy and previous and previous.month==12 and week.month==1 and week.year==previous.year:
            week = week.replace(year=previous.year+1)
        elif legacy and previous and previous.year==week.year+1 and week.month<=3:
            week = week.replace(year=previous.year)
        if week.weekday()!=0 or previous and week<previous:
            raise ValueError('Invalid tournament week')
        previous = week
        if not -7 <= (week-today).days <= 70:
            continue
        title,_,court = event['name'].rpartition(' - ')
        title = title or event['name']
        key = week.isoformat()+'|'+title
        if not title.strip() or key in events:
            raise ValueError('Ambiguous tournament')
        level = LEVELS.get(tier,'')
        if tier=='itf' and re.match(r'^[WM]\d+ ',title):
            level = 'ITF '+title.split()[0]
        elif not level and re.fullmatch(r'(atp|wta)\d+',tier):
            level = tier[:3].upper()+' '+tier[3:]
        people = []
        for group in ('main','qual','wc','qualWc','alt','qualAlt','qnext','withdrawn'):
            for row in event.get(group,[]):
                if not isinstance(row,list) or len(row)<3 or not isinstance(row[1],str) or not row[1].strip():
                    continue
                rank = row[0] if type(row[0]) is int and 0<row[0]<=10000 else None
                if group=='withdrawn' or 'W' in row[3:] or 'PR' in row[3:]:
                    rank = None
                people.append([row[1].strip(),rank])
        events[key] = dict(title=title, date=week.isoformat(), level=level,
                           surface=COURTS.get(court), players=people)
    if not events or not any(e['players'] for e in events.values()):
        raise ValueError('No dated entry lists')
    return dict(source=raw['source'],publishedAt=published.isoformat(),events=list(events.values()))


def retain_events(candidate, old, today):
    # The provider drops a draw when play starts. Retain its last actual
    # publication and observation, without transplanting old ranks into a
    # replacement roster. Long-term archives remain separate.
    by_key = {(e['date'], e['title']): e for e in candidate['events']}
    cutoff = (dt.date.fromisoformat(today) - dt.timedelta(days=35)).isoformat()
    for event in old['events']:
        key = event['date'], event['title']
        if event['date'] < cutoff or by_key.get(key, {}).get('players'):
            continue
        by_key[key] = dict(event, publishedAt=event.get('publishedAt', old['publishedAt']),
                           checkedAt=event.get('checkedAt', old['checkedAt']))
    candidate['events'] = sorted(by_key.values(), key=lambda e: e['date'])


def refresh(read, now, fetch=download):
    try:
        doc = json.loads(gzip.decompress(read(PATH)))
    except FileNotFoundError:
        doc = {'schema':1,'lists':{}}
    today = now.astimezone(TZ).date().isoformat()
    if doc.get('attemptDate','')>=today:
        return {}
    doc['attemptDate'] = today
    for tour,gender in TOURS.items():
        try:
            candidate = parse(fetch(tour),tour,now)
            old = doc['lists'].get(gender)
            if old and dt.datetime.fromisoformat(old['publishedAt'])>=dt.datetime.fromisoformat(candidate['publishedAt']):
                continue
            if old:
                retain_events(candidate, old, today)
            doc['lists'][gender] = dict(candidate,checkedAt=now.isoformat())
        except (OSError,ValueError,KeyError,TypeError,AttributeError,subprocess.SubprocessError) as exc:
            print('::warning::Tennis entry list retained',gender,type(exc).__name__)
    return {PATH:gzip.compress(json.dumps(doc,ensure_ascii=False,separators=(',',':')).encode(),mtime=0)}
