"""Build a local library from saved public Badmintok pages (requires lxml)."""

import argparse
import datetime as dt
import json
import os
from pathlib import Path
import re
import runpy
import sqlite3
import unicodedata
from collections import Counter, defaultdict
from urllib.parse import quote, unquote, urlsplit

from lxml import etree, html

ROOT = Path(__file__).resolve().parents[1]
PROBE = runpy.run_path(str(ROOT / 'scripts/badmintok-ranking-probe.py'))
BASE = 'https://badmintok.my'
LICENSE = 'https://creativecommons.org/licenses/by/4.0/'
PLAYER = r'/players/[^\W_][\w -]{0,119}'
EVENT = r'/tournaments/\d{4}/[A-Za-z0-9][A-Za-z0-9_-]{0,179}'
CATEGORIES = PROBE['CATS']
SINGLES = {'MS', 'WS'}


def value(text):
    return ' '.join(text.split())


def clean_name(name):
    text = name.casefold().translate(str.maketrans({'ø': 'o', 'æ': 'ae', 'ł': 'l'}))
    text = unicodedata.normalize('NFKD', re.sub(r'(?<=\w)\.(?=\w)', '', text))
    return tuple(sorted(re.findall(r'[^\W\d_]+', ''.join(c for c in text if not unicodedata.combining(c)))))


def path_for(url, pattern):
    if not isinstance(url, str):
        return None
    parsed = urlsplit(url)
    if (parsed.netloc or parsed.scheme) and (parsed.scheme, parsed.netloc) != ('https', 'badmintok.my'):
        return None
    path = unquote(parsed.path)
    if parsed.query or parsed.fragment or not re.fullmatch(pattern, path):
        return None
    return quote(path, safe='/-_')


def source_date(raw):
    try:
        return dt.datetime.strptime(raw, '%d %b %Y').date().isoformat()
    except ValueError:
        return None


def section(document, heading):
    nodes = document.xpath('//*[@id=$heading]/ancestor::section[1]', heading=heading)
    return nodes[0] if len(nodes) == 1 else None


def records(document):
    block = section(document, 'seasons-h')
    if block is None:
        return []
    seasons = []
    for row in block.xpath('.//tbody/tr'):
        fields = [value(cell.text_content()) for cell in row.xpath('td')]
        if len(fields) != 5 or fields[1] not in CATEGORIES.values():
            continue
        if not re.fullmatch(r'20\d{2}', fields[0]) or not all(re.fullmatch(r'\d+', f) for f in fields[2:]):
            continue
        played, won, titles = map(int, fields[2:])
        if won <= played and titles <= won:
            seasons.append(dict(year=int(fields[0]), category=fields[1], played=played, won=won, titles=titles))
    return seasons


def rank_evidence(document):
    block = section(document, 'ranking-h')
    if block is None:
        return [], {}
    points = []
    best = {}
    for series in block.xpath('./div[svg]'):
        label = value(' '.join(series.xpath('./div[1]/*/text()'))).casefold()
        category = CATEGORIES.get(label)
        description = ''.join(series.xpath('./svg/@aria-label'))
        info = re.fullmatch(r'World ranking from (\d{1,2} [A-Za-z]{3} \d{4}) \(no\. (\d+)\) to (\d{1,2} [A-Za-z]{3} \d{4}) \(no\. (\d+)\); best no\. (\d+)', description)
        if category not in SINGLES or not info:
            continue
        start, end = source_date(info[1]), source_date(info[3])
        if not start or not end or start > end:
            continue
        points.append(dict(date=start, category=category, rank=int(info[2]), points=None, source='profile'))
        if end != start:
            points.append(dict(date=end, category=category, rank=int(info[4]), points=None, source='profile'))
        best[category] = dict(rank=int(info[5]), start=start, end=end)
    return points, best


def read_match(card, player, on_date):
    meta = card.xpath('./div[@class="meta"]/span')
    teams = card.xpath('./div[@class="line"]/span[@class="who"]/span')
    if len(meta) < 4 or len(teams) != 2:
        return None
    tournament = meta[0].xpath('./a')
    competition, date = value(meta[2].text_content()).split(' ', 1), source_date(value(meta[3].text_content()))
    if not tournament or not date or date > on_date or competition[0] not in CATEGORIES.values():
        return None
    category = competition[0]
    event_path = path_for(tournament[0].get('href'), EVENT)
    if not event_path:
        return None
    participants = []
    for team in teams:
        members = [dict(name=value(link.text_content()), profile=path_for(link.get('href'), PLAYER)) for link in team.xpath('.//a')]
        if len(members) != (1 if category in SINGLES else 2) or any(not member['profile'] for member in members):
            return None
        participants.append(members)
    owners = [i for i, members in enumerate(participants) if any(member['profile'] == player for member in members)]
    if len(owners) != 1 or len({p['profile'] for team in participants for p in team}) != sum(map(len, participants)):
        return None
    side = owners[0]
    statuses = [set(team.get('class', '').split()) for team in teams]
    result = None
    if 'won' in statuses[side] and 'lost' in statuses[1 - side]:
        result = 'win'
    elif 'lost' in statuses[side] and 'won' in statuses[1 - side]:
        result = 'loss'
    scores = card.xpath('./div[@class="line"]/span[@class="score"]/text()[1]')
    score = None
    if scores and (pair := re.fullmatch(r'\s*(\d+)\s*[-–]\s*(\d+)\s*', scores[0])):
        scores = [int(pair[1]), int(pair[2])]
        if result and scores[side] != scores[1 - side] and (scores[side] > scores[1 - side]) == (result == 'win'):
            score = f'{scores[side]}–{scores[1 - side]}'
    return dict(date=date, event=value(tournament[0].text_content()), eventPath=event_path,
                level=value(meta[1].text_content()), category=category, round=competition[1] if len(competition) == 2 else '',
                team=participants[side], opponent=participants[1 - side], result=result, score=score)


def profile_photo(document):
    # Badmintok's dataset license does not cover the images. Keep the separate
    # Commons file and attribution so readers can open the credited image there.
    for link in document.xpath('//a[contains(concat(" ",@rel," ")," license ")]'):
        url = urlsplit(link.get('href', ''))
        if (url.scheme, url.netloc) == ('https', 'commons.wikimedia.org') and url.path.startswith('/wiki/File:'):
            return dict(source=link.get('href'), credit=value(link.getparent().text_content()))
    return None


def read_profile(file, on_date):
    doc = html.parse(file, parser=html.HTMLParser(encoding='utf-8'))
    schema = [json.loads(script.text) for script in doc.xpath('//script[@type="application/ld+json"]') if script.text]
    person = [item for item in schema if isinstance(item, dict) and item.get('@type') == 'Person']
    if len(person) != 1:
        return None
    person = person[0]
    player = path_for(person.get('url'), PLAYER)
    if not player or file.stem != player.rsplit('/', 1)[1]:
        return None
    licensed = any(item.get('@type') == 'Dataset' and item.get('license') == LICENSE and path_for(item.get('url'), PLAYER) == player
                   and item.get('creator', {}).get('name') == 'Badmintok' for item in schema if isinstance(item, dict))
    name = person.get('name')
    country = person.get('nationality', {}).get('name')
    if not licensed or not isinstance(name, str) or not re.fullmatch(r'[A-Z]{3}', country or ''):
        return None
    birth_date = person.get('birthDate')
    if birth_date:
        try:
            if not 1900 <= dt.date.fromisoformat(birth_date).year or birth_date > on_date:
                birth_date = None
        except ValueError:
            birth_date = None
    block = section(doc, 'matches-h')
    matches = []
    if block is not None:
        for card in block.xpath('.//li[@class="match"]'):
            match = read_match(card, player, on_date)
            if match:
                matches.append(match)
    # Omit ambiguous repeats rather than assume one player played the same
    # opponent twice on one day in the same competition and round.
    def match_key(match):
        return (match['eventPath'], match['date'], match['category'], match['round'],
                tuple(tuple(sorted(p['profile'] for p in match[side])) for side in ('team', 'opponent')))

    counts = Counter(map(match_key, matches))
    matches = [m for m in matches if counts[match_key(m)] == 1]
    rank_history, best = rank_evidence(doc)
    return dict(id=player, name=name, country=country, birthDate=birth_date, photo=profile_photo(doc),
                matches=matches, seasons=records(doc), rankHistory=rank_history, best=best,
                observedMatchCards=len(block.xpath('.//li[@class="match"]')) if block is not None else 0)


def collect_ranks(source):
    raw = source.read_text()
    evidence = PROBE['parse'](raw, dt.date.today(), private_rows=True)
    if not all(c['displayedTop50Complete'] for c in evidence['categories'].values()) or len(evidence['rows']) != 250:
        raise ValueError('Expected a complete, dated Top 50 for each of five categories')
    expected = {(r['discipline'], r['referenceRank']): r for r in evidence['rows']}
    document = html.fromstring(raw)
    rankings = []
    for heading in document.xpath('//h2[contains(.,"top 50")]'):
        category = CATEGORIES.get(value(heading.text_content()).casefold().removesuffix(' · top 50'))
        if not category:
            continue
        for row in heading.xpath('ancestor::section[1]/ol/li/*[1]'):
            rank = int(value(' '.join(row.xpath('./span[@class="main"]/span[starts-with(@class,"pos")]/text()'))))
            label = value(' '.join(row.xpath('.//span[@class="t"]/text()')))
            country = value(''.join(row.xpath('.//span[@class="sub"]/text()'))).split(' · ', 1)[0]
            movement = value(' '.join(row.xpath('./span[starts-with(@class,"mv")]/text()')))
            names = label.split(' / ')
            if len(names) != (1 if category in SINGLES else 2) or any(not name for name in names):
                raise ValueError(f'Malformed player label at {category} #{rank}')
            if not re.fullmatch(r'[A-Z]{3}', country):
                raise ValueError(f'Missing country at {category} #{rank}')
            entry = expected.pop((category, rank))
            delta = re.fullmatch(r'([▲▼])\s*(\d+)', movement)
            rankings.append(dict(date=evidence['displayedDate'], category=category, rank=rank, name=label,
                                 country=country, points=entry['referencePoints'],
                                 sourceChange=int(delta[2]) * (1 if delta[1] == '▲' else -1) if delta else None,
                                 linked=path_for(row.get('href'), PLAYER), names=names))
    if expected:
        raise ValueError('Rank parser omitted accepted rows')
    return rankings


def assemble(source):
    rankings = collect_ranks(source / 'rankings.html')
    today = dt.datetime.now(dt.timezone.utc).date().isoformat()
    profiles = {}
    for file in sorted((source / 'profiles').glob('*.html')):
        try:
            profile = read_profile(file, today)
        except (etree.ParserError, ValueError):
            continue
        if profile:
            profiles[profile['id']] = profile
    by_name = defaultdict(list)
    for profile in profiles.values():
        by_name[(profile['country'], clean_name(profile['name']))].append(profile['id'])
    included = set()
    for ranking in rankings:
        members = []
        linked = profiles.get(ranking.pop('linked'))
        names = ranking.pop('names')
        for name in names:
            matches = by_name[(ranking['country'], clean_name(name))]
            if linked and linked['id'] in matches and sum(clean_name(n) == clean_name(linked['name']) for n in names) == 1:
                identity = linked['id']
                evidence = 'ranking_link'
            elif len(matches) == 1:
                identity = matches[0]
                evidence = 'unique_source_name_country'
            else:
                identity = None
                evidence = None
            if identity:
                included.add(identity)
            members.append(dict(name=name, profile=identity, evidence=evidence))
        ranking['members'] = members
    # Resolve full names only through the same immutable source profile path.
    for player in included:
        for match in profiles[player]['matches']:
            for member in match['team'] + match['opponent']:
                match_profile = profiles.get(member['profile'])
                if match_profile:
                    member['name'] = match_profile['name']
    return dict(schema=1, source=PROBE['SOURCE'], capturedAt=dt.datetime.now(dt.timezone.utc).isoformat(),
                rankings=rankings, profiles=[profiles[key] for key in sorted(included)])


def dump(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'))


def write_library(data, out):
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    payload = dump(data)
    (out / 'badmintok-library.json').write_text(payload, encoding='utf-8')
    script = (ROOT / 'dist/badmintok-private-library.js').read_text(encoding='utf-8')
    safe_payload = payload.replace('<', r'\u003c')
    page = ('<!doctype html><html lang="th"><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
            '<title>Rallybook · โปรไฟล์นักแบดมินตัน</title><body><main id="content"></main>'
            f'<script type="application/json" id="seed">{safe_payload}</script><script>{script}</script>'
            '<script>RallybookBadmintokPrivate.mount(document.getElementById("content"),'
            'JSON.parse(document.getElementById("seed").textContent))</script></body></html>')
    (out / 'badmintok-library.html').write_text(page, encoding='utf-8')
    with sqlite3.connect(out / 'badmintok-library.sqlite') as db:
        db.execute('PRAGMA foreign_keys=ON')
        db.executescript("""
            CREATE TABLE rankings (date TEXT, category TEXT, rank INTEGER, points INTEGER, name TEXT, country TEXT,
                                   members TEXT, PRIMARY KEY (date, category, rank));
            CREATE TABLE profiles (id TEXT PRIMARY KEY, name TEXT, country TEXT, birth_date TEXT, data TEXT);
            CREATE TABLE matches (profile_id TEXT REFERENCES profiles(id), date TEXT, event TEXT, category TEXT, data TEXT);
            CREATE INDEX matches_by_profile_date ON matches(profile_id, date DESC);
        """)
        db.executemany('INSERT INTO rankings VALUES (?,?,?,?,?,?,?)',
                       ((r['date'], r['category'], r['rank'], r['points'], r['name'], r['country'], dump(r['members'])) for r in data['rankings']))
        db.executemany('INSERT INTO profiles VALUES (?,?,?,?,?)',
                       ((p['id'], p['name'], p['country'], p['birthDate'], dump({k: v for k, v in p.items() if k != 'matches'})) for p in data['profiles']))
        db.executemany('INSERT INTO matches VALUES (?,?,?,?,?)',
                       ((p['id'], m['date'], m['event'], m['category'], dump(m)) for p in data['profiles'] for m in p['matches']))
        if db.execute('PRAGMA integrity_check').fetchone() != ('ok',):
            raise ValueError('SQLite integrity check failed')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path, help='local folder with rankings.html and profiles/*.html')
    parser.add_argument('out', type=Path, help='new output folder outside the repository')
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    if args.out.resolve().is_relative_to(ROOT):
        parser.error('keep ranking and player data outside the repository')
    os.umask(0o077)
    data = assemble(args.source)
    if not args.dry_run:
        write_library(data, args.out)
    print(dump(dict(ranks=len(data['rankings']), profiles=len(data['profiles']),
                    links=sum(bool(m['profile']) for row in data['rankings'] for m in row['members']),
                    matches=sum(len(p['matches']) for p in data['profiles']))))


if __name__ == '__main__':
    main()
