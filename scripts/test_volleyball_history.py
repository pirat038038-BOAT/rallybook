import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
import json
from volleyball_history import merge_history,previous_fixtures

class HistoryTests(unittest.TestCase):
    def test_completed_retained(self):
        old=[dict(id="1",status="finished"),dict(id="2",status="scheduled"),dict(id="3",status="live")]
        self.assertEqual({m["id"] for m in merge_history(old,[dict(id="4",status="scheduled")])},{"1","4"})
    def test_correction(self):
        old=[dict(id="1",status="finished",sets=[[25,20]])]
        new=[dict(id="1",status="finished",sets=[[25,21]])]
        self.assertEqual(merge_history(old,new),new)
    def test_private_fields(self):
        self.assertEqual(merge_history([], [dict(id="1",status="live",token="secret")]),[dict(id="1",status="live")])
    def test_previous_report(self):
        with TemporaryDirectory() as d:
            p=Path(d)/"report.json"
            self.assertEqual(previous_fixtures(p),[])
            m=dict(id="1",status="finished")
            p.write_text(json.dumps(dict(schema_version=1,calendar={"2026-11-30":{"indoor":[dict(matches=[m])],"beach":[]}})))
            self.assertEqual(previous_fixtures(p),[m])
    def test_unknown_schema(self):
        with TemporaryDirectory() as d:
            p=Path(d)/"report.json"
            p.write_text('{"schema_version":999}')
            with self.assertRaises(ValueError): previous_fixtures(p)
