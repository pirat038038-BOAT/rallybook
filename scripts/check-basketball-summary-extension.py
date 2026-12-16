"""Offline ESPN summary recovery with independently dated field evidence."""
from copy import deepcopy
from pathlib import Path
import runpy
import tempfile
import unittest

FIXTURES = runpy.run_path(str(Path(__file__).with_name('check-basketball-boxscore-source.py')))
BOX = FIXTURES['MODULE']
ROW = {**FIXTURES['ROW'], 'score': [4, 2]}
DAY, MID, NOW = ROW['date'], ROW['id'], FIXTURES['NOW']
FIRST = '2026-11-13T04:00:00Z'
SECOND = '2026-11-13T05:00:00Z'
THIRD = '2026-11-13T06:00:00Z'


def summary(stamp):
    doc = deepcopy(FIXTURES['SUMMARY'])
    doc['checkedAt'] = stamp
    doc['boxscore']['players'] = []
    for i, team in enumerate(doc['header']['competitions'][0]['competitors']):
        team['score'] = str(ROW['score'][i])
        players = []
        for j in range(7):
            athlete = {'id': str(10 * (i + 1) + j), 'displayName': f'Team {i} player {j}'}
            players.append({'athlete': athlete, 'starter': j < 5, 'didNotPlay': j == 6,
                            'stats': [team['score'] if j == 0 else '0'] if j != 6 else []})
        group = {'labels': ['PTS'], 'athletes': players}
        doc['boxscore']['players'].append({'team': team['team'], 'statistics': [group]})
    home = doc['boxscore']['players'][0]['statistics'][0]
    if stamp == FIRST:
        home['athletes'][0]['athlete']['position'] = {'name': 'Guard'}
        home['labels'].extend(['REB', 'AST'])
        for player in home['athletes'][:6]:
            player['stats'].extend(['2', '0'])
        doc['boxscore']['teams'][1]['statistics'].extend([
            {'name': 'fieldGoalsMade-fieldGoalsAttempted', 'displayValue': '2-4'},
            {'name': 'threePointFieldGoalsMade-threePointFieldGoalsAttempted', 'displayValue': '0-1'},
        ])
    else:
        home['athletes'][0]['athlete']['displayHeight'] = '6-2'
        home['athletes'][1]['athlete']['citizenship'] = 'Canada'
        home['labels'].extend(['DREB', 'OREB', 'MIN'])
        for player in home['athletes'][:6]:
            player['stats'].extend(['2', '0', '3:45'])
        doc['boxscore']['teams'][0]['statistics'] = []
        doc['boxscore']['teams'][1]['statistics'] = [
            {'name': 'freeThrowsMade-freeThrowsAttempted', 'displayValue': '0-0'},
            {'name': 'offensiveRebounds', 'displayValue': '0'},
            {'name': 'totalTurnovers', 'displayValue': '1'},
        ]
        doc['plays'] = []
        for period, score in enumerate(([2, 0], [2, 2], [4, 2], [4, 2]), 1):
            play = {'id': str(period), 'period': {'number': period}, 'clock': {'displayValue': '0:00'},
                    'homeScore': score[0], 'awayScore': score[1], 'type': {'text': 'Play'},
                    'text': 'Verified score', 'scoringPlay': period < 4}
            if period < 4:
                play.update(team={'id': '7' if period == 2 else '4'}, scoreValue=2)
            doc['plays'].append(play)
    return doc


class SummaryRecovery(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dist = Path(folder.name)
        self.output = self.dist / 'sports-detail' / 'basketball' / 'boxscores' / (DAY + '.json.gz')
        daily = self.dist / 'sports-daily' / 'basketball' / self.output.name
        FIXTURES['write'](daily, {'date': DAY, 'sport': 'basketball', 'matches': [ROW, {**ROW, 'id': 'espn-basketball-124'}]})
        self.assertTrue(self.collect([summary(FIRST)])['written'])

    def collect(self, docs=(), **kwargs):
        return BOX['collect'](self.dist, DAY, docs, apply=True, now=lambda: NOW, **kwargs)

    def test_scalar_extension_is_strict_and_atomic(self):
        extend = BOX['extend_verified_fields']
        old = {'AST': 0, 'REB': None}
        result = extend(old, {'AST': None, 'REB': 0, 'id': '2'}, ['AST', 'REB'])
        self.assertEqual(result['record'], {'AST': 0, 'REB': 0})
        self.assertEqual(result['recovered'], ['REB'])
        for value in (False, 0.0, '0', 2):
            conflict = extend(old, {'AST': value, 'REB': 1}, ['AST', 'REB'])
            self.assertFalse(conflict['accepted'])
            self.assertEqual(conflict['record'], old)
            self.assertEqual(conflict['conflicts'], ['AST'])
            self.assertFalse(conflict['recovered'])

    def test_single_request_extends_partial_groups_without_redating(self):
        calls = []
        def fetch(url, clock):
            calls.append(url)
            return summary(SECOND)

        report = self.collect(fetch_ids=[MID], fetch=fetch, refresh_missing_players=True)
        self.assertEqual(calls, [FIXTURES['SUMMARY']['source']])
        self.assertEqual(report['requests'], 1)
        self.assertEqual(report['extendedEntries'], 1)
        self.assertEqual(report['teamFieldsRecovered'], 3)
        self.assertEqual(report['playerFieldsRecovered'], 18)
        self.assertEqual(report['profileFieldsRecovered'], 2)
        self.assertEqual(report['matchEventsAdded'], 1)
        entry = BOX['read'](self.output)['matches'][MID]
        self.assertTrue(BOX['retained_for'](entry, ROW, FIXTURES['FEED'], 2027, NOW))
        self.assertEqual(entry['boxscore']['checkedAt'], FIRST)
        self.assertEqual(entry['boxscore']['teams'][1]['ast'], 11)
        self.assertEqual(entry['boxscore']['teamFieldObservedAt']['4']['ft'], SECOND)
        self.assertEqual(entry['efficiency']['teams'][0]['estimatedPossessions'], 5)
        self.assertEqual(entry['playerBoxscore']['checkedAt'], FIRST)
        players = entry['playerBoxscore']['teams'][0]['players']
        self.assertEqual(players[0]['stats']['AST'], 0)
        self.assertEqual(players[0]['stats']['seconds'], 225)
        self.assertEqual(players[0]['fieldObservedAt']['OREB'], SECOND)
        self.assertNotIn('AST', players[0]['fieldObservedAt'])
        self.assertEqual(players[-1]['stats'], {})
        profiles = entry['playerProfiles']['players']
        self.assertEqual(profiles[0]['fields'], {'position': 'Guard', 'height': '6-2'})
        self.assertEqual(profiles[0]['fieldObservedAt'], {'height': SECOND})
        self.assertEqual(profiles[1]['fieldObservedAt'], {'nationality': SECOND})
        self.assertEqual(entry['matchEvents']['checkedAt'], SECOND)
        archive = self.output.read_bytes()
        for stamp in (FIRST, SECOND, THIRD):
            self.assertEqual(self.collect([summary(stamp)])['retained'], 1)
        self.assertEqual(self.output.read_bytes(), archive)

    def test_older_observation_cannot_extend_an_already_repaired_record(self):
        repaired = summary(THIRD)
        del repaired['plays']
        self.assertTrue(self.collect([repaired])['written'])
        archive = self.output.read_bytes()
        self.assertEqual(self.collect([summary(SECOND)])['retained'], 1)
        self.assertEqual(self.output.read_bytes(), archive)
        self.assertNotIn('matchEvents', BOX['read'](self.output)['matches'][MID])

    def test_conflicts_rollback_all_groups(self):
        initial = self.output.read_bytes()
        for kind in ('team points', 'player rebounds', 'starter', 'profile', 'player identity'):
            with self.subTest(kind=kind):
                doc = summary(SECOND)
                players = doc['boxscore']['players'][0]['statistics'][0]['athletes']
                if kind == 'team points':
                    doc['boxscore']['teams'][1]['statistics'][0]['displayValue'] = '1-2'
                elif kind == 'player rebounds':
                    players[0]['stats'][2] = '2'
                elif kind == 'starter':
                    players[0]['starter'], players[5]['starter'] = False, True
                elif kind == 'profile':
                    players[0]['athlete']['position'] = {'name': 'Center'}
                else:
                    players[0]['athlete']['id'] = '999'
                self.assertEqual(self.collect([doc])['conflicts'], 1)
                self.assertEqual(self.output.read_bytes(), initial)

    def test_independent_archive_change_is_preserved(self):
        concurrent = {**BOX['read'](self.output), 'updatedElsewhere': True}

        def fetch(url, clock):
            FIXTURES['write'](self.output, concurrent)
            return summary(SECOND)

        with self.assertRaisesRegex(ValueError, 'Retained box scores changed'):
            self.collect(fetch_ids=[MID], fetch=fetch, refresh_missing_players=True)
        self.assertEqual(BOX['read'](self.output), concurrent)

    def test_wrong_requested_event_cannot_be_reassigned(self):
        other = 'espn-basketball-124'
        result = self.collect(fetch_ids=[other], fetch=lambda url, clock: summary(SECOND))
        self.assertEqual(result['rejected'], 1)
        self.assertFalse(result['written'])


if __name__ == '__main__':
    unittest.main()
