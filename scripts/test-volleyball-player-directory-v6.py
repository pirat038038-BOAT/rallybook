"""Synthetic data only. Run: python scripts/test-volleyball-player-directory-v6.py"""
import sqlite3
import unittest
from unittest.mock import patch
import volleyball_player_directory_v6 as v6
from volleyball_source_integration_v2 import bind_reviewed_batch

class DirectoryTest(unittest.TestCase):
    def setUp(self):
        c=self.conn=sqlite3.connect(":memory:")
        self.addCleanup(c.close)
        v6.migrate(c)
        c.execute("INSERT INTO vb2_sources VALUES(1,'Test','https://example.invalid','owned','Synthetic test')")
        c.execute("INSERT INTO vb2_competitions VALUES(1,'Test League','Italy','W','indoor','1')")
        c.execute("INSERT INTO vb2_seasons VALUES(1,1,'Test')")
        c.executemany("INSERT INTO vb2_teams VALUES(?,?,'Italy','W','indoor','club')",[(1,'A'),(2,'B')])
        c.executemany("INSERT INTO vb2_people VALUES(?,?,'player',NULL,NULL)",[(1,'Player A'),(2,'Player B')])
        c.execute("INSERT INTO vb2_matches VALUES(1,1,1,2,'2026-01-20T12:00:00+00:00','scheduled',NULL,NULL)")
        bind_reviewed_batch(c,1,[dict(entity_type=k,external_id=e,canonical_id=i,source_url="https://example.invalid/test",observed_at="2026-01-01T00:00:00+00:00") for k,e,i in [('season','s',1),('team','t',1),('person','a',1),('person','b',2)]],reviewer="test",review_note="synthetic",reviewed_at="2026-01-01T01:00:00+00:00")
        c.commit()
        p=patch.object(v6,"mapping",return_value={"rows":[{"key":"test","state":"bound","approved_bindings":[{"sourceId":1}],"seasons":[{"id":1}]}]})
        p.start()
        self.addCleanup(p.stop)

    def profile(self,fields,dry_run=False):
        return v6.import_profile(self.conn,1,"a",observed_at="2026-01-02T00:00:00+00:00",evidence_url="https://example.invalid/player",fields=fields,now="2026-01-05T00:00:00+00:00",public_confirmed=True,dry_run=dry_run)

    def test_profile_validation_and_permissions(self):
        self.profile({"height_cm":185},dry_run=True)
        self.assertEqual(v6.profile_observations(self.conn,1,"2026-01-05T00:00:00+00:00"),[])
        with self.assertRaises(PermissionError):self.profile({"photo_url":"https://example.invalid/photo"})
        self.profile({"height_cm":185})
        self.assertEqual(v6.profile_observations(self.conn,1,"2026-01-01T00:00:00+00:00"),[])
        self.assertEqual(v6.profile_observations(self.conn,1,"2026-01-05T00:00:00+00:00")[0]["height_cm"],185)
        with self.assertRaises(ValueError):self.profile({"height_cm":190})
        self.conn.execute("UPDATE vb2_sources SET import_permission='display_only' WHERE id=1")
        self.assertEqual(v6.profile_observations(self.conn,1,"2026-01-05T00:00:00+00:00"),[])

    def test_roster_history(self):
        for day,entries in [("2026-01-02",[{"external_person_id":"a","jersey":"10"}]),("2026-01-03",[{"external_person_id":"b","jersey":"12"}])]:
            v6.import_roster(self.conn,"test",1,"s","t",observed_at=day+"T00:00:00+00:00",evidence_url="https://example.invalid/roster",entries=entries,now="2026-01-05T00:00:00+00:00",complete_confirmed=True,dry_run=False)
        old=v6.roster_at(self.conn,1,1,1,"2026-01-02T12:00:00+00:00")
        new=v6.roster_at(self.conn,1,1,1,"2026-01-05T00:00:00+00:00")
        self.assertEqual(old["rows"][0]["person_id"],1)
        self.assertEqual(new["rows"][0]["person_id"],2)

if __name__=="__main__":unittest.main()
