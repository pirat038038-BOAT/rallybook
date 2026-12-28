"""Offline regression check for season storage and H2H indexes."""
import contextlib
import gzip
import io
import json
import runpy
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

class SeasonPackets(unittest.TestCase):
    def test_no_overwrite(self):
        stage = runpy.run_path(str(Path(__file__).with_name("stage-seasons.py")))
        sport = stage["sport"]
        env = sport.__globals__
        now = datetime(2026, 12, 28, tzinfo=timezone.utc)
        def synthetic(i):
            return dict(id=f'test-{i:05d}', date='2026-12-01', league='Test', country='Poland',
                        competitionId='TEST', seasonId='2026', season='2026', basis='catalog',
                        kind='League', gender='Unknown', a='Team A', b='Team B',
                        status='completed', winner='a', score='3 - 0')
        def read(path):
            with gzip.open(path) as source:
                return json.load(source)
        def recover(*args):
            return [], dict(added=0, quotes=0, expanded={})
        original = runpy.run_path
        def local_script(path):
            if Path(path).name == "archive-others.py":
                return {"supplement": lambda *args: 0}
            return original(path)
        with patch.object(runpy,"run_path",local_script), patch.dict(env, registry=lambda *args: ([],0)), \
             patch.dict(env['backfill'], apply=recover), \
             patch.dict(env['archives'], process=lambda *args: {}), \
             patch.dict(env['standings'], prepare=lambda *args:lambda *args: None):
            for n in [6499, 6500, 6501, 6796, 7000, 7001, 13001]:
                with self.subTest(n=n), tempfile.TemporaryDirectory() as tmp:
                    root=Path(tmp)
                    with contextlib.redirect_stdout(io.StringIO()):
                        catalog,*_=sport(root,'TT',(synthetic(i) for i in range(n)),now,root)
                    edition=catalog[0]
                    parts=edition['parts']
                    self.assertEqual(len(parts),len(set(parts)))
                    blocks=[read(root/(part+'.json.gz'))[edition['id']] for part in parts]
                    actual=[r['id'] for chunk in blocks for r in chunk]
                    self.assertEqual(actual,[synthetic(i)['id'] for i in range(n)])
                    index=read(root/'meet-TT.json.gz')
                    self.assertEqual(len(index['events']['2026-12-01']),n)
                    for a,b,ed,pos,result,venue in index['events']['2026-12-01']:
                        packet, offset=divmod(pos,index['block'])
                        self.assertEqual(blocks[packet][offset]['id'],actual[pos])

if __name__=='__main__':
    unittest.main()
