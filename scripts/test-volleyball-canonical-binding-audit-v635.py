"""Offline synthetic tests for the V6.35 canonical binding audit."""
import sqlite3
import unittest
from copy import deepcopy
from volleyball_canonical_binding_audit_v635 import audit
from volleyball_league_expansion_v632 import load_b,load_c,load_d
from volleyball_priority_daily_v628 import load_registry
from volleyball_source_integration_v2 import migrate,bind_reviewed_batch

class CanonicalAuditTest(unittest.TestCase):
    def setUp(self):
        self.conn=sqlite3.connect(":memory:")
        self.addCleanup(self.conn.close)
        self.registries=(load_registry(),load_b(),load_c(),load_d())
        migrate(self.conn)
        self.conn.executemany("INSERT INTO vb2_sources VALUES(?,?,?,?,?)",[
            (1,"Synthetic approved","https://example.invalid","owned","Synthetic test"),
            (2,"Synthetic restricted","https://example.invalid","display_only","Synthetic test")])
        self.conn.executemany("INSERT INTO vb2_competitions VALUES(?,?,?,?,?,?)",[
            (1,"SuperLega","Italy","M","indoor","1"),
            (2,"Serie A1 Femminile","Italy","W","indoor","1"),
            (3,"Serie A2","Italy","M","indoor","2"),
            (4,"Serie A2","Italy","M","indoor","2"),
            (5,"SuperLega","Italy","W","indoor","1")])
        self.conn.execute("INSERT INTO vb2_seasons VALUES(1,1,'2026/27')")
        bind_reviewed_batch(self.conn,1,[
            dict(entity_type="competition",external_id="reviewed-m",canonical_id=1,source_url="https://example.invalid/1",observed_at="2026-01-01T00:00:00Z"),
            dict(entity_type="competition",external_id="ambiguous",canonical_id=3,source_url="https://example.invalid/3",observed_at="2026-01-01T00:00:00Z")],
            reviewer="test",review_note="Synthetic only",reviewed_at="2026-01-02T00:00:00Z")
        self.conn.execute("INSERT INTO vb2_source_records VALUES(1,'competition','unreviewed',2,'https://example.invalid/2','2026-01-01T00:00:00Z')")
        self.conn.execute("INSERT INTO vb2_source_records VALUES(2,'competition','restricted',2,'https://example.invalid/2','2026-01-01T00:00:00Z')")
        self.conn.execute("INSERT INTO vb2_binding_reviews VALUES(2,'competition','restricted','test','Synthetic only','2026-01-02T00:00:00Z')")
        self.conn.commit()

    def test_scope_and_review(self):
        self.conn.execute("PRAGMA query_only=ON")
        before=self.conn.total_changes
        report=audit(self.conn,self.registries)
        rows={r["key"]:r for r in report["rows"]}
        self.assertEqual(report["targetCompetitions"],250)
        self.assertEqual(rows["VB_ITA_M_01"]["state"],"reviewed_binding_available")
        self.assertEqual(rows["VB_ITA_M_01"]["canonicalId"],1)
        self.assertEqual(rows["VB_ITA_M_01"]["seasons"],[{"id":1,"label":"2026/27"}])
        self.assertEqual(rows["VB_ITA_W_01"]["state"],"canonical_needs_reviewed_binding")
        self.assertEqual(rows["VB_ITA_W_01"]["registryReviewProposals"],[])
        self.assertEqual(rows["VB_ITA_M_02"]["state"],"ambiguous_canonical")
        self.assertEqual(rows["VB_ITA_M_02"]["registryReviewProposals"],[])
        self.assertEqual(report["leaguesWithRegistryReviewProposals"],1)
        self.assertIsNone(report["verifiedSeasonCoveragePct"])
        self.assertEqual(self.conn.total_changes,before)

    def test_configured_binding(self):
        regs=deepcopy(self.registries)
        row=next(r for r in regs[0]["targets"] if r["key"]=="VB_ITA_M_01")
        row["providerBindings"]=[{"sourceId":1,"externalId":"reviewed-m"}]
        r=audit(self.conn,regs)
        self.assertEqual(r["configuredValidLeagues"],1)
        row["providerBindings"].append({"sourceId":1,"externalId":"unreviewed"})
        r=audit(self.conn,regs)
        self.assertEqual(r["configuredValidLeagues"],0)
        self.assertEqual(next(x for x in r["rows"] if x["key"]==row["key"])["state"],"configured_binding_invalid")

    def test_web_filter(self):
        from volleyball_web_center_v3 import render
        html=render(self.conn,"/canonical-audit",{"priority":"A","country":"Italy","gender":"M"})
        self.assertIn("250 League Binding Audit",html)
        self.assertIn("VB_ITA_M_01",html)
        self.assertIn("reviewed_binding_available",html)
        self.assertNotIn("VB_ITA_W_01",html)
        self.assertNotIn("VB_ITA_M_02",html)
        self.assertNotIn("Synthetic test",html)

    def test_missing_schema(self):
        with sqlite3.connect(":memory:") as conn:
            self.assertEqual(audit(conn,self.registries)["state"],"schema_missing")

if __name__=="__main__":unittest.main()
