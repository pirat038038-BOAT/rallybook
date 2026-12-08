import copy
import json
import runpy
import tempfile
import unittest
from pathlib import Path

module = runpy.run_path(str(Path(__file__).with_name("football-recovery-queue.py")))
reconcile = module["reconcile"]
save_atomic = module["save_atomic"]
ID = "espn-football-1"
T1 = "2026-12-08T00:00:00+00:00"
T2 = "2026-12-09T00:00:00+00:00"

def fixture(**changes):
    row = dict(id=ID, provider="ESPN", a="Alpha", b="Beta",
               competition="Test League", start="2026-12-08T12:00:00+00:00",
               date="2026-12-08", time="19:00", country="England",
               countryBasis="league", gender="men", discipline="teams", round="")
    row.update(changes)
    return row

class QueueTests(unittest.TestCase):
    def setUp(self):
        self.initial = reconcile([fixture()], {"schema": 1, "items": {}}, T1)

    def test_empty_refresh_preserves_queue(self):
        self.assertEqual(reconcile([], self.initial, T2)["items"], self.initial["items"])

    def test_repeat_preserves_first_seen(self):
        result = reconcile([fixture()], self.initial, T2)["items"][ID]
        self.assertEqual(result["firstSeen"], T1)
        self.assertEqual(result["lastSeen"], T2)
        self.assertEqual(result["observations"], 2)

    def test_complete_unique_fixture_resolves(self):
        result = reconcile([fixture(round="1")], self.initial, T2)
        self.assertEqual(result["items"], {})
        self.assertEqual(result["summary"]["resolvedThisRun"], 1)

    def test_duplicate_and_pending_do_not_resolve(self):
        for rows in ([fixture(round="1"), fixture(round="1")],
                     [fixture(a="TBD", round="1")]):
            self.assertEqual(reconcile(rows, self.initial, T2)["items"],
                             self.initial["items"])

    def test_identity_conflict_preserved_without_mutation(self):
        before = copy.deepcopy(self.initial)
        result = reconcile([fixture(b="Gamma", round="1")], self.initial, T2)
        self.assertTrue(result["items"][ID]["identityConflict"])
        self.assertEqual(self.initial, before)
        self.assertIn(ID, reconcile([fixture(round="1")], result, T2)["items"])

    def test_atomic_roundtrip(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "queue.json"
            save_atomic(path, self.initial)
            self.assertEqual(json.loads(path.read_text()), self.initial)
            save_atomic(path, reconcile([], self.initial, T2))
            self.assertEqual(list(Path(directory).iterdir()), [path])

    def test_partial_cached_or_stale_board_cannot_resolve_gap(self):
        from datetime import datetime
        select=module["verified_observations"]
        row=fixture(round="1",checkedAt="2026-12-09T00:00:00+00:00")
        report={"provider":"ESPN","date":row["date"],"status":"ok"}
        now=datetime.fromisoformat(T2)
        self.assertEqual(select([row],[report],now),[row])
        for reports in ([],[{**report,"status":"partial"}],
                        [{**report,"retainedObservation":True}],
                        [{**report,"status":"failed"}],
                        [report,{**report,"status":"deferred"}]):
            accepted=select([row],reports,now)
            self.assertEqual(accepted,[])
            self.assertEqual(reconcile(accepted,self.initial,T2)["items"],self.initial["items"])
        self.assertEqual(select([{**row,"checkedAt":T1}],[report],now),[])

if __name__ == "__main__":
    unittest.main()
