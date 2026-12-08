import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from volleybox_database_v2 import initialize
from volleyball_backup_v3 import create_backup, verify_backup, restore_copy

class BackupTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.db=self.root/"live.sqlite"
        self.conn=sqlite3.connect(self.db)
        self.addCleanup(self.conn.close)
        initialize(self.conn)
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("INSERT INTO vb2_teams VALUES(1,'A','TH','W','indoor','club')")
        self.conn.commit()
    def test_backup_wal_and_restore(self):
        m=create_backup(self.db,self.root/"backups")
        self.assertEqual(verify_backup(m)["counts"]["vb2_teams"],1)
        self.conn.execute("INSERT INTO vb2_teams VALUES(2,'B','JP','W','indoor','club')")
        self.conn.commit()
        restored=restore_copy(m,self.root/"restored.sqlite")
        with sqlite3.connect(restored) as c:
            self.assertEqual(c.execute("SELECT count(*) FROM vb2_teams").fetchone()[0],1)
        self.assertEqual(self.conn.execute("SELECT count(*) FROM vb2_teams").fetchone()[0],2)
        with self.assertRaises(FileExistsError):
            restore_copy(m,self.db)
        self.assertNotEqual(m,create_backup(self.db,self.root/"backups"))
    def test_corruption_and_manifest(self):
        m=create_backup(self.db,self.root/"backups")
        p=m.with_suffix(".sqlite")
        with p.open("ab") as f:
            f.write(b"bad")
        with self.assertRaises(ValueError):
            verify_backup(m)
        with self.assertRaises(ValueError):
            restore_copy(m,self.root/"restored.sqlite")
        self.assertFalse((self.root/"restored.sqlite").exists())
        d=json.loads(m.read_text())
        d["file"]="../live.sqlite"
        m.write_text(json.dumps(d))
        with self.assertRaises(ValueError):
            verify_backup(m)
    def test_wrong_database(self):
        wrong=self.root/"wrong.sqlite"
        with sqlite3.connect(wrong) as c:
            c.execute("CREATE TABLE unrelated(x)")
        with self.assertRaises(ValueError):
            create_backup(wrong,self.root/"badbackups")
        self.assertEqual(list((self.root/"badbackups").iterdir()),[])
if __name__=="__main__":
    unittest.main()
