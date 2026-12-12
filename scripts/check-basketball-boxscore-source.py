"""Offline regression for source identity, retained data and public box scores."""
from copy import deepcopy
from datetime import datetime, timezone
import gzip
import json
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
from urllib.error import HTTPError

ROOT = Path(__file__).resolve().parents[1]
MODULE = runpy.run_path(str(ROOT / 'scripts/refresh-basketball-boxscores.py'))
DAY = '2026-11-13'
NOW = datetime.fromisoformat('2026-12-12T12:00:00+00:00')
FEED = 'basketball/nba'
MID = 'espn-basketball-123'
START = '2026-11-12T23:00:00Z'
ROW = {'id': MID, 'date': DAY, 'provider': 'ESPN', 'status': 'completed',
       'winner': 1, 'aId': '4', 'bId': '7', 'start': START, 'score': ['101', '92'],
       'sourceContexts': [{'provider': 'ESPN', 'feed': FEED, 'seasonYear': 2027, 'teamIds': ['4', '7']}]}
SUMMARY = {
    'source': MODULE['official_url'](MID, FEED), 'checkedAt': '2026-11-13T04:00:00Z',
    'header': {'id': '123', 'season': {'year': 2027}, 'league': {'slug': 'nba'},
               'competitions': [{'date': START, 'status': {'type': {'name': 'STATUS_FINAL', 'state': 'post', 'completed': True}},
                                 'competitors': [{'team': {'id': '4'}, 'homeAway': 'home', 'score': '101'},
                                                 {'team': {'id': '7'}, 'homeAway': 'away', 'score': '92'}]}]},
    'boxscore': {'teams': [{'team': {'id': '7'}, 'statistics': [{'name': 'assists', 'displayValue': '11'}]},
                           {'team': {'id': '4'}, 'statistics': [{'name': 'assists', 'displayValue': '17'}]}]},
}


def write(path, doc):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(gzip.compress(json.dumps(doc).encode(), mtime=0))


def check_collection():
    with TemporaryDirectory() as directory:
        dist = Path(directory)
        daily = dist / 'sports-daily' / 'basketball' / (DAY + '.json.gz')
        output = dist / 'sports-detail' / 'basketball' / 'boxscores' / daily.name
        second = {**ROW, 'id': 'espn-basketball-124'}
        board = {'sport': 'basketball', 'date': DAY, 'matches': [ROW, second]}
        write(daily, board)
        original = daily.read_bytes()

        def collect(summaries=(), **options):
            return MODULE['collect'](dist, DAY, summaries, now=lambda: NOW, **options)

        preview = collect([SUMMARY])
        assert preview['accepted'] == 1 and preview['requests'] == 0 and not output.exists()
        assert collect([SUMMARY], apply=True)['written'] and daily.read_bytes() == original
        doc = MODULE['read'](output)
        assert [t['stats']['AST'] for t in doc['matches'][MID]['efficiency']['teams']] == [17, 11]
        assert doc['matches'][MID]['efficiency']['teams'][0]['fgPct'] is None
        assert not collect([SUMMARY], apply=True)['written']

        calls = []

        def rate_limited(url, now):
            calls.append(url)
            raise HTTPError(url, 429, 'Too many requests', None, None)

        third = {**ROW, 'id': 'espn-basketball-125'}
        write(daily, {**board, 'matches': [ROW, second, third]})
        report = collect(fetch_ids=[MID, second['id'], third['id']], apply=True, fetch=rate_limited)
        assert report['retained'] == 1 and report['requests'] == report['http_429'] == 1
        assert calls == [MODULE['official_url'](second['id'], FEED)] and not report['written']

        def newer_stat(stat):
            entry = deepcopy(SUMMARY)
            entry['checkedAt'] = '2026-11-13T05:00:00Z'
            entry['boxscore']['teams'][1]['statistics'].append(stat)
            return entry

        extended = newer_stat({'name': 'steals', 'displayValue': '4'})
        assert collect([extended], apply=True)['accepted'] == 1
        extended_bytes = output.read_bytes()
        assert collect([SUMMARY], apply=True)['retained'] == 1
        conflicting = deepcopy(extended)
        conflicting['checkedAt'] = '2026-11-13T06:00:00Z'
        conflicting['boxscore']['teams'][1]['statistics'][0]['displayValue'] = '16'
        assert collect([conflicting], apply=True)['conflicts'] == 1
        assert output.read_bytes() == extended_bytes

        reversed_sides, invalid_scope, bad_result, false_final = (deepcopy(SUMMARY) for _ in range(4))
        reversed_sides['header']['competitions'][0]['competitors'][0]['homeAway'] = 'away'
        invalid_scope['header']['season']['year'] = 2026
        bad_result['header']['competitions'][0]['competitors'][0]['score'] = '103'
        false_final['header']['competitions'][0]['status']['type']['name'] = 'STATUS_CANCELED'
        for candidate in (reversed_sides, invalid_scope, bad_result, false_final,
                          {**SUMMARY, 'source': 'https://example.com/'},
                          {**SUMMARY, 'checkedAt': '2027-01-01T00:00:00Z'}):
            assert collect([candidate], apply=True)['rejected'] == 1
            assert output.read_bytes() == extended_bytes
        for invalid in ({**ROW, 'sourceConflicts': True}, {**ROW, 'start': '2026-11-12T12:00:00Z'},
                        {**ROW, 'sourceContexts': [*ROW['sourceContexts'], {**ROW['sourceContexts'][0], 'seasonYear': 2026}]}):
            write(daily, {**board, 'matches': [invalid, second]})
            assert collect([SUMMARY], apply=True)['rejected'] == 1
        write(daily, {**board, 'matches': [ROW, ROW, second]})
        duplicate = collect([SUMMARY], apply=True)
        assert duplicate['rejected'] == 1 and duplicate['verifiedEntries'] == 0
        assert output.read_bytes() == extended_bytes


def check_published_assets():
    folder = ROOT / 'dist' / 'sports-detail' / 'basketball' / 'boxscores'
    files = sorted(folder.glob('*.json.gz'))
    verified = 0
    now = datetime.now(timezone.utc)
    for path in files:
        day = path.name.removesuffix('.json.gz')
        daily = MODULE['read'](ROOT / 'dist' / 'sports-daily' / 'basketball' / path.name)
        rows = MODULE['canonical_rows'](daily, day, now)
        for mid, entry in MODULE['read'](path)['matches'].items():
            assert mid in rows and MODULE['retained_for'](entry, *rows[mid], now), (path.name, mid)
            verified += 1
    assert verified >= 4
    print(f'PASS: {verified} public box scores bind to existing fixtures across {len(files)} Bangkok dates')


if __name__ == '__main__':
    check_collection()
    print('PASS: dry-run, exact orientation and season, conflicts, duplicate prevention, rate-limit stop and retained readback')
    check_published_assets()
