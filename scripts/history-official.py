"""Supplement dated ranking releases with federation archives for match histories.

Fetching is separated from staging. Incomplete responses never erase previously
observed ranks. The BWF supplement includes only the first page of each release,
keeping the more complete live feed in preference to an overlapping date.
"""
from datetime import date, datetime, timezone
import gzip
from html import unescape
import json
import math
from pathlib import Path
import re
import time
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
BASE = 'data/history-official/'
BWF = 'https://extranet-lv.bwfbadminton.com/api/vue-ranking'
CATS = {6: 'MS', 7: 'WS', 8: 'MD', 9: 'WD', 10: 'XD'}
PAGE_SIZE = 500


def packed(obj):
    return gzip.compress(json.dumps(obj, ensure_ascii=False, allow_nan=False,
                                    separators=(',', ':'), sort_keys=True).encode(), mtime=0)


def read(url):
    with urlopen(Request(url, headers={'User-Agent': 'Rallybook/1.0 (sports ranking history)'}), timeout=14) as r:
        if r.url != url:
            raise ValueError('Unexpected redirect')
        data = r.read(2_000_001)
        if len(data) > 2_000_000:
            raise ValueError('Oversize ranking response')
        return data


def weeks(response, today):
    dates = {}
    ids = set()
    for row in response:
        day = date.fromisoformat(row['date'][:10])
        pid = row['id']
        if type(pid) is not int or pid <= 0 or day in dates or pid in ids:
            raise ValueError('BWF calendar conflict')
        if day <= today:
            dates[day] = pid
            ids.add(pid)
    return sorted(dates.items(), reverse=True)


def bwf_url(cat, issue):
    double = str(cat >= 8).lower()
    return (BWF + f'table?rankId=2&catId={cat}&publicationId={issue}&doubles={double}'
            f'&searchKey=&pageKey={PAGE_SIZE}&page=1&drawCount=1')


def bwf_issue(cat, day, pid, result):
    if (result['current_page'] != 1 or int(result['per_page']) != PAGE_SIZE
            or result['total'] < PAGE_SIZE or len(result['data']) != PAGE_SIZE):
        raise ValueError('Incomplete BWF first page')
    rows = []
    seen = {}
    for record in result['data']:
        if record['ranking_publication_id'] != pid or record['ranking_category_id'] != cat:
            raise ValueError('Wrong BWF issue or category')
        rank = record['rank']
        points = float(record['points'])
        if (type(rank) is not int or rank < 1 or not math.isfinite(points) or points < 0
                or (not rows and rank != 1) or (rows and rank < rows[-1][0])):
            raise ValueError('Invalid BWF rank')
        ids, names, nations = [], [], []
        if (record['player2_id'] is not None) != (cat >= 8):
            raise ValueError('Unexpected BWF discipline')
        for pos in (1, 2) if cat >= 8 else (1,):
            person = record[f'player{pos}_model']
            if not person:
                break
            member = str(person['id'])
            if (not member.isdigit() or int(member) < 1 or member in ids
                    or member != str(record[f'player{pos}_id'])):
                raise ValueError('Wrong BWF identity')
            name = ' '.join(unescape(re.sub('<[^>]*>', '', person['name_display_bold'])).split())
            if not name:
                break
            ids.append(member)
            names.append(name)
            nations.append((record.get(f'p{pos}_country_model') or {}).get('name') or '')
        else:
            key = 'bwf-' + '+'.join(sorted(ids))
            row = [rank, key, ' / '.join(names), points, ' / '.join(dict.fromkeys(nations))]
            # Tied entries on some historic pages repeat verbatim. Keep only
            # identical observations and reject any conflicting issue.
            if key in seen:
                if seen[key] != row:
                    raise ValueError('Conflicting BWF identity')
                continue
            seen[key] = row
            rows.append(row)
    if len(rows) < PAGE_SIZE * .95:
        raise ValueError('Too few BWF identities')
    return dict(key='BD-' + CATS[cat], date=day.isoformat(), source=bwf_url(cat, pid),
                mode='official', rows=rows, firstPageOnly=True)


def collect_bwf(book, today, budget=4, fetch=read, skip=()):
    releases = weeks(json.loads(fetch(BWF + 'week?rankId=2&catId=6')), today)
    done = 0
    for day, pid in releases:
        for cat, group in CATS.items():
            key = 'BD-' + group
            if day.isoformat() in book.get(key, {}) or (key, day.isoformat()) in skip:
                continue
            if done >= budget:
                return
            done += 1
            time.sleep(.75)
            try:
                raw = json.loads(fetch(bwf_url(cat, pid)))
                doc = bwf_issue(cat, day, pid, raw['results'])
            except (OSError, ValueError, TypeError, KeyError, IndexError) as exc:
                print('BWF archive deferred', day, group, type(exc).__name__, str(exc)[:85], flush=True)
                if isinstance(exc, OSError):
                    return
                continue
            book.setdefault(key, {})[doc['date']] = doc
            print('BWF archive', group, day, len(doc['rows']), flush=True)

FIDE_PROFILE = 'https://ratings.fide.com/a_top_records.phtml?event={id}'
FIDE_GROUPS = {'Players': 'open', 'Women': 'women', 'Juniors': 'juniors', 'Girls': 'girls'}
FIDE_BEGIN = date(2024, 11, 1)


def fide_pool(archive):
    """Build a finite set of IDs to query. Never use a computed rank as a result."""
    players = {}
    for group in FIDE_GROUPS.values():
        for day, doc in sorted(archive.get('CH-' + group, {}).items(), reverse=True):
            for _, pid, name, *_ in doc['rows']:
                if re.fullmatch(r'fide-[1-9][0-9]*', pid) and name:
                    players.setdefault(pid, name)
    return players


def fide_profile(body, today):
    """Only accept standard Top 100 Records. No ties are reconstructed from Elo."""
    if body.strip() == 'No record found':
        return {}
    if not all(('>' + name + '<') in body for name in ('Period', 'Position', 'Rating')):
        raise ValueError('Unexpected FIDE profile')
    records = {}
    for tr in re.findall('<tr[^>]*>(.*?)</tr>', body, re.S | re.I):
        cells = [unescape(re.sub('<[^>]+>', '', x)).strip()
                 for x in re.findall('<td[^>]*>(.*?)</td>', tr, re.S | re.I)]
        if len(cells) != 5:
            continue
        m = re.fullmatch(r'Top 100 (Players|Women|Juniors|Girls) ([a-zA-Z]+ [0-9]{4})', cells[0])
        if not m or int(m[2][-4:]) < FIDE_BEGIN.year:
            continue
        stamp = datetime.strptime(m[2], '%B %Y').date()
        if stamp < FIDE_BEGIN or stamp > today:
            continue
        rank, elo = int(cells[1]), int(cells[3])
        key = ('CH-' + FIDE_GROUPS[m[1]], stamp.isoformat())
        # In Dec 2024 FIDE labels both youth lists "Juniors" (e.g. profiles
        # 13719688 and 35028600 both report #20 with different Elo). Never
        # infer a category or expose this disputed list as official.
        if key == ('CH-juniors', '2024-12-01'):
            continue
        # A few profile histories include ranks beyond the captioned list.
        if rank > 100:
            continue
        if rank < 1 or not 1000 <= elo <= 3000 or key in records:
            raise ValueError('Conflicting FIDE record')
        records[key] = (rank, elo)
    return records


def insert_fide(book, pid, name, records):
    for (key, stamp), (rank, elo) in records.items():
        doc = book.setdefault(key, {}).setdefault(stamp, dict(
            key=key, date=stamp, mode='official', source=FIDE_PROFILE, partial=True, rows=[]))
        if any(r[1] == pid for r in doc['rows']):
            continue
        doc['rows'].append([rank, pid, name, elo, ''])
        doc['rows'].sort(key=lambda row: (row[0], row[1]))


def collect_fide(book, pool, today, budget, fetch=read, checked=None):
    """Cycle through the candidate list once. The existing FIDE feed handles new months."""
    seen = {r[1] for versions in book.values() for doc in versions.values() for r in doc['rows']}
    for pid, name in pool.items():
        if pid in seen or checked is not None and pid in checked:
            continue
        if budget < 1:
            return
        budget -= 1
        time.sleep(1)
        try:
            url = FIDE_PROFILE.format(id=pid[5:])
            records = fide_profile(fetch(url).decode('utf-8-sig'), today)
            insert_fide(book, pid, name, records)
            if checked is not None:
                checked.add(pid)
            print('FIDE historical profile', pid, len(records), flush=True)
        except (OSError, ValueError, TypeError) as exc:
            print('FIDE archive deferred', pid, type(exc).__name__, flush=True)
            if isinstance(exc, OSError):
                return


def merge(groups):
    """Stage only BWF pages. Partial FIDE player records belong to history, not the global table."""
    path = ROOT / BASE / 'BD.json.gz'
    if not path.exists():
        return
    data = json.loads(gzip.decompress(path.read_bytes()))
    for key, releases in data.items():
        if key not in {'BD-' + cat for cat in CATS.values()}:
            raise ValueError('Unexpected BWF key')
        target = groups.setdefault('BD', {}).setdefault(key, {})
        for day, doc in releases.items():
            if (doc.get('mode') != 'official' or doc.get('key') != key or doc.get('date') != day
                    or not doc['source'].startswith(BWF + 'table?rankId=2&')):
                raise ValueError('Invalid BWF release')
            existing = target.get(day)
            if not existing or existing['mode'] != 'official':
                target[day] = doc


def refresh(read_committed, now=None, fetch=read):
    """Bounded daily catch-up through the existing automated sports refresh."""
    today = (now or datetime.now(timezone.utc)).date()
    state_path = BASE + 'checkpoint.json'
    try:
        state = json.loads(read_committed(state_path))
    except (FileNotFoundError, KeyError):
        state = {}
    if state.get('day') == today.isoformat():
        return {}

    def load(path):
        try:
            raw = read_committed(path)
        except (FileNotFoundError, KeyError):
            return {}
        return json.loads(gzip.decompress(raw))

    changes = {}
    for code in ('BD', 'CH'):
        path = BASE + code + '.json.gz'
        book = load(path)
        before = sum(len(doc['rows']) for versions in book.values() for doc in versions.values())
        try:
            if code == 'BD':
                live = load('data/racket-ranks/BD.json.gz')
                skip = {(key, day) for key, issues in live.items() for day, doc in issues.items()
                        if doc.get('mode') == 'official'}
                collect_bwf(book, today, 5, fetch, skip)
            else:
                pool = fide_pool(load('data/world-rank/CH.json.gz'))
                checked = set(state.get('profiles', []))
                # Rotate the starting position to avoid blocking on one missing profile.
                cursor = state.get('cursor', 0) % max(len(pool), 1)
                ids = list(pool)
                ordered = {pid: pool[pid] for pid in ids[cursor:] + ids[:cursor]}
                collect_fide(book, ordered, today, 4, fetch, checked)
                state['profiles'] = sorted(checked)
                state['cursor'] = cursor + 4
        except (ValueError, KeyError, TypeError, OSError, IndexError) as exc:
            print('Retaining federation archive', code, type(exc).__name__, flush=True)
        count = sum(len(doc['rows']) for versions in book.values() for doc in versions.values())
        if count > before:
            changes[path] = packed(book)
    state['day'] = today.isoformat()
    changes[state_path] = json.dumps(state, separators=(',', ':'), sort_keys=True).encode()
    return changes
