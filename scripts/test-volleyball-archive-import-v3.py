import sqlite3
import unittest
from volleyball_archive_import_v3 import import_archive
from volleyball_source_integration_v2 import migrate, bind_reviewed_batch

NOW="2026-12-08T12:00:00Z"
def fixture(external="espn-volleyball-123",start="2026-12-07T18:00:00Z",**changes):
    return dict(id=external,provider="ESPN",aId="10",bId="20",
        date="2026-12-08",start=start,checkedAt="2026-12-08T10:00:00Z",
        gender="women",discipline="teams",status="completed",score=["3","1"],
        winner=1,source="https://example.invalid/match",**changes)
class ArchiveTest(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        migrate(self.db)
        self.db.executescript("""
          INSERT INTO vb2_sources VALUES(1,'ESPN','https://example.invalid','owned','Synthetic fixture only');
          INSERT INTO vb2_teams VALUES(1,'A','TH','W','indoor','club');
          INSERT INTO vb2_teams VALUES(2,'B','JP','W','indoor','club');
          INSERT INTO vb2_competitions VALUES(1,'League','TH','W','indoor','national');
          INSERT INTO vb2_seasons VALUES(1,1,'2026/27');
        """)
        bind_reviewed_batch(self.db,1,[dict(entity_type="team",external_id=e,canonical_id=i,
            source_url="https://example.invalid/team",observed_at="2026-12-07T00:00:00Z")
            for e,i in (("10",1),("20",2))],reviewer="Test",review_note="Synthetic",reviewed_at=NOW)
    def run_import(self,rows,**kw):
        return import_archive(self.db,dict(sport="volleyball",date="2026-12-08",matches=rows),
            1,{r["id"]:1 for r in rows},reviewer="Test",reviewed_at=NOW,**kw)
    def test_preview_and_commit(self):
        self.assertEqual(self.run_import([fixture()])["created"],1)
        self.assertEqual(self.db.execute("SELECT count(*) FROM vb2_matches").fetchone()[0],0)
        self.assertEqual(self.run_import([fixture()],dry_run=False)["created"],1)
        self.assertEqual(self.run_import([fixture()],dry_run=False)["retained"],1)
        self.assertEqual(self.db.execute("SELECT status,home_sets,away_sets FROM vb2_matches").fetchone(),("completed",3,1))
    def test_duplicate_rolls_back(self):
        with self.assertRaises(ValueError):
            self.run_import([fixture(),fixture("other")],dry_run=False)
        self.assertEqual(self.db.execute("SELECT count(*) FROM vb2_matches").fetchone()[0],0)
    def test_validation(self):
        for field,value in (("provider","Other"),("aId","999"),("gender","men"),("score",["2","1"]),("winner",2),("date","2026-12-07"),("sourceConflicts",["x"])):
            with self.subTest(field=field):
                with self.assertRaises(ValueError):
                    self.run_import([{**fixture(),field:value}],dry_run=False)
        self.assertEqual(self.db.execute("SELECT count(*) FROM vb2_matches").fetchone()[0],0)
    def test_denied_source(self):
        self.db.execute("UPDATE vb2_sources SET import_permission='display_only'")
        self.db.commit()
        with self.assertRaises(PermissionError):
            self.run_import([fixture()],dry_run=False)
if __name__=="__main__":
    unittest.main()
