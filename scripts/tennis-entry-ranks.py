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
    return subprocess.run(['curl','--fail','--silent','--max-time','18','--max-filesize','3000000',
                           PARSER['BASE']+tour], check=True, capture_output=True).stdout.decode()


def parse(body, tour, now):
    today = now.astimezone(TZ).date()
    raw = PARSER['parse_snapshot'](body, PARSER['BASE']+tour, today)
    stamp = re.search(r'updated\s+([A-Za-z]+ \d{1,2}, 20\d\d at \d{1,2}:\d{2} [AP]M) (EST|EDT)',body)
    if not stamp:
        raise ValueError('Missing entry timestamp')
    published = dt.datetime.strptime(stamp[1],'%b %d, %Y at %I:%M %p').replace(tzinfo=ZoneInfo('America/New_York'))
    if published.tzname()!=stamp[2] or published>now or published.date().isoformat()!=raw['sourceDate']:
        raise ValueError('Invalid source date')
    events = {}
    previous = None
    for value,tier,event in raw['events']:
        week = dt.date.fromisoformat(value)
        # Provider uses a single season heading across the Dec/Jan boundary.
        if previous and previous.month==12 and week.month==1 and week.year==previous.year:
            week = week.replace(year=previous.year+1)
        elif previous and previous.year==week.year+1 and week.month<=3:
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
                if group=='withdrawn' or 'W' in row[3:]:
                    rank = None
                people.append([row[1].strip(),rank])
        events[key] = dict(title=title, date=week.isoformat(), level=level,
                           surface=COURTS.get(court), players=people)
    if not events or not any(e['players'] for e in events.values()):
        raise ValueError('No dated entry lists')
    return dict(source=raw['source'],publishedAt=published.isoformat(),events=list(events.values()))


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
                keys={(e['date'],e['title']) for e in candidate['events'] if e['players']}
                if any(e['date']>=today and e['players'] and (e['date'],e['title']) not in keys for e in old['events']):
                    raise ValueError('Upcoming event removed')
            doc['lists'][gender] = dict(candidate,checkedAt=now.isoformat())
        except (OSError,ValueError,KeyError,TypeError,AttributeError,subprocess.SubprocessError) as exc:
            print('::warning::Tennis entry list retained',gender,type(exc).__name__)
    return {PATH:gzip.compress(json.dumps(doc,ensure_ascii=False,separators=(',',':')).encode(),mtime=0)}
