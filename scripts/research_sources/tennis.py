"""Count public tennis reference records. Do not attach scores to tournament dates."""
import csv
import datetime as dt
import io
import json
import re
from collections import Counter, defaultdict
from functools import partial
from urllib.parse import quote

_ARCHIVE = 'serve-and-volley/atp-world-tour-tennis-data'
_TOUR_ID = {
    '536': ('ATP', r'[A-Z0-9]{4}'),
    '597': ('WTA', r'[1-9][0-9]{2,7}'),
    '8618': ('ITF', r'[a-zA-Z0-9-]+/[1-9][0-9]+/[a-zA-Z]{3}'),
}


def _players(raw, prop):
    """Count unambiguous human-to-tour ID pairs within the bounded sample."""
    doc = json.loads(raw)
    if set(doc['head']['vars']) != {'player', 'tourId'}:
        raise ValueError('Unexpected Wikidata columns')
    rows = doc['results']['bindings']
    if not isinstance(rows, list) or len(rows) > 500:
        raise ValueError('Unexpected Wikidata sample')
    by_person, by_id = defaultdict(set), defaultdict(set)
    for binding in rows:
        if not isinstance(binding, dict):
            continue
        player, external = binding.get('player'), binding.get('tourId')
        if not isinstance(player, dict) or not isinstance(external, dict):
            continue
        uri, key = player.get('value'), external.get('value')
        if player.get('type') != 'uri' or not isinstance(uri, str) or not re.fullmatch(
                r'https?://www\.wikidata\.org/entity/Q[1-9][0-9]*', uri):
            continue
        if external.get('type') != 'literal' or not isinstance(key, str):
            continue
        if not re.fullmatch(_TOUR_ID[prop][1], key):
            continue
        person = uri.rsplit('/', 1)[-1]
        by_person[person].add(key)
        by_id[key].add(person)
    return [None for keys in by_person.values()
            if len(keys) == 1 and len(by_id[next(iter(keys))]) == 1]


def _rows(raw, width, key):
    # The three published files are headerless. Reject schema changes and
    # withhold repeated keys rather than choosing a version arbitrarily.
    rows = list(csv.reader(io.StringIO(raw.decode('utf-8-sig')), strict=True))
    if not rows or any(len(row) != width for row in rows):
        raise ValueError('Unexpected ATP archive layout')
    counts = Counter(row[key] for row in rows)
    return (row for row in rows if row[key] and counts[row[key]] == 1)


def _tournaments(raw):
    dates = []
    for row in _rows(raw, 31, 0):
        if not row[3].strip() or not row[4].isdigit() or row[0] != row[8] + '-' + row[4]:
            continue
        try:
            day = dt.date.fromisoformat(row[7].replace('.', '-'))
        except ValueError:
            continue
        if 2020 <= day.year <= 2022 and list(map(str, (day.year, day.month, day.day))) == row[8:11]:
            dates.append(day.isoformat())
    return dates


def _scores(raw):
    # Only tournament start/end are known. Exclude walkovers, retirements,
    # defaults and scores inconsistent with the declared set counts.
    matches = []
    for row in _rows(raw, 36, 34):
        winner, loser, key = row[20], row[23], row[34]
        if not re.fullmatch(r'202[0-2]-[0-9]+', row[0]) or not key.startswith(row[0] + '-'):
            continue
        if not winner or not loser or winner == loser or not key.endswith('-' + winner + '-' + loser):
            continue
        if row[28] not in ('2', '3') or row[29] not in ('0', '1', '2') or row[28] <= row[29]:
            continue
        sets = row[27].split()
        if len(sets) != int(row[28]) + int(row[29]):
            continue
        wins = []
        for token in sets:
            # A three-digit extended set such as 108 means 10 games to 8.
            m = re.fullmatch(r'([0-9]{2,4})(?:\([0-9]+\))?', token)
            if not m:
                break
            games = m[1]
            split = (len(games) + 1) // 2
            a, b = int(games[:split]), int(games[split:])
            high, low = max(a, b), min(a, b)
            if not (high == 4 and low < 4 or high == 6 and low < 5
                    or high == 7 and low in (5, 6)
                    or high > 7 and (high - low == 2 or (high, low) == (13, 12))):
                break
            wins.append(a > b)
        if len(wins) == len(sets) and wins[-1] and sum(wins) == int(row[28]):
            matches.append(None)
    return matches


def _serves(raw):
    observations = []
    for row in _rows(raw, 59, 0):
        if not row[0].startswith('2022-') or not row[5] or not row[32] or row[5] == row[32]:
            continue
        if not row[0].endswith('-' + row[5] + '-' + row[32]):
            continue
        # Both competitors must have usable first-serve denominators.
        if all(row[i].isdigit() and row[i+1].isdigit() and
               int(row[i+1]) > 0 and int(row[i]) <= int(row[i+1]) for i in (9, 36)):
            observations.append(None)
    return observations


def sources(day: dt.date):
    """Fixed historical editions and undated identity samples, not daily feeds."""
    for slug, name, unit, path, parse, note in (
        ('tournaments', 'รายการ ATP ปี 2020–22', 'รายการ',
         '1_tournaments/tournaments_2020-2022.csv', _tournaments, 'วันที่เริ่มรายการ'),
        ('scores', 'ผล ATP ปี 2020–22', 'คู่',
         '2_match_scores/match_scores_2020-2022.csv', _scores, 'คู่ที่มีสกอร์ครบ ไม่ระบุวันแข่งรายคู่'),
        ('serves', 'สถิติเสิร์ฟ ATP ปี 2022', 'คู่',
         '3_match_stats/match_stats_2022.csv', _serves, 'สถิติเสิร์ฟทั้งสองฝ่าย ไม่ระบุวันแข่งรายคู่'),
    ):
        yield dict(id='tennis-sv-' + slug, sport='tennis', name=name, unit=unit,
                   provider='serve-and-volley',
                   url='https://raw.githubusercontent.com/' + _ARCHIVE + '/master/csv/' + path,
                   link='https://github.com/' + _ARCHIVE + '#license', parse=parse,
                   note=note + ' · คลังย้อนหลังของ serve-and-volley ระบุ CC BY 4.0 แสดงเฉพาะยอดนับ')
    for prop, (tour, _) in _TOUR_ID.items():
        query = (f'SELECT DISTINCT ?player ?tourId WHERE {{ ?player wdt:P{prop} ?tourId ; '
                 'wdt:P31 wd:Q5. } ORDER BY ?player ?tourId LIMIT 500')
        yield dict(id='tennis-wikidata-' + tour.lower(), sport='tennis', unit='คน',
                   name='รหัสนักเทนนิส ' + tour, provider='Wikidata',
                   url='https://query.wikidata.org/sparql?format=json&query=' + quote(query),
                   link='https://www.wikidata.org/wiki/Property:P' + prop,
                   parse=partial(_players, prop=prop),
                   note='CC0 · ตัวอย่างไม่เกิน 500 แถว นับรหัสที่จับคู่ได้หนึ่งต่อหนึ่งในชุดนี้ ผู้เล่นอาจซ้ำข้ามแหล่ง')
