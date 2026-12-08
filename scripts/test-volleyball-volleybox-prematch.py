import copy
import sqlite3
import unittest
from volleyball_volleybox_standings import migrate, import_table
from volleyball_source_integration_v2 import bind_reviewed_batch
from volleyball_volleybox_prematch import preview, enrich_private, BIND

NOW="2026-12-08T16:00:00Z"
URL="https://volleybox.net/example-league"
class TestPreview(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        migrate(self.db)
        self.db.executescript("""
        INSERT INTO vb2_sources VALUES(1,'Volleybox','https://volleybox.net','licensed','Synthetic grant');
        INSERT INTO vb2_sources VALUES(2,'Scores24','https://scores24.live','licensed','Synthetic grant');
        INSERT INTO vb2_teams VALUES(1,'Alpha','IT','M','indoor','club');
        INSERT INTO vb2_teams VALUES(2,'Beta','IT','M','indoor','club');
        INSERT INTO vb2_competitions VALUES(1,'Example','IT','M','indoor','national');
        INSERT INTO vb2_seasons VALUES(1,1,'2026/27');
        INSERT INTO vb2_matches VALUES(1,1,1,2,'2026-12-08T14:00:00Z','scheduled',NULL,NULL);
        """)
        for sid,source,items in ((1,URL,[("season","s",1),("team","a",1),("team","b",2),("match","x",1)]),(2,"https://scores24.live/example",[("team","11",1),("team","22",2),("match","m",1)])):
            bind_reviewed_batch(self.db,sid,[dict(entity_type=k,external_id=e,canonical_id=i,source_url=source,observed_at="2026-12-08T10:00:00Z") for k,e,i in items],reviewer="test",review_note="Synthetic binding",reviewed_at=NOW)
        self.grant={"durableStorage":True,"standings":True,"privateUse":True,"reference":"test only","reviewer":"test","reviewedAt":"2026-12-08T00:00:00Z","expiresAt":"2026-12-09T00:00:00Z"}
        self.table={"permission":self.grant,"externalSeasonId":"s","seasonLabel":"2026/27","gender":"M","scope":"regular","sourceUrl":URL,"observedAt":"2026-12-08T12:00:00Z","expectedTeams":2,"rows":[{"externalTeamId":"a","rank":1,"points":6,"played":2,"wins":2,"losses":0},{"externalTeamId":"b","rank":2,"points":0,"played":2,"wins":0,"losses":2}]}
        import_table(self.db,1,self.table,NOW,dry_run=False)
        self.row=dict(id="m",provider="Scores24",source="https://scores24.live/example",aId=11,bId=22,a="Alpha",b="Beta",competition="Example",country="Italy",discipline="teams",gender="men",start="2026-12-08T14:00:00Z",date="2026-12-08",checkedAt=NOW,status="completed")
        self.doc={"sport":"volleyball","date":self.row["date"],"matches":[self.row]}
        self.manifest={"permission":self.grant,"fixtures":[{"binding":{k:self.row[k] for k in BIND},"externalMatchId":"x","externalSeasonId":"s","scope":"regular"}]}
    def run_preview(self):
        return preview(self.db,1,self.doc,self.manifest,NOW)
    def test_prematch_only_and_no_mutation(self):
        late=copy.deepcopy(self.table);late["observedAt"]="2026-12-08T15:00:00Z";late["rows"]=[{"externalTeamId":"a","rank":1}]
        import_table(self.db,1,late,NOW,dry_run=False)
        before=copy.deepcopy(self.doc)
        changes=self.db.total_changes
        result=self.run_preview()
        self.assertEqual(result["matchedFixtures"],1)
        self.assertEqual(len(result["candidateFields"]),8)
        self.assertEqual(sum(result["candidateFields"].values()),8)
        self.assertEqual(before,self.doc)
        self.assertEqual(changes,self.db.total_changes)
        self.row["standings"]=[{"rank":1},None]
        self.assertEqual(set(self.run_preview()["candidateFields"]),{"rankB","pointsB","winsB","lossesB"})
        self.row["checkedAt"]="2026-12-08T11:00:00Z"
        self.assertEqual(self.run_preview()["rejected"],{"no_prematch_observation":1})
    def test_binding_and_permission(self):
        self.row["aId"]=22
        self.assertEqual(self.run_preview()["rejected"],{"identity_mismatch":1})
        self.row["aId"]=11
        self.row["gender"]="women"
        self.assertEqual(self.run_preview()["rejected"],{"canonical_scope_mismatch":1})
        self.grant["privateUse"]=False
        with self.assertRaises(PermissionError):self.run_preview()

    def test_private_fill_preserves_original_and_observation(self):
        before=copy.deepcopy(self.doc)
        changes=self.db.total_changes
        filled,report=enrich_private(self.db,1,self.doc,self.manifest,NOW)
        self.assertEqual(self.doc,before)
        self.assertEqual(self.db.total_changes,changes)
        self.assertEqual(report["candidateFields"],self.run_preview()["candidateFields"])
        a,b=filled["matches"][0]["standings"]
        self.assertEqual((a["rank"],a["points"],a["wins"],a["losses"]),(1,6,2,0))
        self.assertEqual((b["rank"],b["points"],b["wins"],b["losses"]),(2,0,0,2))
        self.assertEqual(a["checkedAt"],"2026-12-08T12:00:00.000000+00:00")
        self.assertEqual(filled["matches"][0]["checkedAt"],NOW)
        again,r=enrich_private(self.db,1,filled,self.manifest,NOW)
        self.assertEqual(r["candidateFields"],{})
        self.assertEqual(again,filled)
        self.row["standings"]=[{"rank":9,"provider":"Other"},None]
        out,r=enrich_private(self.db,1,self.doc,self.manifest,NOW)
        self.assertEqual(out["matches"][0]["standings"][0],self.row["standings"][0])
        self.assertEqual(set(r["candidateFields"]),{"rankB","pointsB","winsB","lossesB"})
        self.grant["durableStorage"]=False
        with self.assertRaises(PermissionError):enrich_private(self.db,1,self.doc,self.manifest,NOW)

    def test_private_coverage_counts_actual_audit_gains(self):
        from volleyball_volleybox_coverage import compare
        before=copy.deepcopy(self.doc)
        changes=self.db.total_changes
        r=compare(self.db,1,self.doc,self.manifest,NOW)
        self.assertEqual(r["addedFields"],8)
        self.assertEqual(r["availableAfter"]-r["availableBefore"],8)
        self.assertEqual(r["scope"],"private_authorized_snapshot_only")
        self.assertEqual(r["columns"]["pointsB"]["added"],1)
        self.assertEqual(r["columns"]["lossesA"]["added"],1)
        self.assertEqual(self.doc,before)
        self.assertEqual(self.db.total_changes,changes)
        # Valid history already counted by the audit is not new coverage.
        form={"matches":{"m":{"ids":[11,22],"start":self.row["start"],"records":[[2,0,1],[1,0,2]]}}}
        r=compare(self.db,1,self.doc,self.manifest,NOW,form)
        self.assertEqual(r["addedFields"],4)
        self.assertEqual(sum(r["candidateFields"].values()),8)
        self.assertEqual(r["columns"]["winsA"]["added"],0)
        self.assertEqual(r["columns"]["rankA"]["added"],1)
        self.assertEqual(self.doc,before)
        self.grant["privateUse"]=False
        with self.assertRaises(PermissionError):compare(self.db,1,self.doc,self.manifest,NOW)

if __name__=="__main__":unittest.main()
