"""Offline coverage tests for the Sports Center release."""
from datetime import datetime,timezone
import gzip,json,runpy,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parent
series=runpy.run_path(str(ROOT/'stage-series.py'))
desk=runpy.run_path(str(ROOT/'stage-desk.py'))

class Desk(unittest.TestCase):
    def test_alias(self):
        original=dict(id='G0416/2026/96',date='2026-12-09',a='Man United',b='RB Leipzig',
                      start='2026-12-08T20:00:00.000Z',status='completed',score='1 - 1')
        replica=dict(original,id='XFBD5B6B68D1/2026/7b3c0a85a63f',a='Manchester United',b='Leipzig')
        def merge(*other):
            return series['consolidate']('FB',[original,*other],series['meeting']['_CLUBS'])
        for case in (dict(start='2026-12-08T20:01:00Z'),dict(a='Manchester City'),
                     dict(score='1 - 2'),dict(prices=[1.2,2.3]),dict(status='scheduled')):
            self.assertEqual(merge(dict(replica,**case)),{})
        self.assertEqual(merge(replica,replica),{})
        self.assertEqual(merge(replica),{replica['id']:original['id']})
        self.assertEqual(original['also'][0]['id'],replica['id'])

    def test_day_readback(self):
        with tempfile.TemporaryDirectory() as path:
            folder=Path(path)
            rows=[{'date':'2026-12-28','code':c,'id':str(n),'padding':'x'*1000}
                  for c in series['CODES'] for n in range(180)]
            index=desk['slices'](folder,rows)
            for c in series['CODES']:
                found=[]
                for name in index['2026-12-28'][c]:
                    with gzip.open(folder/(name+'.json.gz')) as f:
                        found.extend(r['id'] for r in json.load(f)['rows'] if r['code']==c)
                self.assertEqual(found,[str(i) for i in range(180)])

if __name__=='__main__':unittest.main()
