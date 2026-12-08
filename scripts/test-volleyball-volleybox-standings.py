import copy
import sqlite3
import unittest
from volleyball_volleybox_standings import migrate,import_table,latest_table
from volleyball_source_integration_v2 import bind_reviewed_batch

NOW="2026-12-08T16:00:00Z"
URL="https://volleybox.net/example-league"
class TestStandings(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        migrate(self.db)
        self.db.executescript("""
        INSERT INTO vb2_sources VALUES(1,'Volleybox','https://volleybox.net','licensed','Synthetic permission fixture only');
        INSERT INTO vb2_teams VALUES(1,'Alpha','IT','M','indoor','club');
        INSERT INTO vb2_teams VALUES(2,'Beta','IT','M','indoor','club');
        INSERT INTO vb2_teams VALUES(3,'Other','IT','W','indoor','club');
        INSERT INTO vb2_competitions VALUES(1,'Example','IT','M','indoor','national');
        INSERT INTO vb2_seasons VALUES(1,1,'2026/27');
        """)
        bind_reviewed_batch(self.db,1,[dict(entity_type=k,external_id=e,canonical_id=i,source_url=URL,observed_at="2026-12-08T10:00:00Z") for k,e,i in [("season","s",1),("team","a",1),("team","b",2),("team","c",3)]],reviewer="test",review_note="Synthetic fixture",reviewed_at=NOW)
        self.doc={"permission":{"durableStorage":True,"standings":True,"reference":"test only","reviewer":"test","reviewedAt":"2026-12-08T00:00:00Z","expiresAt":"2026-12-09T00:00:00Z"},"externalSeasonId":"s","seasonLabel":"2026/27","gender":"M","scope":"regular season","sourceUrl":URL,"observedAt":"2026-12-08T12:00:00Z","expectedTeams":2,"rows":[{"externalTeamId":"a","rank":1,"points":6,"played":2,"wins":2,"losses":0},{"externalTeamId":"b","rank":2,"points":0,"played":2,"wins":0,"losses":2}]}
    def put(self,doc=None,dry_run=True):
        return import_table(self.db,1,self.doc if doc is None else doc,NOW,dry_run=dry_run)
    def test_preview_and_history(self):
        result=self.put()
        self.assertEqual(result["teamCoveragePct"],100)
        self.assertIsNone(latest_table(self.db,1,1,"regular season",NOW))
        result=self.put(dry_run=False)
        self.assertFalse(self.put(dry_run=False)["newObservation"])
        self.assertEqual(latest_table(self.db,1,1,"regular season",NOW)["rows"][1]["points"],0)
        partial=copy.deepcopy(self.doc);partial["observedAt"]="2026-12-08T13:00:00Z"
        partial["rows"]=[{"externalTeamId":"a","rank":1}]
        self.assertEqual(self.put(partial,False)["teamCoveragePct"],50)
        latest=latest_table(self.db,1,1,"regular season",NOW)
        self.assertEqual(latest["observedTeams"],1)
        self.assertIsNone(latest["rows"][0]["points"])
        self.assertEqual(latest_table(self.db,1,1,"regular season","2026-12-08T12:30:00Z")["observedTeams"],2)
        self.assertEqual(result["availableByColumn"]["losses"],2)
    def test_reject_conflicts(self):
        for patch in ({"rank":0},{"rank":3},{"points":True},{"wins":3},{"losses":1},{"externalTeamId":"c"},{"externalTeamId":"unmapped"}):
            doc=copy.deepcopy(self.doc);doc["rows"][0].update(patch)
            with self.assertRaises(ValueError):self.put(doc,False)
        for patch in ({"sourceUrl":"https://volleybox.net.evil.test/a"},{"sourceUrl":"https://women.volleybox.net/a"},{"seasonLabel":"2025/26"},{"externalSeasonId":"unknown"}):
            with self.assertRaises(ValueError):self.put(dict(self.doc,**patch),False)
        for patch in ({"standings":False},{"expiresAt":"2026-12-08T15:00:00Z"}):
            doc=copy.deepcopy(self.doc);doc["permission"].update(patch)
            with self.assertRaises(PermissionError):self.put(doc)
        self.put(dry_run=False)
        doc=copy.deepcopy(self.doc);doc["rows"][0]["points"]=5
        with self.assertRaises(ValueError):self.put(doc,False)
        self.assertEqual(self.db.execute("SELECT count(*) FROM vb2_league_tables").fetchone()[0],1)
        self.db.execute("UPDATE vb2_sources SET import_permission='display_only'");self.db.commit()
        with self.assertRaises(PermissionError):self.put()
if __name__=="__main__":unittest.main()
