import unittest
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import json
from volleyball_report import build_report, publish
from volleyball_freshness import freshness
from volleyball_catalog import competition_catalog

class ReportTests(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,12,1,0,0,tzinfo=timezone.utc)
        self.fixture=dict(id="1",source="demo",league_id="L",league_name="Test League",country="TH",home_id="A",away_id="B",start_at="2026-12-01T03:00:00Z",updated_at="2026-11-30T23:30:00Z",status="scheduled")
    def test_report(self):
        r=build_report([self.fixture],[],self.now)
        self.assertEqual(r["daily"]["indoor"][0]["match_count"],1)
        self.assertEqual(r["freshness"]["fresh"],1)
        self.assertEqual(r["coverage"]["coverage_pct"],0)
        self.assertEqual(len(r["teams"]),2)
    def test_atomic_failure(self):
        with TemporaryDirectory() as d:
            p=Path(d)/"report.json"
            publish({"ok":True},p)
            with self.assertRaises(ValueError): publish({"bad":float("nan")},p)
            self.assertEqual(json.loads(p.read_text()),{"ok":True})
            self.assertEqual(len(list(Path(d).iterdir())),1)
    def test_freshness(self):
        rows=[dict(id="old",updated_at="2026-11-30T22:00:00Z"),dict(id="missing"),dict(id="invalid",updated_at="bad"),dict(id="future",updated_at="2026-12-02T00:00:00Z")]
        r=freshness(rows,self.now)
        self.assertEqual(r["stale_ids"],["old"])
        self.assertEqual(r["missing_ids"],["missing"])
        self.assertEqual(r["invalid_ids"],["invalid","future"])
    def test_catalog(self):
        rows=competition_catalog([self.fixture,self.fixture,dict(self.fixture,source="other")])
        self.assertEqual(len(rows),2)
        self.assertTrue(all(r["matches"]==1 for r in rows))
