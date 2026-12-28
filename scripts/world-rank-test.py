"""Release checks for world ranking schema, dated snapshots and source failure."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import gzip,json,runpy,time,unittest

api=runpy.run_path(str(Path(__file__).with_name('world-rank.py')))
root=api['ROOT']

class TestRankings(unittest.TestCase):
    def test_packets(self):
        with TemporaryDirectory() as d:
            public=Path(d)
            summary=api['stage'](public)
            folder=public/'center/data/world'
            self.assertEqual(summary,json.loads(gzip.decompress((folder/'index.json.gz').read_bytes())))
            for code,groups in summary.items():
                book=json.loads(gzip.decompress((folder/(code+'.json.gz')).read_bytes()))
                for key,meta in groups.items():
                    self.assertEqual(len(book[key]),meta['lists'])
                    for day,item in book[key].items():
                        self.assertEqual(day,item['date'])
                        self.assertTrue(item['source'].startswith('https://'))
                        ids=[r[1] for r in item['rows']]
                        self.assertEqual(len(set(ids)),len(ids))
                        ranks=[r[0] for r in item['rows']]
                        self.assertEqual(ranks,sorted(ranks))
            self.assertTrue({'CH-open','CH-men','CH-women','CH-boys','CH-girls','CH-juniors'} <= set(summary['CH']))
            self.assertGreaterEqual(summary['CH']['CH-open']['lists'],12)
    def test_failure_and_cooldown(self):
        state='data/world-rank/checkpoint.json'
        def read(path):
            return b'{}' if path==state else (root/path).read_bytes()
        with patch.dict(api['refresh'].__globals__,get=lambda *args: (_ for _ in ()).throw(OSError())):
            changes=api['refresh'](read)
        self.assertEqual(list(changes),[state])
        self.assertGreater(json.loads(changes[state])['next'],time.time())
        self.assertFalse(api['refresh'](changes.__getitem__))
    def test_source_precedence(self):
        raw={'key':'CH-women','date':'2026-12-01','rows':[],'mode':'official'}
        records={}
        api['insert'](records,[raw,dict(raw,mode='derived')])
        self.assertEqual(records[raw['key']][raw['date']]['mode'],'official')
if __name__=='__main__':unittest.main()
