import gzip
import json
from pathlib import Path
import tempfile
import unittest

from volleyball_daily_monitor_v4 import archive_monitor

DAY = "2026-12-12"
NOW = "2026-12-11T17:50:00Z"

class ArchiveMonitorTest(unittest.TestCase):
    def test_missing_never_falls_back_to_previous_day(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "2026-12-11.json.gz").write_bytes(b"retained")
            data = archive_monitor(folder, NOW)
            self.assertEqual((data["date"],data["archiveState"],data["matches"]), (DAY, "missing", None))

    def test_explicit_health_states_and_60_minute_boundary(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / (DAY + ".json.gz")
            def write(rows, date=DAY):
                doc = {"date":date,"matches":rows,"sport":"volleyball"}
                file.write_bytes(gzip.compress(json.dumps(doc).encode()))

            write([])
            self.assertEqual(archive_monitor(folder,NOW)["archiveState"],"empty")
            write([], date="2026-12-11")
            self.assertEqual(archive_monitor(folder,NOW)["archiveState"],"invalid")
            base = {"id":"a","date":DAY,"provider":"ESPN","status":"scheduled"}
            write([dict(base,checkedAt="2026-12-11T16:49:59Z")])
            self.assertEqual(archive_monitor(folder,NOW)["archiveState"],"stale")
            write([dict(base,checkedAt="2026-12-11T16:50:00Z"),
                   dict(base,id="b",checkedAt="2026-12-11T17:50:01Z"),
                   dict(base,id="c",checkedAt="2026-12-11T17:45:00")])
            original = file.read_bytes()
            report = archive_monitor(folder,NOW)
            self.assertEqual((report["archiveState"],report["rowsObservedWithin60Minutes"]),("fresh",1))
            self.assertEqual(file.read_bytes(),original)

if __name__ == "__main__":
    unittest.main()
