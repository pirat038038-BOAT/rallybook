import tempfile
import unittest
from pathlib import Path
from cryptography.fernet import Fernet, InvalidToken
from protection_backend.store import ProtectionStore
from protection_backend.backup_keyring import BackupKeyring

class KeyringTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.source=self.root/"live.sqlite3"
        self.store=ProtectionStore(self.source)
        self.keys={"old":Fernet.generate_key(),"new":Fernet.generate_key()}
        self.ring=BackupKeyring(self.keys,"old")

    def test_rotation_retains_historical_restore(self):
        self.store.write_notes("example","journal","first",0)
        old,key_id=self.ring.create(self.source,self.root/"old.enc")
        self.assertEqual(key_id,"old")
        rotated=self.ring.with_active("new")
        self.assertEqual(self.ring.active_id,"old")
        self.assertEqual(rotated.active_id,"new")
        self.store.write_notes("example","journal","second",1)
        new,key_id=rotated.create(self.source,self.root/"new.enc")
        self.assertEqual(key_id,"new")
        for path,key,expected in ((old,"old","first"),(new,"new","second")):
            dest=self.root/(key+".sqlite3")
            rotated.restore(path,dest,key)
            self.assertEqual(ProtectionStore(dest).read_notes("example","journal")["text"],expected)

    def test_wrong_and_unknown_key(self):
        path,_=self.ring.create(self.source,self.root/"old.enc")
        dest=self.root/"restore.sqlite3"
        with self.assertRaises(InvalidToken):
            self.ring.restore(path,dest,"new")
        with self.assertRaises(ValueError):
            self.ring.restore(path,dest,"missing")
        with self.assertRaises(ValueError):
            self.ring.with_active("missing")
        self.assertFalse(dest.exists())

    def test_configuration_validation(self):
        key=self.keys["old"]
        for keys,active in (({},"old"),({"bad id":key},"bad id"),({"old":key},"missing"),({"old":"not bytes"},"old"),({"old":b"invalid"},"old"),({"old":key,"new":key},"old"),({str(i):key for i in range(33)},"0")):
            with self.subTest(active=active):
                with self.assertRaises(ValueError):
                    BackupKeyring(keys,active)

    def test_caller_mapping_is_copied(self):
        self.keys.clear()
        path,key=self.ring.create(self.source,self.root/"copy.enc")
        self.assertEqual(key,"old")
        self.assertTrue(path.exists())
