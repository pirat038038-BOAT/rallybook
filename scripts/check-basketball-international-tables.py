"""Offline tests for cross-provider standings and both-team identity."""
from copy import deepcopy
from pathlib import Path
import runpy
import unittest
from urllib.error import HTTPError

HERE = Path(__file__).parent
M = runpy.run_path(str(HERE/'basketball-international-tables.py'))
F = runpy.run_path(str(HERE/'check-basketball-archive-form.py'))
NOW = F['NOW']
KEY = M['LEAGUES']['Japan', 'Japan. B League One']


def table():
    proof = dict(provider='AiScore', gender='men', checkedAt=NOW.isoformat(), source=M['_url'](KEY))
    rows = []
    for name, team, rank in [('Bravo','b',2), ('Alpha','a',1)]:
        counts = dict(rank=rank, wins=10-rank, losses=rank)
        rows.append(dict(**proof, **counts, name=name, teamId=team, scope='One', league=KEY[1],
                         basis='latest_verified_table', basketballStanding=True, seasonId='s', season='26-27',
                         views=dict(overall=dict(**counts, draws=0, played=10))))
    return dict(**proof, sport='basketball', leagueName=KEY[1], rows=rows)


class International(unittest.TestCase):
    def setUp(self):
        self.row = F['fixture'](1, '2026-12-26', 'Alpha', 'Bravo')

    def test_window(self):
        calls = []
        ctx = {'fetch': lambda url, ttl: (calls.append(url), NOW.isoformat()),
               'A': {'standings_page': lambda *args: table()}}
        observed = M['refresh']([self.row, self.row], NOW, ctx)
        self.assertEqual(calls, [M['_url'](KEY)])
        self.assertEqual(M['apply']([self.row], observed, NOW), 2)
        a, b = self.row['standings']
        self.assertEqual([a['rank'], b['rank']], [1,2])
        self.assertEqual(a['fixtureBinding']['teamIds'], [self.row['aId'], self.row['bId']])
        self.assertEqual(a['fixtureBinding']['tableTeamIds'], ['a','b'])
        self.assertEqual(M['apply']([self.row], observed, NOW), 0)

    def rejected(self, row, data):
        before = deepcopy(row)
        self.assertEqual(M['apply']([row], {KEY:data}, NOW), 0)
        self.assertEqual(row, before)

    def test_identity(self):
        for patch in [dict(a='Alpha BC'), dict(b='Bravo Jr'), dict(country='US'), dict(gender='women'),
                      dict(competition='Japan. Cup'), dict(standings=[dict(rank=1), None]),
                      dict(bId=self.row['aId']), dict(sourceConflicts=True), dict(kickoffConfirmed=False),
                      dict(source='https://example.org/'), dict(date='2026-12-31')]:
            self.rejected(dict(self.row, **patch), table())
        for patch in [dict(name='Alpha!'),dict(teamId='b')]:
            data = table()
            data['rows'].append(dict(data['rows'][0], **{'teamId':'new','name':'Other',**patch}))
            self.rejected(self.row, data)

    def test_table_proof(self):
        for patch in [dict(rank=True), dict(seasonId='bad'), dict(source='https://example.org/'),
                      dict(wins=11), dict(league='Other'), dict(gender='women')]:
            data = table()
            data['rows'][0].update(patch)
            self.rejected(self.row, data)
        for at in ('2026-12-26T11:59+07:00','2026-12-26T13:01+07:00'):
            data = table()
            for item in [data, *data['rows']]:
                item['checkedAt'] = at
            self.rejected(self.row, data)
        data = table()
        for item in data['rows']:
            item['season'] = '24-25'
        self.rejected(self.row, data)

    def test_paused_provider(self):
        for code in (403, 429):
            calls = []
            def fetch(url, ttl):
                calls.append(url)
                raise HTTPError(url, code, 'paused', {}, None)
            other = dict(self.row, country='Germany', competition='Germany. BBL')
            self.assertEqual(M['refresh']([self.row, other], NOW, {'fetch':fetch}), {})
            self.assertEqual(len(calls), 1)


if __name__ == '__main__':
    unittest.main()
