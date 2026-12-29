"""Dated US college polls carried by ESPN. Never league standings or world ranks."""
import argparse
from bisect import bisect_left
from collections import Counter
from datetime import date, datetime, timedelta, timezone
import gzip
import json
from pathlib import Path
import re
import runpy
import subprocess
import time
from typing import NamedTuple
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
BASE = 'data/history-extra-leagues/'
world = runpy.run_path(str(ROOT / 'scripts/world-rank.py'))
ET = ZoneInfo('America/New_York')


class Poll(NamedTuple):
    league: str
    gender: str
    slug: str
    poll: int
    title: str
    size: int
    # Approximate week 1 for discovery only, never an effective or publication date.
    anchor: str
    weeks: int
    end_year: bool = False


POLLS = {
    'AF-AF7482BED6D': Poll('NCAA FBS', 'Men', 'football/college-football', 1,
                          'AP Top 25', 25, '08-30', 16),
    'BB-XBB0003': Poll('NCAA Division I', 'Men', 'basketball/mens-college-basketball', 1,
                       'AP Top 25', 25, '11-02', 22, True),
    'BB-XBB0004': Poll('NCAA Division I Women', 'Women', 'basketball/womens-college-basketball', 1,
                       'AP Top 25', 25, '11-02', 22, True),
    'VB-XVB0169': Poll('NCAA Division I', 'Women', 'volleyball/womens-college-volleyball', 89,
                       "AVCA Division I Women's Top 25 Poll", 25, '08-17', 17),
    'BS-BS984E6DB88': Poll('NCAA Baseball', 'Men', 'baseball/college-baseball', 10543,
                           'D1Baseball.com Top 25', 25, '02-09', 18),
    'IH-IH38B02713E': Poll("NCAA Men's Ice Hockey", 'Men', 'hockey/mens-college-hockey', 10624,
                          "USCHO Men's Poll", 20, '09-29', 28, True),
    'IH-IHA52D2CA1F': Poll("NCAA Women's Ice Hockey", 'Women', 'hockey/womens-college-hockey', 10604,
                          "USCHO Women's Poll", 15, '09-22', 28, True),
    'FB-XFBDDF1FFDAE': Poll('NCAAM Soccer', 'Men', 'soccer/usa.ncaa.m.1', 85,
                           "United Soccer Coaches Men's Top 25 Poll", 25, '08-18', 16),
    'FB-XFBC7E8CB59D': Poll('NCAAW Soccer', 'Women', 'soccer/usa.ncaa.w.1', 86,
                           "United Soccer Coaches/IWSOC Women's Top 25 Poll", 25, '08-11', 17),
}


def fetch(url):
    return json.loads(subprocess.check_output(
        ['curl', '--proto', '=https', '--max-time', '8', '--max-filesize', '3000000', '-fs', url],
        timeout=10))


def directory(p):
    return f'https://site.api.espn.com/apis/site/v2/sports/{p.slug}/teams?limit=1000'


def season_url(p, year):
    path = p.slug.replace('/', '/leagues/')
    return f'https://sports.core.api.espn.com/v2/sports/{path}/seasons/{year}'


def source(p, year, week):
    phase = 1 if p.slug.startswith('soccer/') else 2
    return f'{season_url(p, year)}/types/{phase}/weeks/{week}/rankings/{p.poll}'


def canon(ref):
    return ref.split('?')[0].replace('http://', 'https://', 1)


def stamp(value):
    t = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if t.tzinfo is None:
        raise ValueError('Unconfirmed timestamp')
    return t.astimezone(ET)


def fold(name):
    return ' '.join(name.casefold().removesuffix(' (women)').split())


def teams(data, soccer=False):
    entries = data['sports'][0]['leagues'][0]['teams']
    result = {}
    counts = Counter()
    for entry in entries:
        team = entry['team']
        key = str(team['id'])
        name = (team['location'] if soccer else team['displayName']).strip()
        if key in ("-1", "-2") and name.startswith("TBD"):
            continue
        if key in result or not key.isdigit() or not name:
            raise ValueError('Invalid ESPN team')
        counts[fold(name)] += 1
        result[key] = name
    return {k: v if counts[fold(v)] == 1 else None for k, v in result.items()}


def parse(key, year, week, data, names, getter=fetch):
    p = POLLS[key]
    url = source(p, year, week)
    if (canon(data['$ref']) != url or data['name'] != p.title or str(data['id']) != str(p.poll)
            or data['season']['year'] != year):
        raise ValueError('Wrong poll or season')
    published = stamp(data['date']).date()
    if data.get('lastUpdated') and stamp(data['lastUpdated']).date() < published:
        raise ValueError('Contradictory issue dates')
    if (year != published.year + int(p.end_year and published.month >= 7)
            or not p.size <= len(data['ranks']) <= p.size + 2):
        raise ValueError('Incomplete or out-of-season poll')
    rows = []
    names = names.copy()
    supplements = []
    for record in data['ranks']:
        path = canon(record['team']['$ref'])
        pid = path.rsplit('/', 1)[-1]
        rank = record['current']
        if (not pid.isdigit() or path != season_url(p, year) + '/teams/' + pid or type(rank) != int
                or not 1 <= rank <= p.size):
            raise ValueError('Incorrect rank or team reference')
        if pid not in names and len(supplements) < 2:
            # Some season-specific teams are absent from the general directory.
            team = getter(path)
            if canon(team['$ref']) != path or str(team['id']) != pid:
                raise ValueError('Wrong team')
            label = team['location'] if key.startswith('FB-') else team['displayName']
            if any(x and fold(x) == fold(label) for x in names.values()):
                raise ValueError('Ambiguous team name')
            names[pid] = label
            supplements.append(path)
        rows.append([rank, 'espn-' + pid, names[pid], None])
    if min(row[0] for row in rows) != 1:
        raise ValueError('Missing poll leader')
    doc = world['release'](key, str(published), url, rows, mode='poll')
    doc.update(season=year, week=week, title=p.title, directory=directory(p),
               updated=data.get('lastUpdated'), supplements=supplements)
    return doc


def apply(code, meta, records):
    """Look up the last issue by date, not the last appearance of a particular team."""
    counts = Counter()
    path = ROOT / (BASE + code + '.json.gz')
    if code not in {key[:2] for key in POLLS} or not path.is_file():
        return counts
    with gzip.open(path) as f:
        archive = json.load(f)
    for uid, rows in records.items():
        m = meta[uid]
        key = m.get('division')
        p = POLLS.get(key)
        if (not p or not key.startswith(code+'-') or m.get('league') != p.league
                or (m.get('gender') or '').casefold() != p.gender.casefold()):
            continue
        issues = archive.get(key, {})
        dates = sorted(issues)
        tables = {}
        for row in rows:
            if row.get('status') != 'completed' or any(row.get('historyRanks') or ()):
                continue
            try:
                instant = stamp(row['start'])
            except (KeyError, ValueError, TypeError, AttributeError):
                continue
            day = instant.date()
            index = bisect_left(dates, str(day)) - 1
            if index < 0 or str(day) in issues:
                continue  # Time of publication is not reliable on the day of issue.
            issue = dates[index]
            doc = issues[issue]
            season = day.year + int(p.end_year and day.month >= 7)
            if (day - date.fromisoformat(issue) > timedelta(days=7) or doc['season'] != season
                    or doc['mode'] != 'poll' or doc['date'] != issue or doc['key'] != key
                    or doc['source'] != source(p, doc['season'], doc['week'])
                    or doc['title'] != p.title or doc.get('updated') and stamp(doc['updated']) >= instant):
                continue
            if issue not in tables:
                tables[issue] = {fold(name): [rank, key+'-poll', p.title+' · ESPN', issue,
                                              doc['source'], 'poll', pid]
                                 for rank, pid, name, _ in doc['rows']}
            pair = [tables[issue].get(fold(row[side])) for side in 'ab']
            if any(pair) and pair[0] != pair[1]:
                row['historyRanks'] = pair
                counts['poll'] += sum(bool(r) for r in pair)
    return counts


def candidates(p, day):
    """Probe adjacent week identifiers. Only the response date is used in joins."""
    for year in (day.year, day.year-1):
        first = date.fromisoformat(f'{year}-{p.anchor}')
        week = (day-first).days // 7 + 1
        if 0 <= week <= p.weeks + 1:
            for i in (week, week-1, week+1):
                if 1 <= i <= p.weeks:
                    yield year + int(p.end_year), i


def refresh(read_committed, now=None, getter=fetch, budget=2):
    day = (now or datetime.now(timezone.utc)).astimezone(ET).date()
    statefile = BASE + 'checkpoint.json'

    def read(path):
        try:
            raw = read_committed(path)
        except (KeyError, FileNotFoundError):
            return {}
        return json.loads(gzip.decompress(raw) if path.endswith('.gz') else raw)

    if read(statefile).get('through', '') >= str(day):
        return {}
    output = {}
    for code in sorted({k[:2] for k in POLLS}):
        path = BASE + code + '.json.gz'
        archive = read(path)
        changed = False
        for key, p in POLLS.items():
            if not key.startswith(code+'-'):
                continue
            names = None
            issues = archive.get(key, {})
            saved = {doc['source'] for doc in issues.values()}
            pending = [(y, w) for y, w in candidates(p, day) if source(p,y,w) not in saved]
            for year, week in pending[:budget]:
                try:
                    data = getter(source(p, year, week))
                    names = names or teams(getter(directory(p)), key.startswith('FB-'))
                    doc = parse(key, year, week, data, names, getter)
                    if doc['date'] <= str(day) and doc['date'] not in issues:
                        issues[doc['date']] = doc
                        archive[key] = issues
                        changed = True
                except (ValueError, KeyError, IndexError, AttributeError, TypeError, OSError, subprocess.SubprocessError) as exc:
                    print('Poll unavailable', key, year, week, type(exc).__name__, flush=True)
                time.sleep(.7)
        if changed:
            output[path] = world['packed'](archive)
    output[statefile] = json.dumps({'through':str(day)}).encode()
    return output


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--refresh', action='store_true', required=True)
    parser.parse_args()
    for filename, data in refresh(lambda path: (ROOT/path).read_bytes()).items():
        path = ROOT/filename
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix('.new')
        tmp.write_bytes(data)
        tmp.replace(path)
