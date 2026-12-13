"""Synthetic data only; run with python scripts/test-volleyball-team-form-v67.py."""
import sqlite3
import unittest
from volleyball_historical_results_v6 import migrate
from volleyball_source_integration_v2 import bind_reviewed_batch
from volleyball_team_form_v4 import team_form

class TeamFormTest(unittest.TestCase):
    def setUp(self):
        c=self.conn=sqlite3.connect(":memory:")
        self.addCleanup(c.close)
        migrate(c)
        c.execute("INSERT INTO vb2_sources VALUES(1,'Test','https://example.invalid','owned','Synthetic only')")
        c.execute("INSERT INTO vb2_competitions VALUES(1,'League','Italy','M','indoor','1')")
        c.execute("INSERT INTO vb2_seasons VALUES(1,1,'Test')")
        c.executemany("INSERT INTO vb2_teams VALUES(?,?,'Italy','M','indoor','club')",[(1,'A'),(2,'B')])
        c.executemany("INSERT INTO vb2_matches VALUES(?,1,?,?,?,?,?,?)",[
            (1,1,2,'2026-01-01T10:00:00+00:00','completed',3,1),
            (2,2,1,'2026-01-02T10:00:00+00:00','completed',3,2),
            (3,1,2,'2026-01-03T10:00:00+00:00','completed',3,0),
            (4,1,2,'2026-01-04T10:00:00+00:00','completed',3,0)])
        bind_reviewed_batch(c,1,[dict(entity_type='match',external_id=str(i),canonical_id=i,source_url='https://example.invalid/test',observed_at='2025-12-01T00:00:00+00:00') for i in range(1,5)],reviewer='test',review_note='synthetic',reviewed_at='2025-12-02T00:00:00+00:00')
        c.executemany("INSERT INTO vb2_result_observations VALUES(1,?,?,'https://example.invalid/test',?,?)",[
            (1,'2026-01-01T12:00:00+00:00',3,1),
            (2,'2026-01-02T12:00:00+00:00',3,2),
            (3,'2026-01-06T00:00:00+00:00',3,0),
            (4,'2026-01-04T12:00:00+00:00',3,1)])
        c.commit()

    def test_strict_cutoff_and_scope(self):
        result=team_form(self.conn,1,'2026-01-05T00:00:00+00:00',season_id=1,opponent_id=2,require_observation=True)
        self.assertEqual(result['missing_result_evidence'],2)
        overall=result['windows']['overall']['5']
        self.assertEqual((overall['played'],overall['wins'],overall['losses'],overall['sets_difference']),(2,1,1,1))
        self.assertEqual(overall['form'],['L','W'])
        self.assertEqual(overall['average_sets_for'],2.5)
        self.assertFalse(overall['full_window'])
        self.assertEqual(result['windows']['home']['all']['played'],1)
        self.assertEqual(result['windows']['away']['all']['losses'],1)

    def test_advanced_form_and_set_evidence(self):
        c=self.conn
        for no,h,a in [(1,25,20),(2,20,25),(3,25,19),(4,25,22)]:
            c.execute("INSERT INTO vb6_set_score_observations VALUES(1,1,?,'https://example.invalid/test',?,?,?)",
                ('2026-01-01T12:00:00+00:00',no,h,a))
        for no,h,a in [(1,25,20),(2,25,19),(3,20,25),(4,20,25),(5,15,12)]:
            c.execute("INSERT INTO vb6_set_score_observations VALUES(1,2,?,'https://example.invalid/test',?,?,?)",
                ('2026-01-06T00:00:00+00:00',no,h,a))
        result=team_form(c,1,'2026-01-05T00:00:00+00:00',season_id=1,require_observation=True)['windows']['overall']['5']
        self.assertEqual(result['score_distribution']['3:1'],1)
        self.assertEqual(result['score_distribution']['2:3'],1)
        self.assertEqual(result['current_streak'],{'result':'L','length':1})
        self.assertEqual(result['longest_win_streak'],1)
        self.assertEqual(result['deciding_set_matches'],1)
        self.assertEqual(result['deciding_set_wins'],0)
        sets=result['set_analysis']
        self.assertEqual(sets['verified_matches'],1)
        self.assertEqual(sets['coverage_percent'],50.0)
        self.assertEqual(sets['sets']['1']['wins'],1)
        self.assertEqual(sets['sets']['2']['losses'],1)
        self.assertIsNone(sets['sets']['5']['win_rate_percent'])

    def test_h2h_shared_sample_and_home_away(self):
        from volleyball_league_center_v5 import h2h
        now='2026-01-05T00:00:00+00:00'
        overall=h2h(self.conn,1,2,now,season_id=1,window=5,page_size=1)
        x,y=overall['comparison']['team_a'],overall['comparison']['team_b']
        self.assertEqual(x['match_ids'],y['match_ids'])
        self.assertEqual(x['wins'],y['losses'])
        self.assertEqual(overall['history']['total'],2)
        self.assertEqual(overall['history']['rows'][0]['match_id'],2)
        second=h2h(self.conn,1,2,now,season_id=1,window=5,page=2,page_size=1)
        self.assertEqual(second['history']['rows'][0]['match_id'],1)
        home=h2h(self.conn,1,2,now,season_id=1,window=5,side='home')
        self.assertEqual(home['comparison']['side_b'],'away')
        self.assertEqual(home['comparison']['team_a']['match_ids'],[1])
        self.assertEqual(home['comparison']['team_b']['losses'],1)
        self.assertEqual(home['history']['rows'][0]['score_a'],3)
        self.assertEqual(home['history']['rows'][0]['score_b'],1)
        away=h2h(self.conn,1,2,now,season_id=1,window='all',side='away')
        self.assertEqual(away['history']['rows'][0]['winner_id'],2)
        self.assertIsNone(away['history']['rows'][0]['set_scores'])

    def test_permission_revoked(self):
        self.conn.execute("UPDATE vb2_sources SET import_permission='display_only' WHERE id=1")
        result=team_form(self.conn,1,'2026-01-05T00:00:00+00:00',require_observation=True)
        self.assertEqual(result['eligible_matches'],0)
        self.assertIsNone(result['windows']['overall']['5']['win_rate_percent'])

if __name__=='__main__':unittest.main()
