"""Offline integrity checks for the CC0 lineup and appearance overlay."""
from pathlib import Path
import runpy
import unittest

ROOT = Path(__file__).resolve().parents[1]
m = runpy.run_path(str(ROOT/'scripts/football-career-open.py'))
stage = runpy.run_path(str(ROOT/'scripts/stage-football-career.py'))


def fixture():
    registry = stage['Registry']()
    registry.team('364', 'Liverpool')
    registry.team('359', 'Arsenal')
    registry.person('173896', 'Mohamed Salah', '364', dob='1992-06-15')
    row = [123, '2021-01-10', 'GB1', 2020, '31', '11', 1, 0, 'Test Ground', None, None, 'fixture',
           [[173896, 0, 1, 86, 1, 0, 0, 0, 11]]]
    packet = dict(schema=1, source=m['SOURCE'], ids={'173896': ['148455', '1992-06-15']},
                  clubs={'31': ['364', 'Liverpool', 20, 20], '11': ['359', 'Arsenal', 15, 15]}, games=[row])
    snapshot = dict(source=m['SOURCE'], players={'173896': dict(tmId='148455', dob='1992-06-15')})
    return registry, packet, snapshot


def existing(reg, day='2021-01-10', score=(1, 0), player=False):
    players = [dict(id='173896', teamId='364', name='Mohamed Salah', role='starter', goals=1)] if player else []
    reg.add(dict(id='example', day=day, aId='364', a='Liverpool', bId='359', b='Arsenal',
                 score=list(score), feed='eng.1', league='Premier League', season='2020/21', source='original',
                 players=players))


class OpenMatches(unittest.TestCase):
    def test_score_only_merge_preserves_original_and_idempotence(self):
        reg, pkt, snapshot = fixture()
        existing(reg)
        counts = m['apply'](reg, pkt, snapshot)
        self.assertEqual(counts['merged'], 1)
        self.assertEqual(len(reg.games), 1)
        self.assertEqual(reg.games[0]['source'], 'original')
        self.assertEqual(reg.logs['173896'][0][2]['goals'], 1)
        self.assertFalse(m['apply'](reg, pkt, snapshot))
        self.assertEqual(len(reg.logs['173896']), 1)

    def test_occupied_neighbour_date_and_disputed_score_rejected(self):
        for kwargs in (dict(player=True), dict(day='2021-01-11'), dict(score=(0, 1))):
            reg, pkt, snapshot = fixture()
            existing(reg, **kwargs)
            self.assertFalse(m['apply'](reg, pkt, snapshot))
            self.assertEqual(len(reg.games), 1)
            self.assertNotIn('appearanceSource', reg.games[0])

    def test_competition_and_season_must_match(self):
        for field, value in (('feed', 'eng.fa'), ('feed', ''), ('season', '2019/20'), ('season', '2020/25')):
            reg, pkt, snapshot = fixture()
            existing(reg)
            reg.games[0][field] = value
            self.assertFalse(m['apply'](reg, pkt, snapshot))
            self.assertNotIn('appearanceSource', reg.games[0])
        reg, pkt, snapshot = fixture()
        existing(reg)
        reg.games[0].update(feed='', id='E0/2021/32', season='2020-21')
        self.assertEqual(m['apply'](reg, pkt, snapshot)['merged'], 1)

    def test_scottish_score_only_fixture_requires_matching_league(self):
        reg, pkt, snapshot = fixture()
        existing(reg)
        reg.games[0].update(feed='', id='SC0/2021/32')
        self.assertFalse(m['apply'](reg, pkt, snapshot))
        pkt['games'][0][2] = 'SC1'
        self.assertEqual(m['apply'](reg, pkt, snapshot)['merged'], 1)
        self.assertEqual(reg.games[0]['feed'], 'sco.1')
        self.assertEqual(reg.games[0]['score'], [1, 0])
        self.assertEqual(reg.games[0]['source'], 'original')
        self.assertTrue(reg.games[0]['appearanceSource'].endswith('/123'))

    def test_profile_and_dob_required(self):
        reg, pkt, snapshot = fixture()
        reg.births['173896'].add('2004-02-29')
        self.assertFalse(m['apply'](reg, pkt, snapshot))
        reg.births['173896'] = {'1992-06-15'}
        snapshot['players']['173896']['tmId'] = '999'
        self.assertFalse(m['apply'](reg, pkt, snapshot))

    def test_fresh_match_never_invents_times(self):
        reg, pkt, snapshot = fixture()
        m['apply'](reg, pkt, snapshot)
        self.assertTrue(reg.games[0]['sourceDay'])
        self.assertNotIn('start', reg.games[0])
        stat = reg.logs['173896'][0][2]
        self.assertEqual(stat['minutes'], 86)
        self.assertFalse(set(stat).intersection(('events', 'enter', 'exit')))

    def test_require_appearance_and_explicit_squad_role(self):
        r = dict(game_id='123', date='2021-01-10', player_id='148455', type='substitutes', number='11', club_id='31')
        a = dict(r, player_club_id='31', competition_id='GB1', minutes_played='27', goals='1', assists='0',
                 yellow_cards='0', red_cards='0')
        for lineups, apps, expected in (([r], [], 0), ([], [a], 0), ([r, r], [a], 0),
                                        ([r], [dict(a, player_club_id='11')], 0), ([r], [dict(a, minutes_played='0')], 0),
                                        ([r], [dict(a, competition_id='CL')], 0), ([r], [a], 1)):
            g = fixture()[1]['games'][0]
            g[-1] = []
            m['link_appearances']({'123': g}, {'148455': ('173896', '1992-06-15', {(2020, '31')})}, lineups, apps)
            self.assertEqual(len(g[-1]), expected)
            if expected:
                self.assertEqual(g[-1][0][:5], [173896, 0, 0, 27, 1])

    def test_published_evidence(self):
        p = m['read'](m['OUTPUT'])
        self.assertEqual(len({r[0] for r in p['games']}), len(p['games']))
        self.assertEqual(len({c[0] for c in p['clubs'].values()}), len(p['clubs']))
        for tid, _, verified, exact in p['clubs'].values():
            self.assertTrue(tid.isdigit() and (verified >= 10 or exact >= 6))
        for row in p['games']:
            self.assertTrue(m['safe_rows'](row))
            self.assertLessEqual(row[1], p['asOf'])
            self.assertNotEqual(row[4], row[5])
            for pid, side, start, minutes, *_ in row[-1]:
                self.assertIn(str(pid), p['ids'])
                self.assertIn((side, start), ((0, 0), (0, 1), (1, 0), (1, 1)))
                self.assertTrue(0 < minutes <= 130)


if __name__ == '__main__':
    unittest.main()
