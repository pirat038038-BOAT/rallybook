"""Combine two pinned public-domain national team score archives for the player view.

python scripts/research_sources/player_international.py --cache /tmp/football-intl --download

Omit --download to rebuild offline from the verified CSVs. Updating a snapshot
requires reviewing that revision's README, LICENSE, dates and SHA-256 first.
The score reported in results.csv includes extra time when played and excludes
shootouts. No periods, regulation-only outcomes, kickoffs or odds are supplied.
"""
import argparse
from collections import Counter
import csv
import datetime as dt
import gzip
import hashlib
import io
import json
from pathlib import Path
import re
import unicodedata
from urllib.request import Request, urlopen


TARGET = Path(__file__).resolve().parents[2] / 'dist/research-data/player-football.json.gz'
HEADERS = ['date', 'home_team', 'away_team', 'home_score', 'away_score',
           'tournament', 'city', 'country', 'neutral']
MAX_BYTES = 8_000_000
# Each end bound is the date of the pinned source revision.
FEEDS = {
    'men': dict(
        provider='martj42 · ทีมชาติชาย', repo='international_results',
        revision='ca84241bb3eed854a1956a2fab442fe4daad40dd',
        sha256='c1773d3e75629ceaa8215f09173f00a9053c04ecfb6bd1beb0b76080b1528dfb',
        license='CC0 1.0', first='1872-11-30', through='2026-11-23',
    ),
    'women': dict(
        provider='martj42 · ทีมชาติหญิง', repo='womens-international-results',
        revision='f5b425a1685704ff849e963d4cef6a44d9c748c6',
        sha256='ac37dd4b3e423c0d4507e99603124ce4837bda490d7f88feaab2f30a0dbda952',
        license='The Unlicense', first='1956-09-23', through='2026-12-06',
    ),
}


def raw_url(feed):
    return ('https://raw.githubusercontent.com/martj42/' + feed['repo'] + '/' +
            feed['revision'] + '/results.csv')


def checked(data, feed):
    if len(data) > MAX_BYTES or hashlib.sha256(data).hexdigest() != feed['sha256']:
        raise ValueError('Unverified CSV for ' + feed['repo'])
    return data


def load(cache, feed, download):
    target = cache / (feed['repo'] + '.csv')
    if download:
        request = Request(raw_url(feed), headers={'User-Agent': 'RallybookResearch/1.0'})
        with urlopen(request, timeout=45) as response:
            data = checked(response.read(MAX_BYTES + 1), feed)
        cache.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return data
    with target.open('rb') as stream:
        return checked(stream.read(MAX_BYTES + 1), feed)


def clean(value):
    if not isinstance(value, str) or len(value) > 120 or re.search(r'[<>|\x00-\x1f\x7f]', value):
        return ''
    value = ' '.join(unicodedata.normalize('NFC', value).split())
    if re.match(r'^[=+@-]', value) or value.casefold() in {'unknown', 'tbd', 'n/a', 'null', '?'}:
        return ''
    return value


def parse(data, gender):
    feed = FEEDS[gender]
    reader = csv.DictReader(io.StringIO(data.decode('utf-8-sig'), newline=''), strict=True)
    if reader.fieldnames != HEADERS:
        raise ValueError('Unexpected international results header')
    candidates, seen = [], Counter()
    total = 0
    for fields in reader:
        total += 1
        if total > 100_000:
            raise ValueError('Oversized international results file')
        day = fields['date'] or ''
        try:
            if (not feed['first'] <= day <= feed['through'] or
                    dt.date.fromisoformat(day).isoformat() != day):
                continue
        except ValueError:
            continue
        a, b = clean(fields['home_team']), clean(fields['away_team'])
        if not a or not b or a.casefold() == b.casefold():
            continue
        # No source match IDs. Exclude *all* same-day pair collisions, including
        # reversed fixtures, conflicting tournaments and incomplete second rows.
        names = [a.casefold(), b.casefold()]
        mid = '|'.join(['martj42', gender, day, *sorted(names)])
        seen[mid] += 1
        scores = [fields['home_score'], fields['away_score']]
        league, country, city = (clean(fields[k]) for k in ('tournament', 'country', 'city'))
        if (None in fields or fields['neutral'] not in ('TRUE', 'FALSE') or
                not league or not country or not city or
                not all(re.fullmatch(r'0|[1-9][0-9]?', s or '') for s in scores)):
            continue
        # Source explicitly supplies home/away plus a separate neutral flag.
        # Do not infer the home side from a city or a historic country name.
        home = 'neutral' if fields['neutral'] == 'TRUE' else 'a'
        prefix = 'martj42|football|' + gender + '|'
        candidates.append(dict(
            id=mid, date=day, time='', provider=feed['provider'],
            a=a, b=b, ak=prefix + names[0], bk=prefix + names[1],
            league=league, country=country, city=city, season=day[:4],
            kind='unknown' if league == 'Friendly' else 'tournament',
            gender=gender, discipline='teams', home=home, score=list(map(int, scores)),
            periods=[], quotes=[],
        ))
    rows = [r for r in candidates if seen[r['id']] == 1]
    stats = dict(read=total, invalid=total - len(candidates),
                 ambiguous=len(candidates) - len(rows), accepted=len(rows),
                 neutral=sum(r['home'] == 'neutral' for r in rows),
                 teams=len({r[k] for r in rows for k in ('ak', 'bk')}))
    return rows, stats


def build(cache, download=False):
    rows, sources = [], []
    for gender, feed in FEEDS.items():
        records, stats = parse(load(cache, feed, download), gender)
        if not records:
            raise ValueError('Empty international results for ' + gender)
        rows.extend(records)
        root = 'https://github.com/martj42/' + feed['repo']
        dates = [r['date'] for r in records]
        note = (f"Mart Jürisoo · {feed['license']} · {len(records):,} นัด "
                f"({min(dates)} ถึง {max(dates)}) · ปีปฏิทินตามวันแข่ง "
                "สกอร์รวมต่อเวลาถ้ามี ไม่รวมการดวลจุดโทษ จึงอาจนับเป็นเสมอ "
                "ไม่มีสกอร์รายครึ่ง เวลาเริ่ม หรือราคา")
        if gender == 'men':
            note += f" · ใช้ชื่อทีมสืบทอดตามต้นทาง ตัด {stats['ambiguous']} แถวที่ทีมคู่เดิมแข่งวันเดียวกัน"
        else:
            note += " · คลังทีมหญิงยังไม่ครบทุกนัด"
        sources.append(dict(
            name=feed['provider'], url=root + '/tree/' + feed['revision'], note=note,
            rawUrl=raw_url(feed), license=feed['license'], licenseUrl=root + '/blob/' +
            feed['revision'] + '/LICENSE', revision=feed['revision'], sha256=feed['sha256'],
            first=min(dates), last=max(dates), gender=gender, stats=stats,
        ))
    rows.sort(key=lambda r: r['id'])
    rows.sort(key=lambda r: r['date'], reverse=True)
    return dict(schema=1, sport='football',
                generatedAt=dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds'),
                method=dict(date='sourceCalendarDate', season='calendarYear',
                            score='includingExtraTimeExcludingShootout',
                            venue='explicitHomeAwayOrNeutral',
                            deduplication='excludeSameGenderDateUnorderedPairCollisions'),
                sources=sources, rows=rows)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', required=True, type=Path)
    parser.add_argument('--download', action='store_true')
    parser.add_argument('--output', type=Path, default=TARGET)
    args = parser.parse_args()
    doc = build(args.cache, args.download)
    body = json.dumps(doc, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    args.output.write_bytes(gzip.compress(body, compresslevel=9, mtime=0))
    for item in doc['sources']:
        print(item['name'], item['stats'])
