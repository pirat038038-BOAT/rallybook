"""Offline tests for the hourly ESPN basketball board and its direct detail."""
from copy import deepcopy
import datetime as dt
from pathlib import Path
import runpy
import unittest

API = runpy.run_path(str(Path(__file__).with_name('hourly-sport-recovery.py')))
WINDOW = API['BASKETBALL_WINDOW']
DAY = '2026-12-28'
NOW = dt.datetime.fromisoformat('2026-12-28T08:45:00+07:00')
STAMP = '2026-12-28T08:39:00+07:00'
PRIOR = '2026-12-28T07:30:00+07:00'
MID = 'espn-basketball-123'


def example():
    feed = 'basketball/nba'
    source = 'https://www.espn.com/nba/game/_/gameId/123'
    context = dict(provider='ESPN', feed=feed, source=source, teamIds=['1', '2'])
    base = dict(id=MID, provider='ESPN', date=DAY, source=source, sourceContexts=[context],
                start='2026-12-28T01:00Z', time='08:00', kickoffConfirmed=True,
                competition='NBA', gender='men', discipline='teams', a='A', b='B', aId='1', bId='2',
                status='scheduled', statusDetail='Scheduled', checkedAt=PRIOR, score=[None, None], winner=None)
    row = dict(base, status='live', statusDetail='Q2', score=['42', '38'], checkedAt=STAMP)
    old = dict(sport='basketball', date=DAY, attemptedAt=PRIOR, matches=[base])
    new = dict(old, attemptedAt=STAMP, connectionStatus='partial', matches=[row])
    detail = API['direct_detail']('basketball', dict(base, prices=[1.75, 2.3]))
    history = dict(sport='basketball', lookup={MID: MID}, matches=[detail])
    report = dict(provider='ESPN', feed=feed, status='ok', date=DAY, accepted=1,
                  source='https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard?dates=20261228&limit=1000')
    WINDOW['observations']([row], report)
    meta = dict(lastAttemptAt=STAMP, dates={DAY: dict(matches=1, checkedAt=STAMP)},
                sources=WINDOW['local_reports']([report], [dt.date.fromisoformat(DAY)]))
    return old, new, meta, history


def merge(args):
    original = deepcopy(args)
    board, _, history, _, outcome = API['merge_day']('basketball', DAY, NOW, *args)
    assert args == original, 'input mutation'
    return board['matches'][0], history['matches'][0], outcome


class LiveDetails(unittest.TestCase):
    def test_live_and_legacy_discipline(self):
        for previous in ({}, dict(status='live', score=['32', '28']), dict(discipline=None)):
            args = example()
            args[3]['matches'][0].update(previous)
            board, detail, outcome = merge(args)
            for key in ('score', 'status', 'statusDetail', 'checkedAt', 'discipline'):
                self.assertEqual(detail[key], args[1]['matches'][0][key])
                self.assertEqual(board[key], detail[key])
            self.assertEqual(detail['prices'], [1.75, 2.3])
            self.assertEqual(outcome['updatedDetails'], 1)

    def test_legacy_detail_can_receive_verified_final(self):
        args = example()
        args[3]['matches'][0].pop('discipline')
        args[1]['matches'][0].update(status='completed', statusDetail='Final', winner=1, score=['82', '76'],
                                     periodScores=[[20, 22, 25, 15], [19, 19, 21, 17]])
        board, detail, _ = merge(args)
        for key in ('score', 'winner', 'checkedAt', 'status', 'periodScores', 'halfScores'):
            self.assertEqual(board[key], detail[key])
        self.assertEqual(detail['discipline'], 'teams')

    def test_refuse_conflicts_regressions_aliases_and_terminal_results(self):
        for patch in (dict(status='completed', winner=2, score=['70', '81']), dict(status='postponed'),
                      dict(status='live', score=['43', '36']), dict(status='live', score=['33', '39']),
                      dict(aliasIds=[MID, 'other']), dict(sourceConflicts=True), dict(genderConflict=True),
                      dict(checkedAt=STAMP), dict(checkedAt=None), dict(supplemental=True),
                      dict(alsoReportedBy=[dict(mappingConflict=True)]), dict(periodScoreConflict=True),
                      dict(source='https://www.espn.com/nba/game/_/gameId/765'), dict(aId='2', bId='1'),
                      dict(start='2026-12-28T00:30Z'), dict(discipline='other')):
            with self.subTest(patch=patch):
                args = example()
                args[3]['matches'][0].update(patch)
                self.assertEqual(merge(args)[1], args[3]['matches'][0])
        for patch in (dict(lookup={}), dict(reversedAliases=[MID])):
            args = example()
            args[3].update(patch)
            self.assertEqual(merge(args)[1], args[3]['matches'][0])

    def test_require_live_score_and_fresh_scoped_observation(self):
        for patch in (dict(score=None), dict(score=[4, None]), dict(score=[True, 6]), dict(winner=1),
                      dict(halfScoreConflict=True), dict(supplemental=True)):
            args = example()
            args[1]['matches'][0].update(patch)
            self.assertEqual(merge(args)[1], args[3]['matches'][0])
        for patch in (dict(scope='legacy', feed=None), dict(retainedObservation=True),
                      dict(conflicts=[MID]), dict(accepted=2)):
            args = example()
            args[2]['sources'][0].update(patch)
            self.assertEqual(merge(args)[1], args[3]['matches'][0])
        args = example()
        args[2]['sources'][0]['observations'][MID][2] = 'wrong-team'
        with self.assertRaisesRegex(ValueError, 'no_verified_fixture_advance'):
            merge(args)

    def test_espn_game_link_changes_only_refresh_scores_and_clock(self):
        for league, feed, suffix in [('nba','nba','?gameId=123'), ('nba-g-league','nba-development','/_/gameId/123')]:
            args = example()
            prefix = 'https://www.espn.com/' + league + '/game'
            old = prefix + '/_/gameId/123/b-a'
            for i in (0, 1, 3):
                row = args[i]['matches'][0]
                row['source'] = prefix + suffix if i == 1 else old
                row['sourceContexts'] = [dict(provider='ESPN', source=row['source'], feed='basketball/'+feed, teamIds=['1','2'])]
            report = args[2]['sources'][0]
            report['feed'] = 'basketball/' + feed
            for part in report['boards']:
                if part.get('source'):
                    part['source'] = part['source'].replace('/nba/', '/'+feed+'/')
                    part['feed'] = report['feed']
            board, detail, _ = merge(args)
            for item in (board, detail):
                self.assertEqual((item['status'], item['score'], item['statusDetail']), ('live', ['42','38'], 'Q2'))
                self.assertEqual(item['source'], old)
            self.assertEqual(detail['prices'], [1.75, 2.3])

    def test_reject_ambiguous_espn_game_links(self):
        for suffix in ['nba/game?gameId=1234', 'nba/game?gameId=123&gameId=456', 'nba/game?gameId=123#x',
                       'wnba/game?gameId=123', 'nba/game/_/gameId/123/other', 'nba/summary?gameId=123']:
            args = example()
            for i in (0, 1, 3):
                row = args[i]['matches'][0]
                row['source'] = 'https://www.espn.com/' + (suffix if i == 1 else 'nba/game/_/gameId/123/b-a')
                row['sourceContexts'] = [dict(row['sourceContexts'][0], source=row['source'])]
            self.assertEqual(merge(args)[1], args[3]['matches'][0])

    def test_no_start_or_timestamp_override(self):
        args = example()
        args[2]['lastAttemptAt'] = PRIOR
        self.assertEqual(merge(args)[1], args[3]['matches'][0])
        args = example()
        for doc in (args[0], args[1], args[3]):
            doc['matches'][0].update(start='2026-12-28T02:00Z', time='09:00')
        args[2]['sources'][0]['observations'][MID][1] = '2026-12-28T02:00Z'
        self.assertEqual(merge(args)[1], args[3]['matches'][0])

    def test_no_live_update_to_yesterdays_detail(self):
        args = example()
        tomorrow = NOW + dt.timedelta(days=1)
        stamp = tomorrow.isoformat()
        args[1]['attemptedAt'] = args[1]['matches'][0]['checkedAt'] = stamp
        args[2]['lastAttemptAt'] = args[2]['dates'][DAY]['checkedAt'] = stamp
        args[2]['sources'][0]['observations'][MID][-1] = stamp
        history = API['merge_day']('basketball', DAY, tomorrow, *args)[2]
        self.assertEqual(history, args[3])


if __name__ == '__main__':
    unittest.main()
