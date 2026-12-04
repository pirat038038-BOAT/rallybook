import tempfile
import unittest
from pathlib import Path
from protection_backend.store import ProtectionStore, RevisionConflict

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

    def test_private_notes_persistence_and_isolation(self):
        result=self.store.write_notes("a","journal","ทบทวนและพัก",0)
        self.assertEqual(result["revision"],1)
        self.assertEqual(ProtectionStore(self.path).read_notes("a","journal")["text"],"ทบทวนและพัก")
        self.assertEqual(self.store.read_notes("b","journal")["revision"],0)

    def test_stale_revision(self):
        self.store.write_notes("a","plans","first",0)
        with self.assertRaises(RevisionConflict):
            self.store.write_notes("a","plans","stale",0)
        self.assertEqual(self.store.read_notes("a","plans")["text"],"first")

    def test_notes_validation(self):
        for section,value,revision in [("unknown","x",0),("rules","x"*4001,0),("rules",{},0),("rules","x",True)]:
            with self.assertRaises(ValueError):
                self.store.write_notes("a",section,value,revision)

if __name__=="__main__":
    unittest.main()
