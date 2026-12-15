"""Regression for hourly stale guards and report-only snapshot refresh."""
import unittest
from copy import deepcopy
from volleyball_hourly_snapshot_v662 import assess,age,stamp,ROOT,run
NOW="2026-12-15T04:00:00Z"
DAY="2026-12-15"
class HourlySnapshotTest(unittest.TestCase):
    def setUp(self):
        self.index={"sports":{"volleyball":{"dates":{DAY:{"matches":28,"checkedAt":"2026-12-15T10:34:00+07:00","connectionStatus":"partial"}}}}}
        self.report={"generatedAt":"2026-12-15T03:39:20Z","sourceGeneratedAt":"2026-12-15T03:39:18Z","days":{DAY:{"matches":28,"additionalFieldsTo90":251,"columns":{"freshPrice":{"available":1,"applicable":22,"coveragePct":4.55,"additionalNeeded":19}}}}}
        self.embedded={"reportGeneratedAt":"2026-12-15T03:20:00Z"}
    def test_ready(self):
        old=deepcopy((self.index,self.report,self.embedded))
        h=assess(*old,NOW)
        self.assertTrue(h["canRefreshSnapshot"])
        self.assertFalse(h["providerFetchPerformed"])
        self.assertEqual(h["storedColumnCounts"]["freshPrice"]["available"],1)
        self.assertEqual(h["board"]["ageMinutes"],26)
        self.assertEqual(old,(self.index,self.report,self.embedded))
    def test_stale(self):
        h=assess(self.index,self.report,self.embedded,"2026-12-15T06:00:00Z")
        self.assertFalse(h["canRefreshSnapshot"])
        self.assertIn("upstream_stale_or_missing",h["blockers"])
        self.assertEqual(h["coverageReport"]["state"],"stale")
    def test_guards(self):
        for key,val,block in (("matches",29,"board_report_count_mismatch"),("checkedAt","2026-12-15T04:10:00Z","upstream_stale_or_missing"),("checkedAt","2026-12-15T03:45:00Z","report_source_order_unverified"),("connectionStatus","failed","board_connection_unverified")):
            i=deepcopy(self.index);i["sports"]["volleyball"]["dates"][DAY][key]=val
            self.assertIn(block,assess(i,self.report,self.embedded,NOW)["blockers"])
        self.assertIn("snapshot_newer_than_report",assess(self.index,self.report,{"reportGeneratedAt":"2026-12-15T03:50:00Z"},NOW)["blockers"])
        self.assertEqual(age("2026-12-15T03:00:00Z",stamp(NOW))["state"],"within_hour")
        self.assertEqual(age("2026-12-15T03:00:00",stamp(NOW))["state"],"missing_or_invalid")
        self.assertIn("today_report_missing",assess(self.index,self.report,self.embedded,"2026-12-15T17:00:00Z")["blockers"])
    def test_real_dry_run(self):
        p=ROOT/"dist/volleyball-league-center.html"
        before=p.read_bytes()
        h=run(ROOT,NOW)
        self.assertFalse(h["snapshotApplied"])
        self.assertEqual(p.read_bytes(),before)
if __name__=="__main__":unittest.main()
