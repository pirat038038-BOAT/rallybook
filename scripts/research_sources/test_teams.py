"""Offline regression checks for the football and basketball source catalogue."""
import datetime as dt
import json
import unittest

if __package__:
    from .teams import sources
else:
    from teams import sources


class Teams(unittest.TestCase):
    feeds = {s['id']: s for s in sources(dt.date(2026, 12, 26))}
    match = {
        'matchID': 123, 'leagueSeason': 2026, 'leagueShortcut': 'bl1',
        'matchDateTimeUTC': '2026-10-31T18:00:00Z', 'matchIsFinished': True,
        'team1': {'teamId': 11, 'teamName': 'Home'}, 'team2': {'teamId': 22, 'teamName': 'Away'},
        'matchResults': [
            {'resultTypeKind': 'After90Minutes', 'pointsTeam1': 2, 'pointsTeam2': 2},
            {'resultTypeKind': 'HalfTime', 'pointsTeam1': 1, 'pointsTeam2': 0}
        ],
        'goals': [{'matchMinute': 92, 'isOvertime': True, 'scoreTeam1': 2, 'scoreTeam2': 2}]
    }

    def test_registry(self):
        self.assertEqual(len(self.feeds), 12)
        self.assertEqual(sum('records' in s for s in self.feeds.values()), 8)
        for key, feed in self.feeds.items():
            self.assertRegex(key, '^[a-z0-9-]+$')
            self.assertTrue(feed['url'].startswith('https://'))
            self.assertTrue(feed['link'].startswith('https://'))
            self.assertIn(feed['sport'], ('basketball', 'football'))
            with self.assertRaises(ValueError):
                feed['parse'](b'<html>not data</html>')

    def test_half_time_date_and_league_isolation(self):
        feed = self.feeds['openligadb-bl1']
        raw = json.dumps([self.match]).encode()
        self.assertEqual(feed['parse'](raw), ['2026-11-01'])
        self.assertEqual(feed['records'](raw), [['2026-11-01', 'Home', 'Away', 2, 2, 1, 0, '123', 'Bundesliga']])
        self.assertEqual(self.feeds['openligadb-bl2']['records'](raw), [])
        old = {s['id']: s for s in sources(dt.date(2026, 2, 1))}
        self.assertTrue(old['openligadb-pl']['url'].endswith('/epl/2025'))
        self.assertEqual(old['openligadb-bl1']['records'](raw), [])

    def test_openliga_rejects_conflicts_partial_and_extra_time(self):
        feed = self.feeds['openligadb-bl1']
        results = self.match['matchResults']
        for bad in [
                {'matchIsFinished': False}, {'team2': self.match['team1']}, {'matchID': True},
                {'matchDateTimeUTC': '2026-10-01T18:30'}, {'matchDateTimeUTC': '2027-05-01T11:00:00Z'},
                {'matchResults': results[:1]}, {'matchResults': results+[dict(results[0], resultTypeKind='ExtraTime')]},
                {'matchResults': [results[0], dict(results[1], pointsTeam2=3)]},
                {'matchResults': [results[0], dict(results[1], pointsTeam1=True)]},
                {'goals': [{'scoreTeam1': 3, 'scoreTeam2': 2}]}]:
            self.assertEqual(feed['parse'](json.dumps([{**self.match, **bad}]).encode()), [])
        self.assertEqual(feed['records'](json.dumps([self.match]*2).encode()), [])

    def test_two_views_required_and_home_first(self):
        feed = self.feeds['nba-elo']
        header = b'game_id,lg_id,_iscopy,date_game,team_id,opp_id,pts,opp_pts,game_location,game_result\n'
        away = b'201506170CLE,NBA,0,6/16/2015,GSW,CLE,105,97,A,W\n'
        home = b'201506170CLE,NBA,1,6/16/2015,CLE,GSW,97,105,H,L\n'
        self.assertEqual(feed['records'](header+away+home),
                         [['2015-06-16', 'CLE', 'GSW', 97, 105, None, None, '201506170CLE', 'NBA']])
        for rows in [away, away+home+away, away+home.replace(b'105',b'110'),
                     away+home.replace(b',H,', b',N,'), away+home.replace(b',1,', b',0,')]:
            self.assertEqual(feed['parse'](header+rows), [])

    def test_annual_identity_and_date_integrity(self):
        women = b'Year,School,Seed\n2011,Alpha,1\n2011,Alpha,1\n2011,Beta,4\n'
        self.assertEqual(self.feeds['ncaa-women']['parse'](women), [None, None])
        raptor = b'player_id,season,raptor_total\nab,1998,-0.33\nab,1999,NaN\n'
        self.assertEqual(self.feeds['nba-raptor']['parse'](raptor), [None])
        histories = b'year,round,favorite,underdog,favorite_probability,favorite_win_flag\n2011,1,A,B,0.7,1\n'
        self.assertEqual(self.feeds['ncaa-history']['parse'](histories), [None])
        cup = b'match_id,tournament_id,match_date,home_team_id,away_team_id,home_team_score,away_team_score,tournament_name,home_team_name,away_team_name,extra_time,penalty_shootout\n'
        line = b'1,WC,2022-12-18,A,B,3,3,World Cup,Argentina,France,1,1\n'
        self.assertEqual(self.feeds['fjelstul-worldcup']['parse'](cup+line), ['2022-12-18'])
        self.assertEqual(self.feeds['fjelstul-worldcup']['parse'](cup+line+line), [])
        match = {'match_id': 1, 'competition': {'competition_id': 43}, 'season': {'season_id': 106},
                 'match_status': 'available', 'home_team': {'home_team_id': 2}, 'away_team': {'away_team_id': 3},
                 'home_score': 0, 'away_score': 2, 'match_date': '2022-11-20'}
        parse=self.feeds['statsbomb-wc2022']['parse']
        self.assertEqual(parse(json.dumps([match,match]).encode()), ['2022-11-20'])
        self.assertEqual(parse(json.dumps([match,dict(match,away_score=1),match]).encode()), [])
        self.assertEqual(parse(json.dumps([dict(match,match_date='2025-01-01')]).encode()), [])


if __name__ == '__main__':
    unittest.main()
