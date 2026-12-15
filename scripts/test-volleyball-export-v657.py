"""V6.57 synthetic export regression, no network or external dependencies."""
import csv
import io
import sqlite3
import unittest
import zipfile
from xml.etree import ElementTree as ET
from volleyball_source_integration_v2 import migrate
from volleyball_export_v657 import collect,csv_bytes,xlsx_bytes,NS

NOW="2026-12-15T04:00:00Z"
class ExportTest(unittest.TestCase):
    def setUp(self):
        c=self.conn=sqlite3.connect(":memory:")
        self.addCleanup(c.close)
        migrate(c)
        c.execute("INSERT INTO vb2_competitions VALUES(1,'SuperLega','Italy','M','indoor','1')")
        c.execute("INSERT INTO vb2_seasons VALUES(1,1,'2026/27')")
        c.executemany("INSERT INTO vb2_teams VALUES(?,?,'Italy','M','indoor','club')",[(1,"=unsafe"),(2,"ทีม B")])
        c.executemany("INSERT INTO vb2_matches VALUES(?,1,1,2,'2026-12-15T12:00:00Z','scheduled',NULL,NULL)",[(i,) for i in range(1,106)])
        c.commit()
        c.execute("PRAGMA query_only=ON")
    def test_full_export(self):
        before=self.conn.total_changes
        filters={"league_key":"VB_ITA_M_01","start_day":"2026-12-15","continent":"Europe"}
        r=collect(self.conn,NOW,"daily",filters)
        self.assertEqual(len(r["rows"]),105)
        self.assertEqual({v["id"] for v in r["rows"]},set(range(1,106)))
        decoded=list(csv.DictReader(io.StringIO(csv_bytes(r["rows"]).decode("utf-8-sig"))))
        self.assertEqual(len(decoded),105)
        self.assertEqual(decoded[0]["teamA"],"'=unsafe")
        self.assertEqual(decoded[0]["teamB"],"ทีม B")
        with zipfile.ZipFile(io.BytesIO(xlsx_bytes(r))) as z:
            self.assertIsNone(z.testzip())
            for name in z.namelist():ET.fromstring(z.read(name))
            root=ET.fromstring(z.read("xl/worksheets/sheet1.xml"))
            ns={"m":NS}
            self.assertEqual(len(root.findall(".//m:row",ns)),106)
            self.assertFalse(root.findall(".//m:f",ns))
            self.assertTrue(any(t.text=="=unsafe" for t in root.findall(".//m:t",ns)))
            self.assertIsNotNone(root.find("m:autoFilter",ns))
            meta=ET.fromstring(z.read("xl/worksheets/sheet2.xml"))
            self.assertTrue(any(t.text=="audit_time_utc" for t in meta.findall(".//m:t",ns)))
        self.assertEqual(self.conn.total_changes,before)
    def test_filters(self):
        self.assertEqual(len(collect(self.conn,NOW,"modules",{"league_key":"VB_ITA_M_01"})["rows"]),20)
        self.assertEqual(len(collect(self.conn,NOW,"modules",{})["rows"]),5000)
        self.assertEqual(len(collect(self.conn,NOW,"upcoming",{"league_key":"VB_ITA_M_01","days":1})["rows"]),105)
        with self.assertRaises(ValueError):collect(self.conn,NOW,"daily",{"continent":"Asia","league_key":"VB_ITA_M_01"})
        with self.assertRaises(ValueError):collect(self.conn,NOW,"daily",{"days":0})
        with self.assertRaises(ValueError):collect(self.conn,NOW,"daily",{"person_id":1})
        with self.assertRaises(ValueError):collect(self.conn,NOW,"player",{})
    def test_web(self):
        from volleyball_web_center_v3 import render,export_params
        html=render(self.conn,"/export",{"dataset":"daily","league_key":"VB_ITA_M_01"})
        self.assertIn("CSV / Excel Export",html)
        self.assertIn("/export-file",html)
        self.assertIn("Excel (.xlsx)",html)
        self.assertEqual(export_params({"dataset":"player","window":"all","person_id":"1"})[2],{"person_id":1,"window":"all"})
if __name__=="__main__":unittest.main()
