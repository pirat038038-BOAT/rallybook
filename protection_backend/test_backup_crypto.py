import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from cryptography.fernet import Fernet, InvalidToken
from protection_backend.store import ProtectionStore
from protection_backend.backup_crypto import encrypted_backup, restore_encrypted_backup

class EncryptionTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.source=self.root/"live.sqlite3"
        self.target=self.root/"backup.enc"
        self.restored=self.root/"restored.sqlite3"
        self.key=Fernet.generate_key()
        self.store=ProtectionStore(self.source)
        self.store.write_notes("test-user","journal","synthetic private example",0)

    def assert_no_temp(self):
        self.assertFalse(list(self.root.glob(".snapshot-*")))
        self.assertFalse(list(self.root.glob(".restore-*")))

    def test_roundtrip_and_snapshot_isolation(self):
        self.assertEqual(encrypted_backup(self.source,self.target,self.key),self.target)
        self.assertNotIn(b"SQLite format 3",self.target.read_bytes())
        self.assertNotIn(b"synthetic private example",self.target.read_bytes())
        self.store.write_notes("test-user","journal","new live value",1)
        self.assertEqual(restore_encrypted_backup(self.target,self.restored,self.key),self.restored)
        copy=ProtectionStore(self.restored)
        self.assertEqual(copy.read_notes("test-user","journal")["text"],"synthetic private example")
        self.assertEqual(copy.read_notes("other","journal")["text"],"")
        self.assertEqual(self.store.read_notes("test-user","journal")["text"],"new live value")
        self.assert_no_temp()

    def test_wrong_key(self):
        encrypted_backup(self.source,self.target,self.key)
        with self.assertRaises(InvalidToken):
            restore_encrypted_backup(self.target,self.restored,Fernet.generate_key())
        self.assertFalse(self.restored.exists())
        self.assert_no_temp()

    def test_modified_ciphertext(self):
        encrypted_backup(self.source,self.target,self.key)
        token=bytearray(self.target.read_bytes())
        token[40]=ord("A") if token[40]!=ord("A") else ord("B")
        self.target.write_bytes(token)
        with self.assertRaises(InvalidToken):
            restore_encrypted_backup(self.target,self.restored,self.key)
        self.assertFalse(self.restored.exists())
        self.assert_no_temp()

    def test_no_overwrite(self):
        self.target.write_bytes(b"existing")
        with self.assertRaises(FileExistsError):
            encrypted_backup(self.source,self.target,self.key)
        self.assertEqual(self.target.read_bytes(),b"existing")
        self.target.unlink()
        encrypted_backup(self.source,self.target,self.key)
        before=self.source.read_bytes()
        with self.assertRaises(FileExistsError):
            restore_encrypted_backup(self.target,self.source,self.key)
        self.assertEqual(self.source.read_bytes(),before)
        self.assert_no_temp()

    def test_invalid_key_and_same_path(self):
        with self.assertRaises(ValueError):
            encrypted_backup(self.source,self.target,b"invalid")
        with self.assertRaises(ValueError):
            encrypted_backup(self.source,self.source,self.key)
        self.assertFalse(self.target.exists())
        self.assertTrue(self.source.exists())
        self.assert_no_temp()

    def test_size_limit(self):
        with patch("protection_backend.backup_crypto.MAX_SNAPSHOT_BYTES",16):
            with self.assertRaises(ValueError):
                encrypted_backup(self.source,self.target,self.key)
        self.assertFalse(self.target.exists())
        encrypted_backup(self.source,self.target,self.key)
        with patch("protection_backend.backup_crypto.MAX_SNAPSHOT_BYTES",16):
            with self.assertRaises(ValueError):
                restore_encrypted_backup(self.target,self.restored,self.key)
        self.assertFalse(self.restored.exists())
        self.assert_no_temp()

    @unittest.skipUnless(os.name=="posix","POSIX permissions")
    def test_private_file_permissions(self):
        encrypted_backup(self.source,self.target,self.key)
        restore_encrypted_backup(self.target,self.restored,self.key)
        for p in (self.target,self.restored):
            self.assertEqual(p.stat().st_mode & 0o777,0o600)

    def test_authenticated_but_invalid_database(self):
        self.target.write_bytes(Fernet(self.key).encrypt(b"not a database"))
        import sqlite3
        with self.assertRaises(sqlite3.DatabaseError):
            restore_encrypted_backup(self.target,self.restored,self.key)
        self.assertFalse(self.restored.exists())
        self.assert_no_temp()
