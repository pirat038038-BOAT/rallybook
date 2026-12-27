"""Store ESPN regular-season tables separately from estimated pre-game ranks.

Run after center-americas.py. Request at most two seasons per sport and keep
the previous successful snapshot on missing, inconsistent or regressed data.
"""
import argparse
from datetime import datetime, timedelta, timezone
import gzip
import json
import os
from pathlib import Path
import tempfile
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]/'dist/center-feeds'
TARGET = ROOT/'tables.json.gz'
# ESPN path, conferences, divisions per conference, members per division
SPORTS = {'BSMLB': ('baseball/mlb', 2, 3, 5), 'IHNHL': ('hockey/nhl', 2, 2, 8),
          'AFNFL': ('football/nfl', 2, 4, 4)}
UTC = timezone.utc


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def instant(value):
    stamp = datetime.fromisoformat(value.replace('Z', '+00:00'))
    require(stamp.tzinfo, 'missing timezone')
    return stamp.astimezone(UTC)


def load(path):
    with gzip.open(path, 'rt', encoding='utf-8') as src:
        return json.load(src)


def endpoint(code, year):
    season = int(year) + int(code == 'IHNHL')  # ESPN identifies NHL by end year
    return ('https://site.api.espn.com/apis/v2/sports/' + SPORTS[code][0]
            + f'/standings?season={season}&seasontype=2&level=3')


def fetch(url):
    req = Request(url, headers={'Accept': 'application/json', 'User-Agent': 'Rallybook/1.0'})
    with urlopen(req, timeout=8) as response:
        require(response.status == 200 and response.geturl() == url, 'unexpected response')
        raw = response.read(2_000_001)
        require(len(raw) <= 2_000_000, 'oversized response')
    return json.loads(raw)


def participant(entry, code, teams):
    team = entry['team']
    name, uid = team['displayName'], str(team['id'])
    require(uid.isdigit() and name in teams and str(teams[name]['id']) == uid,
            'team identity mismatch ' + name)
    stats = {s['name']: s for s in entry['stats']}

    def number(k):
        n = stats[k]['value']
        require(type(n) in (int, float) and n >= 0 and n == int(n), 'invalid stat ' + k)
        return int(n)

    row = dict(id=uid, team=name, seed=number('playoffSeed'), w=number('wins'), l=number('losses'),
               scored=number('pointsFor'), allowed=number('pointsAgainst'))
    overtime = code == 'IHNHL'
    row['otl' if overtime else 'ties'] = extra = number('otLosses' if overtime else 'ties')
    played = row['w'] + row['l'] + extra
    if 'gamesPlayed' in stats:
        require(number('gamesPlayed') == played, 'invalid W/L record')
    row['played'] = played
    if overtime:
        row['points'] = number('points')
        require(row['points'] == 2*row['w'] + extra, 'invalid NHL points')
    else:
        row['pct'] = stats['winPercent']['displayValue']
        require(0 <= float(row['pct']) <= 1, 'invalid win percentage')
    for k in ('Home', 'Road', 'streak'):
        v = stats.get(k, {}).get('displayValue')
        if isinstance(v, str) and 0 < len(v) <= 24:
            row[k] = v
    return row


def project(doc, code, year, teams, checked, prior=None):
    _, conferences, divisions, size = SPORTS[code]
    season = int(year) + int(code == 'IHNHL')
    require(doc['abbreviation'] == code[2:] and doc['season']['year'] == season,
            'wrong league or season')
    require(instant(doc['season']['startDate']) <= checked, 'future season')
    groups, seen, ids, records = [], set(), set(), {}
    require(len(doc['children']) == conferences, 'partial conferences')
    for conf in doc['children']:
        require(conf['name'] and len(conf['children']) == divisions, 'partial divisions')
        seeds = []
        for div in conf['children']:
            key = str(div['id'])
            require(key.isdigit() and key not in ids and div['name'], 'invalid division')
            ids.add(key)
            standings = div['standings']
            require(standings['season'] == season and standings['seasonType'] == 2,
                    'wrong competition phase')
            rows = [participant(e, code, teams) for e in standings['entries']]
            require(len(rows) == size, 'partial division')
            for row in rows:
                require(row['id'] not in seen, 'duplicate team')
                seen.add(row['id'])
                records[row['id']] = row['played']
                seeds.append(row['seed'])
            groups.append(dict(conference=conf['name'], division=div['name'],
                               rows=sorted(rows, key=lambda row: row['seed'])))
        require(sorted(seeds) == list(range(1, divisions*size + 1)), 'incomplete conference seeds')
    require(sum(records.values()) > 0, 'no scored games')
    if prior:
        require(instant(prior['checkedAt']) <= checked, 'clock regression')
        for g in prior['groups']:
            for row in g['rows']:
                require(records.get(row['id'], -1) >= row['played'], 'played count regressed')
    return dict(code=code, season=year, source=endpoint(code, year), provider='ESPN',
                checkedAt=checked.isoformat(timespec='seconds').replace('+00:00', 'Z'),
                endDate=doc['season']['endDate'], groups=groups)


def refresh(tables):
    changed = False
    for code in SPORTS:
        try:
            feed = load(ROOT/(code[:2] + '.json.gz'))
            require(feed['sport'] == code[:2], 'wrong fixture archive')
            years = sorted({str(int(m['season'])) for m in feed['matches']
                            if m.get('status') == 'completed' and m.get('competition') == code[2:]},
                           reverse=True)[:2]
        except (OSError, ValueError, KeyError, TypeError) as err:
            print(code, 'keeping archive:', err)
            continue
        for year in years:
            old = tables.get(code, {}).get(year)
            now = datetime.now(UTC)
            if old and (instant(old['checkedAt']) >= instant(old['endDate'])
                        or now - instant(old['checkedAt']) < timedelta(minutes=45)):
                continue
            try:
                data = fetch(endpoint(code, year))
                snapshot = project(data, code, year, feed['teams'], datetime.now(UTC), old)
                instant(snapshot['endDate'])
            except HTTPError as err:
                print(code, year, 'keeping archive: HTTP', err.code)
                if err.code in (401, 403, 429):
                    return changed
            except (OSError, ValueError, KeyError, TypeError, OverflowError) as err:
                print(code, year, 'keeping archive:', err)
            else:
                tables.setdefault(code, {})[year] = snapshot
                print(code, year, len(snapshot['groups']), 'divisions', snapshot['checkedAt'])
                changed = True
            time.sleep(0.35)
    return changed


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--refresh', required=True, action='store_true')
    parser.parse_args()
    doc = load(TARGET) if TARGET.exists() else {'version': 1, 'tables': {}}
    require(doc['version'] == 1 and isinstance(doc['tables'], dict), 'unknown table format')
    if refresh(doc['tables']):
        payload = json.dumps(doc, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()
        with tempfile.NamedTemporaryFile(dir=ROOT, delete=False) as tmp:
            tmp.write(gzip.compress(payload, mtime=0))
        os.chmod(tmp.name, 0o644)
        os.replace(tmp.name, TARGET)
    elif not doc['tables']:
        raise SystemExit('No validated standings')
