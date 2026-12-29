"""Dated FIFA schedule archives for football and futsal. No live-to-past lookup."""
from datetime import date, datetime, timezone
import gzip
import json
from pathlib import Path
import re
import runpy
import time

ROOT = Path(__file__).resolve().parents[1]
world = runpy.run_path(str(ROOT / 'scripts/world-rank.py'))
BASE = 'data/history-fifa/'
HOST = 'https://inside.fifa.com'
SPORTS = {'FS': 'futsal', 'FB': 'football'}
SEX = {'men': 1, 'women': 2}


def calendar_url(code, gender):
    path = 'futsal-world-ranking' if code == 'FS' else 'world-ranking'
    return f'{HOST}/fifa-rankings/{path}/{gender}'


def calendar(code, gender, html, today):
    doc = json.JSONDecoder().raw_decode(html.split('"ranking":', 1)[1])[0]
    if doc['gender'] != SEX[gender] or doc['footballType'] != SPORTS[code]:
        raise ValueError('FIFA discipline or gender mismatch')
    rows = {}
    for release in doc['allAvailableDates']:
        uid = release['id']
        # The source table and calendar disagree by weeks for these IDs.
        # Keep them out of rotation until FIFA resolves the conflict.
        if uid in {'id14528', 'id14530women', 'ranking_20190927'}:
            continue
        if code == 'FS':
            valid = re.fullmatch('id[0-9]+' + gender, uid)
        else:
            sex = 'Male' if gender == 'men' else 'Female'
            valid = re.fullmatch('FRS_' + sex + '_Football_[0-9]{8}', uid)
            if gender == 'women' and re.fullmatch('ranking_[0-9]{8}', uid):
                valid = True
        if not valid:
            continue
        day = date.fromisoformat(release['date'])
        if day > today:
            continue
        if uid in rows or day in rows.values():
            raise ValueError('Duplicate FIFA calendar release')
        rows[uid] = day
    return rows


def rank_url(code, gender, uid):
    if uid.startswith('FRS_'):
        return (f'{HOST}/api/live-world-ranking/get-rankings?mode=schedule&gender={SEX[gender]}'
                f'&locale=en&scheduleId={uid}&rankingType=football')
    return f'{HOST}/api/ranking-overview?locale=en&dateId={uid}&rankingType={SPORTS[code]}'


def parse(code, gender, uid, day, result, today):
    # FRS identifiers name the start of a match window, not its publication day.
    # Resolve them exclusively through FIFA's calendar and the schedule endpoint.
    entries = result['rankings']
    scheduled = uid.startswith('FRS_')
    if scheduled and result.get('total') != len(entries):
        raise ValueError('Incomplete FIFA schedule')
    stamp = day
    if not scheduled:
        # Futsal calendar entries may predate publication by one day. Use
        # the actual release. Reject conflicts, including Oct/Nov 2024.
        dates = {date.fromisoformat(v['lastUpdateDate'][:10]) for v in entries}
        stamp, = dates
        if not 0 <= (stamp - day).days <= int(code == 'FS'):
            raise ValueError('FIFA publication date mismatch')
    if stamp > today:
        raise ValueError('Future FIFA release')
    rows = []
    countries = set()
    for record in entries:
        item = record if scheduled else record['rankingItem']
        rank = item.get('rank')
        if rank is None or rank == 0:
            continue
        cc = item['countryCode']
        name = item['teamName'] if scheduled else item['name']
        if (type(rank) is not int or rank < 1 or not re.fullmatch('[A-Z]{3}', cc)
                or cc in countries or not name or not str(item['idTeam']).isdigit()):
            raise ValueError('Inconsistent FIFA team')
        countries.add(cc)
        rows.append([rank, name, name, item['totalPoints'], cc])
    if len(rows) < (60 if code == 'FS' else 80) or min(x[0] for x in rows) != 1:
        raise ValueError('Incomplete FIFA list')
    release = world['release'](code + '-' + gender, stamp.isoformat(), rank_url(code, gender, uid), rows)
    release.update(calendar=calendar_url(code, gender), calendarDay=day.isoformat(), scheduleId=uid)
    return release


def refresh(read_committed, budget=3, fetch=None, now=None):
    """Use the hourly job, requesting only outstanding editions once per UTC day."""
    today = (now or datetime.now(timezone.utc)).date()
    fetch = fetch or world['get']
    def read(path):
        try:
            data = read_committed(path)
        except (FileNotFoundError, KeyError):
            return {}
        return json.loads(gzip.decompress(data) if path.endswith('.gz') else data)

    state = read(BASE + 'checkpoint.json')
    if state.get('day') == str(today):
        return {}
    changes = {}
    for code in SPORTS:
        filename = BASE + code + '.json.gz'
        book = read(filename)
        legacy = read('data/world-rank/' + code + '.json.gz')
        count = 0
        for gender in SEX:
            key = code + '-' + gender
            known = {r.get('scheduleId') for r in book.get(key, {}).values()}
            present = {date for date, doc in legacy.get(key, {}).items() if doc.get('mode') == 'official'}
            try:
                raw = fetch(calendar_url(code, gender)).decode('utf-8')
                releases = calendar(code, gender, raw, today)
                pending = [(uid, d) for uid, d in releases.items()
                           if uid not in known and str(d) not in present]
                for uid, day in pending[:budget]:
                    time.sleep(.65)
                    try:
                        doc = parse(code, gender, uid, day, json.loads(fetch(rank_url(code, gender, uid))), today)
                    except (ValueError, KeyError, IndexError, TypeError) as err:
                        print('FIFA release deferred', key, uid, type(err).__name__, flush=True)
                        continue
                    if doc['date'] in book.get(key, {}):
                        continue
                    world['insert'](book, [doc])
                    count += 1
            except (OSError, ValueError, IndexError, KeyError, TypeError) as err:
                print('FIFA source retained', key, type(err).__name__, flush=True)
                if getattr(err, 'code', None) in (403, 429):
                    changes[BASE + 'checkpoint.json'] = json.dumps(dict(day=str(today))).encode()
                    if count:
                        changes[filename] = world['packed'](book)
                    return changes
        if count:
            changes[filename] = world['packed'](book)
    changes[BASE + 'checkpoint.json'] = json.dumps(dict(day=str(today))).encode()
    return changes
