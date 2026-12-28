"""Offline regression tests for published season tables and exact fixture joins."""
import datetime as dt
import json
from pathlib import Path
import runpy
import unittest

A = runpy.run_path(str(Path(__file__).with_name('football-week-alternative.py')))
NOW = dt.datetime.fromisoformat('2026-12-28T12:00:00+07:00')
DAY = NOW.date().isoformat()


def page(lid, data, matches, prior=False):
    country, league, slug, _ = A['RULES'][lid]
    season = '2025/2026' if prior else '2026/2027'
    details = dict(id=lid, country=country, name=league, seopath=slug, gender='male',
                   selectedSeason=season, latestSeason='2026/2027', type='league')
    data.update(leagueId=lid, leagueName=league, ccode=country)
    props = dict(details=details, table=[{'data':data}], fixtures=dict(allMatches=matches))
    raw = '<script id="__NEXT_DATA__" type="application/json">' + json.dumps(dict(props=dict(pageProps=props))) + '</script>'
    return A['parse'](raw.encode(), lid, 2026, NOW.isoformat(), NOW, previous=prior)


def team(idx, team_id, played):
    return dict(id=team_id, idx=idx, name='Club '+str(team_id), played=played, wins=0, draws=played, losses=0,
                goalConDiff=0, scoresStr='0-0', pts=played)


def fixture(a, b, finished):
    stamp = '2026-12-21T15:00:00Z' if finished else '2026-12-28T15:00:00Z'
    return dict(home=dict(id=str(a)), away=dict(id=str(b)),
                status=dict(utcTime=stamp, finished=finished, started=finished, cancelled=False))


class Published(unittest.TestCase):
    def setUp(self):
        rows = [team(i, i, 1) for i in range(1, 21)]
        rows[0].update(name='Al Talaba', id=101660)
        rows[1].update(name='Al-Mosul', id=1811191)
        self.data = dict(table=dict(all=rows), ongoing=[], composite=False,
                         selectedSeason='2026/2027', isCurrentSeason=True)
        self.games = [fixture(rows[i]['id'],rows[i+1]['id'],True) for i in range(0,20,2)]
        self.games.append(fixture(101660,1811191,False))
        self.row = dict(country='Iraq', competition='Iraq Stars League', a='Al Talaba',
                        b='Mosul FC', start=DAY+'T22:00:00+07:00', date=DAY)
        self.tables = {A['urls'](524, 2026)[0]:page(524,self.data,self.games)}

    def lookup(self, **changes):
        return A['lookup'](dict(self.row, **changes), DAY, NOW, self.tables)

    def test_only_exact_fixture_and_club_pair(self):
        data = self.lookup()
        self.assertEqual(data['sourceTeamIds'], ['101660','1811191'])
        self.assertEqual(data['previous'], [None, None])
        self.assertEqual([s['rank'] for s in data['standings']], [1,2])
        for change in [dict(start=DAY+'T22:01:00+07:00'), dict(country='Jordan'), dict(gender='women'),
                       dict(a='Al-Mosul', b='Al Talaba'), dict(a='Club 3')]:
            self.assertIsNone(self.lookup(**change))
        self.games.append(self.games[-1])
        self.tables[A['urls'](524,2026)[0]] = page(524,self.data,self.games)
        self.assertIsNone(self.lookup())

    def test_rejects_live_partial_or_inconsistent_tables(self):
        self.data['ongoing'] = [1]
        with self.assertRaises(ValueError):
            page(524,self.data,self.games)
        self.data['ongoing'] = []
        with self.assertRaises(ValueError):
            page(524,self.data,self.games[1:])
        self.data['table']['all'][0]['wins'] = 1
        with self.assertRaises(ValueError):
            page(524,self.data,self.games)

    def test_closed_table_requires_complete_edition_and_unique_clubs(self):
        names = ['Al-Talaba (Baghdad)', 'Mosul'] + [f'Club {i}' for i in range(3,21)]
        header = '<TITLE>Iraq 2025/26</TITLE><h4><a>Iraqi Stars League 2025/26</a></h4><pre>Final Table:\n'
        rows = [f'{i}.{name} 38 0 38 0 0-0 38\n' for i,name in enumerate(names,1)]
        def archive(lines):
            raw = (header+''.join(lines)+'</pre>Author: Karel Stokkermans').encode()
            return A['parse'](raw,524,2026,NOW.isoformat(),NOW,previous=True)
        self.tables[A['urls'](524,2026)[1]] = archive(rows)
        self.assertEqual([s['rank'] for s in self.lookup()['previous']], [1,2])
        with self.assertRaises(ValueError):
            archive(rows[:-1])
        with self.assertRaises(ValueError):
            archive([rows[0], rows[1].replace('Mosul',names[0]), *rows[2:]])

    def test_promoted_club_requires_full_championship_group(self):
        header = '<a name="nnl">Nigeria National League</a><a name="2champ">Championship Round</a>Final Table:\n'
        lines = ['1.Sporting Lagos 3 2 0 1 5- 1 6', '2.Inter Lagos FC 3 2 0 1 3- 1 6',
                 '3.Ranchers Bees (Kaduna) 3 1 0 2 3- 4 3', '4.Doma United FC (Gombe) 3 1 0 2 2- 7 3']
        clubs = A['nigeria_championship'](header+'\n'.join(lines))
        self.assertEqual([club['rank'] for club in clubs], [1,2,3,4])
        self.assertTrue(all(club['tier'] == 2 for club in clubs))
        self.assertEqual(A['nigeria_championship'](header+'\n'.join(lines[:-1])), [])

    def test_table_expires_at_midnight_and_future_observations_are_rejected(self):
        current = next(iter(self.tables.values()))
        current['checkedAt'] = (NOW-dt.timedelta(hours=13)).isoformat()
        self.assertIsNone(self.lookup())
        current['checkedAt'] = (NOW+dt.timedelta(seconds=1)).isoformat()
        self.assertIsNone(self.lookup())

    def test_split_final_round_applies_offset_and_verifies_membership(self):
        def group(name, ids, played):
            return dict(leagueName=name, table=dict(all=[team(i,tid,played) for i,tid in enumerate(ids,1)]))
        top = group('Championship Round', range(1,7), 36)
        bottom = group('Relegation Round', range(14,6,-1), 33)
        regular = group('Regular Season', range(1,15), 26)
        src = dict(tables=[top,bottom,regular])
        parsed = page(127,src,[],prior=True)
        self.assertEqual(parsed['rows'][6]['teamId'], '14')
        self.assertEqual(parsed['rows'][6]['rank'], 7)
        bottom['table']['all'][0]['id'] = 25
        with self.assertRaises(ValueError):
            page(127,src,[],prior=True)


if __name__ == '__main__':
    unittest.main()
