"""Bounded, date-only Badmintok results supplement. Never a Bangkok fixture feed."""
import datetime as dt
from email.utils import parsedate_to_datetime
import json
from pathlib import Path
import re
import runpy
import urllib.error
import urllib.request
import urllib.robotparser
from zoneinfo import ZoneInfo

BASE = 'https://badmintok.my'
AGENT = 'RallybookResults/1.0'
STATE = 'data/badminton-free-check.json'
DATA = 'dist/badminton-free-results.json'
EVENT = re.compile(r'/tournaments/(\d{4})/[a-z0-9-]+-([1-9]\d*)')
RULES = runpy.run_path(str(Path(__file__).with_name('badminton-yesterday-results.py')))


def date_of(text):
    return dt.datetime.strptime(text.strip(), '%d %b %Y').date()


def page(raw, title, today):
    from lxml.html import fromstring
    if not raw.strip():
        raise ValueError('empty page')
    root = fromstring(raw.decode('utf-8'))
    headers = root.xpath('//h1')
    if len(headers) != 1 or headers[0].text_content().strip() != title:
        raise ValueError('page identity')
    stamp = re.search(r'Updated (\d+ \w+ \d{4})\.', root.xpath('//footer')[0].text_content())
    if not stamp or date_of(stamp[1]) > today:
        raise ValueError('source date')
    return root, date_of(stamp[1])


def latest(raw, today):
    root, stamp = page(raw, str(today.year), today)
    events = []
    for tile in root.xpath('//a[@class="tile"]'):
        path = tile.get('href', '')
        match = EVENT.fullmatch(path)
        if not match or int(match[1]) != today.year:
            continue
        text = tile.xpath('.//span[@class="sub"]')[0].text_content()
        dates = text.split(' · ')[0].split(' to ')
        try:
            start, end = map(date_of, dates)
        except ValueError:
            continue
        if start <= min(today, stamp) and end >= start:
            title = tile.xpath('.//span[@class="ttl"]')[0].text_content().strip()
            events.append((start, end, path, title))
    return max(events, default=None)


def parse_match(node, title, start, end, stamp):
    event, _, label, day, *_ = [x.text_content().strip() for x in node.xpath('./div[1]/span')]
    category, stage = label.split(' ', 1)
    count = RULES['CATEGORIES'][category][2]
    date = date_of(day)
    if event != title or not start <= date <= min(end, stamp) or stage not in ('Final', 'Semi-final'):
        raise ValueError('event mismatch')
    teams, ids, flags = [], [], []
    for team in node.xpath('.//span[@class="team won" or @class="team lost"]'):
        names, members = [], []
        for link in team.xpath('.//a'):
            identity = re.fullmatch(r'/players/[a-z0-9-]+-([1-9]\d*)', link.get('href', ''))
            name = ' '.join(link.text_content().split())
            if not identity or not name or len(name) > 100:
                raise ValueError('player identity')
            names.append(name)
            members.append(identity[1])
        if len(members) != count:
            raise ValueError('team size')
        teams.append(' / '.join(names))
        ids.append(sorted(members))
        flags.append(team.get('class') == 'team won')
    if len(ids) != 2 or len(set(ids[0] + ids[1])) != 2 * count or sum(flags) != 1:
        raise ValueError('participants')
    score, = node.xpath('.//span[@class="score"]')
    summary, = score.xpath('./span[@class="games"]')
    games = [list(map(int, part.split('-'))) for part in (score.text or '').split()]
    sets = list(map(int, summary.text_content().strip().removeprefix('games ').split('-')))
    RULES['validated_result'](dict(games=games, sets=sets, winner=flags.index(True)+1))
    return dict(date=date.isoformat(), category=category, stage=stage, teams=teams,
                playerIds=ids, games=games, score=sets, winner=flags.index(True)+1)


def collect(raw, event, today, now):
    start, end, path, title = event
    root, stamp = page(raw, title, today)
    rows, seen = [], set()
    for node in root.xpath('//li[@class="match"]'):
        try:
            row = parse_match(node, title, start, end, stamp)
        except (ValueError, KeyError, IndexError):
            continue
        keys = {(row['category'], row['stage'], pid) for team in row['playerIds'] for pid in team}
        if keys & seen:
            raise ValueError('duplicate or conflicting match')
        seen.update(keys)
        rows.append(row)
    if not rows:
        raise ValueError('no validated results')
    return dict(provider='Badmintok', source=BASE+path, tournament=title, sourceUpdated=stamp.isoformat(),
                checkedAt=now.isoformat(), matches=rows)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def fetch(path):
    request = urllib.request.Request(BASE+path, headers={'User-Agent': AGENT})
    with urllib.request.build_opener(NoRedirect).open(request, timeout=12) as response:
        raw = response.read(3_000_001)
        if response.status != 200 or len(raw) > 3_000_000:
            raise ValueError('invalid response')
        return raw


def refresh(read, now, get=fetch):
    def load(name):
        try:
            return json.loads(read(name))
        except FileNotFoundError:
            return {}

    def encode(obj):
        return (json.dumps(obj, ensure_ascii=False, separators=(',', ':'))+'\n').encode()

    state, prior = load(STATE), load(DATA)
    if state and dt.datetime.fromisoformat(state['nextCheck']) > now:
        return {}
    today = now.astimezone(ZoneInfo('Asia/Bangkok')).date()
    retry = now + dt.timedelta(days=1)
    assets = {}
    try:
        robots = urllib.robotparser.RobotFileParser()
        robots.parse(get('/robots.txt').decode().splitlines())

        def public(path):
            if not robots.can_fetch(AGENT, BASE+path):
                raise ValueError('access restricted')
            return get(path)

        event = latest(public('/tournaments/'+str(today.year)), today)
        if not event:
            raise ValueError('no dated event')
        doc = collect(public(event[2]), event, today, now)
        if prior:
            if (doc['sourceUpdated'] < prior['sourceUpdated'] or
                    max(x['date'] for x in doc['matches']) < max(x['date'] for x in prior['matches'])):
                raise ValueError('older snapshot')
            if doc['source'] == prior['source'] and not all(x in doc['matches'] for x in prior['matches']):
                raise ValueError('partial or conflicting snapshot')
        if any(prior.get(k) != v for k, v in doc.items() if k != 'checkedAt'):
            assets[DATA] = encode(doc)
        status = 'verified'
    except urllib.error.HTTPError as exc:
        status = 'http_'+str(exc.code)
        if exc.code in (401, 402, 403):
            retry = now + dt.timedelta(days=30)
        hint = exc.headers.get('Retry-After', '')
        if hint:
            try:
                retry = max(retry, now+dt.timedelta(seconds=int(hint)) if hint.isdecimal()
                            else parsedate_to_datetime(hint))
            except (ValueError, TypeError, OverflowError):
                pass
    except (OSError, IndexError, KeyError, ValueError) as exc:
        status = 'retained_'+type(exc).__name__
    if status != 'verified':
        print('::warning::Badmintok supplement unavailable, retaining existing results', status)
    assets[STATE] = encode(dict(attemptedAt=now.isoformat(), nextCheck=retry.isoformat(), status=status))
    return assets
