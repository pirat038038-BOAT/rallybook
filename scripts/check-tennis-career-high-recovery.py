"""Offline replay checks for exact archived rank evidence and last-good retention."""
import datetime as dt
import gzip
import json
import pathlib
import runpy
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent
E = runpy.run_path(str(ROOT / 'refresh-explorer-career-high.py'))
DAY = '2026-12-14'
TODAY = dt.date.fromisoformat(DAY)
URL = 'https://www.tennisexplorer.com/player/example-player/'
SOURCE = 'https://www.tennisexplorer.com/ranking/atp-men/?date=' + DAY + '&t=singles'
PLAYER = {'name': 'Timothé Example', 'url': URL, 'birthDate': '2000-12-01', 'gender': 'men'}
OBS = {'rank': 200, 'date': DAY, 'source': SOURCE}
PLAYER_KEY, OTHER_KEY = 'player/example-player', 'player/example-opponent'
FIXTURE = ['te-123456', '19:00', 'event', PLAYER_KEY, OTHER_KEY, 'completed', 1, '6-2 6-2',
           [], None, 'singles', 'Thailand', DAY, [200, None], [], 'men',
           {'matchLocalDate': DAY, 'participantKeys': [PLAYER_KEY, OTHER_KEY],
            'singlesRankingEvidence': {PLAYER_KEY: OBS}}]
CANDIDATES = {URL: (PLAYER, 'men')}


def test_match_archive():
    with tempfile.TemporaryDirectory() as temp:
        folder = pathlib.Path(temp)
        p = folder / (DAY + '.json.gz')
        (folder / '2026-12-13.json.gz').write_bytes(b'invalid gzip')
        base = {'date': DAY, 'players': {PLAYER_KEY: PLAYER}, 'events': {'event': {'gender': 'men'}},
                'matches': [FIXTURE]}

        def inspect(doc):
            p.write_bytes(gzip.compress(json.dumps(doc).encode()))
            return E['match_archive_ranks'](CANDIDATES, folder, TODAY)

        result, stats = inspect(base)
        assert result[URL]['records']['singles']['rank'] == 200
        assert result[URL]['records']['singles']['matchId'] == FIXTURE[0]
        assert stats['rejectedSnapshots'] == 1
        invalid = [
            {**base, 'matches': [FIXTURE, FIXTURE]},
            {**base, 'players': {PLAYER_KEY: {**PLAYER, 'birthDate': '2000-12-02'}}},
            {**base, 'events': {'event': {'gender': 'women'}}},
        ]
        for index, value in ((5, 'scheduled'), (10, 'doubles'), (13, [0, None]), (13, [201,None])):
            row = FIXTURE.copy()
            row[index] = value
            invalid.append({**base, 'matches': [row]})
        for proof in (dict(OBS, date='2026-12-21'), dict(OBS, source='https://example.com/')):
            row = FIXTURE.copy()
            row[16] = {**row[16], 'singlesRankingEvidence': {PLAYER_KEY: proof}}
            invalid.append({**base, 'matches': [row]})
        assert all(inspect(doc)[0] == {} for doc in invalid)


def test_merge():
    merge = E['merge_retained_archive']
    old = {'name': PLAYER['name'], 'source': URL, 'tour': 'men', 'records': {'singles': OBS}}
    assert merge({URL: old}, {}, TODAY)[0] == {URL: old}
    newer = {**old, 'records': {'singles': {**OBS, 'rank': 199}}}
    merged, stats = merge({URL: old}, {URL: newer}, TODAY)
    assert stats['conflicts'] == 1 and merged[URL]['records']['singles']['rank'] == 200
    assert merged[URL]['records']['singles']['conflictingObservation']['rank'] == 199
    other = {**newer, 'tour': 'women'}
    rejected, stats = merge({URL: old}, {URL: other}, TODAY)
    assert rejected[URL]['tour'] == 'men' and rejected[URL]['identityConflict'] == other
    improved = {**old, 'records': {'singles': {**OBS, 'rank': 180, 'date': '2026-12-07',
                                              'source': SOURCE.replace(DAY, '2026-12-07')}}}
    merged, stats = merge({URL: old}, {URL: improved}, TODAY)
    assert stats['improvedFields'] == stats['recoveredProfiles'] == 1
    assert merged[URL] == improved


test_match_archive()
test_merge()
print('PASS archive rank evidence, bad gzip, exact tour, identity, discipline, date, duplicate, conflicts and retention')
