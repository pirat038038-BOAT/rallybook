import tempfile
import unittest
from pathlib import Path
from schedule_store import ScheduleStore, ConflictError

def payload():
    return {"version": 14, **{k: [] for k in (
        "tasks", "columns", "history", "templates", "audit", "scenarios",
        "goals", "goalHistory", "notifications")}, "notifySettings": {}}

class ScheduleStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "schedule.sqlite"
        self.store = ScheduleStore(self.path)

    def test_isolation(self):
        a = payload()
        a["tasks"] = [{"id": "t1", "title": "แผนส่วนตัว"}]
        self.assertEqual(self.store.save("owner-a", a, 0), 1)
        self.assertIsNone(self.store.load("owner-b")["payload"])
        self.store.save("owner-b", payload(), 0)
        self.assertEqual(self.store.load("owner-a")["payload"], a)

    def test_conflict_and_restart(self):
        self.store.save("owner-a", payload(), 0)
        with self.assertRaises(ConflictError):
            self.store.save("owner-a", payload(), 0)
        self.assertEqual(ScheduleStore(self.path).load("owner-a")["revision"], 1)
        self.assertEqual(self.store.save("owner-a", payload(), 1), 2)

    def test_bad_data_no_write(self):
        a = payload()
        a["tasks"] = [{"id": "duplicate"}, {"id": "duplicate"}]
        with self.assertRaises(ValueError):
            self.store.save("owner-a", a, 0)
        self.assertEqual(self.store.load("owner-a")["revision"], 0)
        with self.assertRaises(ValueError):
            self.store.save("", payload(), 0)

if __name__ == "__main__":
    unittest.main()
