"""Offline fixtures and filesystem checks for the retained recovery engine."""
from copy import deepcopy
import datetime as dt
import gzip
import json
from pathlib import Path
import runpy
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
R = runpy.run_path(str(ROOT / 'scripts/football-v101091-auto-recovery.py'))
DAY = '2026-12-12'
KICK = '2026-12-12T18:00:00+07:00'
NOW = dt.datetime.fromisoformat('2026-12-12T21:00:00+07:00')
SOURCE = 'https://www.espn.com/soccer/match/_/gameId/1'
STANDINGS = 'https://site.api.espn.com/apis/v2/sports/soccer/eng.1/standings?season=2026&limit=20'


def row(**values):
    fixture = dict(id='espn-football-1', provider='ESPN', date=DAY, start=KICK, time='18:00',
                   a='Alpha', b='Beta', aId='11', bId='22', competition='Premier League',
                   gender='men', status='completed', source=SOURCE, checkedAt=NOW.isoformat())
    fixture['sourceContexts'] = [dict(provider='ESPN', leagueSlug='eng.1', seasonYear=2026,
                                      teamIds=['11', '22'], tableKey='ESPN|soccer/eng.1|2026',
                                      feed='soccer/eng.1', source=SOURCE)]
    fixture.update(values)
    return fixture


def board(*rows):
    return {DAY: {'sport': 'football', 'date': DAY, 'matches': list(rows)}}


def table(**extra):
    current = dict(teamId='11', provider='ESPN', source=STANDINGS,
                   checkedAt='2026-12-11T18:00:00+07:00', season='2026-27', seasonYear=2026,
                   scope='2026-27 Premier League', name='Alpha',
                   views={'overall': {'played': 5, 'wins': 1, 'draws': 3, 'losses': 1,
                                      'for': 4, 'against': 3, 'difference': 1, 'rank': 9, 'points': -2},
                          'home': {'played': 3, 'wins': 1, 'draws': 2, 'losses': 0}})
    current.update(extra)
    return current


class Recovery(unittest.TestCase):
    def test_plan_is_fill_only_and_retains_observation(self):
        before = board(row(score=['2', '1'], round='Round 20', standings=[table(), None], winner=1))
        after = board(row(score=[None, None]))
        old = deepcopy(after)
        plan, rep = R['recover'](before, after, NOW)
        _, recovered = plan['espn-football-1']
        self.assertEqual(after, old)
        self.assertEqual(recovered['score'], ['2', '1'])
        self.assertEqual(recovered['winner'], 1)
        self.assertEqual(recovered['round'], 'Round 20')
        self.assertEqual(recovered['standings'][0]['points'], -2)
        self.assertEqual(recovered['standings'][0]['views']['home']['draws'], 2)
        self.assertEqual(recovered['standings'][0]['checkedAt'], table()['checkedAt'])
        self.assertEqual(rep['verifiedRecoveredCells'], 16)
        self.assertEqual(rep['networkRequests'], 0)
        self.assertFalse(R['recover'](before, board(recovered), NOW)[0])

    def test_scope_and_ambiguous_evidence(self):
        target = row()
        prior = row(score=[2, 1])
        for field, value in [('aId', '22'), ('gender', 'women'), ('seasonYear', 2025),
                             ('provider', 'Scores24'), ('start', '2026-12-12T18:01:00+07:00'),
                             ('checkedAt', '2026-12-13T21:00:00+07:00'), ('footballFormat', 'futsal')]:
            with self.subTest(field=field):
                different = {**target, field: value}
                self.assertFalse(R['recover'](board({**prior, 'footballFormat': 'eleven-a-side'}),
                                              board(different), NOW)[0])
        self.assertFalse(R['recover'](board(prior, prior), board(target), NOW)[0])
        self.assertFalse(R['recover'](board(prior), board(target, target), NOW)[0])
        self.assertFalse(R['recover'](board(prior), board(target), NOW, [board(row(score=[0, 2]))])[0])

    def test_post_kickoff_wrong_team_bad_arithmetic_and_mixed_receipt(self):
        checks = [
            table(teamId='22'), table(checkedAt=NOW.isoformat()), table(played=10),
            table(goalsFor=3), table(seasonYear=2025), table(gender='women'),
        ]
        for invalid in checks:
            self.assertFalse(R['recover'](board(row(standings=[invalid, None])), board(row()), NOW)[0])
        current = table(checkedAt='2026-12-12T10:00:00+07:00', views={'overall': {'rank': 10}})
        self.assertFalse(R['recover'](board(row(standings=[table(), None])),
                                      board(row(standings=[current, None])), NOW)[0])

    def test_final_half_scores_and_conflicting_result(self):
        meta = dict(provider='ESPN', eventId='1', teamIds=['11', '22'], start=KICK,
                    homeAwayVerified=True, source=SOURCE, checkedAt=NOW.isoformat())
        halves = dict(basis='ESPN explicit period IDs, regulation final', periods=[1, 2], scores=[[0, 2], [1, 0]])
        old = row(matchMetadata={**meta, 'regulationHalves': halves}, score=[2, 1])
        new = row(matchMetadata=meta, score=[2, 1])
        _, recovered = R['recover'](board(old), board(new), NOW)[0][new['id']]
        self.assertEqual(recovered['matchMetadata']['regulationHalves'], halves)
        self.assertFalse(R['recover'](board(old), board({**new, 'score': [1, 2]}), NOW)[0])
        self.assertFalse(R['recover'](board(old), board({**new, 'status': 'cancelled'}), NOW)[0])

    def test_bound_prices_keep_original_timestamp_and_require_complete_price_set(self):
        base = row()
        quote = dict(provider='MoviOdds', checkedAt='2026-12-12T17:30:00+07:00',
                     stage='prematch', period='match', bookmaker='A Bookmaker',
                     prices={'1X': 1.2, '12': 1.3, 'X2': 1.4},
                     dailyBinding={k: base[k] for k in R['IDENTITY']})
        prices = dict(quote, rowBinding=quote['dailyBinding'], market='match_winner',
                      source='https://moviodds.com/odds?sport=soccer', draw=3.2,
                      drawBookmaker='A Bookmaker', sameBookmaker=True,
                      sides=[dict(bookmaker='A Bookmaker', price=v) for v in (1.8, 3.5)])
        before = board(row(doubleChanceQuote=quote, priceInfo=prices, prices=[1.8, 3.5]))
        _, recovered = R['recover'](before, board(base), NOW)[0][base['id']]
        self.assertEqual(recovered['doubleChanceQuote']['checkedAt'], quote['checkedAt'])
        self.assertEqual(recovered['priceInfo']['draw'], 3.2)
        self.assertTrue(recovered['priceInfo']['retainedPrematch'])
        invalid = dict(quote, dailyBinding=dict(quote['dailyBinding'], aId='22'))
        self.assertFalse(R['recover'](board(row(doubleChanceQuote=invalid)), board(base), NOW)[0])
        plan, _ = R['recover'](before, board(row(prices=[1.75, None])), NOW)
        self.assertEqual(plan[base['id']][1]['prices'], [1.75, None])

    def test_disk_apply_checks_concurrent_changes(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            path = root / 'dist/sports-daily/football' / (DAY + '.json.gz')
            path.parent.mkdir(parents=True)
            after = board(row())
            content = gzip.compress(json.dumps(after[DAY]).encode())
            path.write_bytes(content)
            plan, _ = R['recover'](board(row(score=[2, 1])), after, NOW)
            self.assertEqual(path.read_bytes(), content)
            R['write_plan'](root, after, plan)
            self.assertEqual(R['A']['read'](path)['matches'][0]['score'], [2, 1])
            with self.assertRaisesRegex(ValueError, 'changed during recovery'):
                R['write_plan'](root, after, plan)


if __name__ == '__main__':
    unittest.main()
