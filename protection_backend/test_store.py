import tempfile
import unittest
from pathlib import Path
from protection_backend.store import ProtectionStore

class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)/"private.sqlite3"
        self.store = ProtectionStore(self.path)

    def test_critical_unknown_stops(self):
        result = self.store.assess("a",["unknown"]+["no"]*5,0)
        self.assertEqual(result["status"],"stop")
        self.assertGreaterEqual(result["remaining_seconds"],86398)

    def test_low_assessment_does_not_shorten_pause(self):
        end = self.store.pause("a")
        result = self.store.assess("a",["no"]*6,0)
        self.assertEqual(result["until_epoch"],end)

    def test_extend_and_reopen(self):
        end = self.store.pause("a")
        later = self.store.pause("a",24,True)
        self.assertGreaterEqual(later,end+86400)
        self.assertEqual(ProtectionStore(self.path).status("a")["until_epoch"],later)

    def test_identity_isolation(self):
        self.store.assess("a",["no"]*6,8)
        self.assertEqual(self.store.history("b"),[])
        self.assertEqual(self.store.status("b")["remaining_seconds"],0)
        self.assertEqual(len(self.store.history("a")),1)

    def test_invalid_assessment(self):
        for answers,urge in [(["no"]*5,0),(["no"]*6,True),(["no"]*6,11),(["bad"]*6,0)]:
            with self.assertRaises(ValueError):
                self.store.assess("a",answers,urge)
        self.assertEqual(self.store.history("a"),[])

    def test_pause_not_shortened(self):
        end=self.store.pause("a",24)
        self.assertEqual(self.store.pause("a",1),end)

if __name__=="__main__":
    unittest.main()
