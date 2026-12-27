"""Offline coverage and timestamp checks for Sports Center releases."""
import gzip,json,runpy,unittest
from pathlib import Path
from datetime import date
BASE=Path(__file__).resolve().parent
D=BASE.parent/'data/season-gaps'
A=runpy.run_path(str(BASE/'archive-markets.py'))
def raw(name):
    with gzip.open(D/(name+'.json.gz')) as f:return json.load(f)

class ArchiveTests(unittest.TestCase):
    def test_calendar(self):
        refs=json.loads((D/'register.json').read_text())
        added=set()
        for sport in ('FB','BB','VB'):
            prior=json.loads((D/(sport+'.json')).read_text())
            for r in raw('new-'+sport):
                self.assertNotIn(r['ref'],prior)
                self.assertEqual(refs[r['ref']]['code'],sport)
                self.assertTrue(r['source'].startswith('https://'))
                if r.get('start'):
                    self.assertEqual(A['instant'](r['start']).astimezone(A['TH']).date(),date.fromisoformat(r['date']))
                added.add(r['ref'])
            for r in raw('tables-'+sport):
                self.assertNotIn(r['ref'],prior)
                self.assertTrue(all(len(t)==10 and t[1] for g in r['groups'] for t in g['rows']))
                added.add(r['ref'])
        self.assertGreaterEqual(len(added),114)

    def test_clock(self):
        row=['1','BB-WNBA','2025','2025-01-31','2025-01-31T15:00:00Z',None]
        for opening,closing in [('2025-01-30T00:00:00Z','2025-01-31T15:30:00Z'),
                                ('2025-01-31T12:00:00Z','2025-01-30T12:00:00Z')]:
            A['boundary'](row,'test',[1.6,2.4],[1.7,2.3],opening,closing)
            self.assertIsNone(row[-1])
        A['boundary'](row,'test',[1.6,2.4],[1.7,2.3],'2025-01-30T00:00:00Z',last='2025-01-31T14:30:00Z')
        self.assertIsNone(row[-1][4])
        self.assertTrue(row[-1][5])

    def test_archives(self):
        for name in A['SOURCES']:
            if name=='mma':continue
            for r in raw('market-'+name):
                if not r[-1]:continue
                book,op,cl,start,end,last=r[-1]
                self.assertFalse(last and end)
                if name=='fb':self.assertTrue(start and not end and last)
                if start and end:self.assertLessEqual(A['instant'](start),A['instant'](end))
                if r[4] and (last or end):
                    self.assertLessEqual(A['instant'](last or end),A['instant'](r[4]))
                if op:self.assertEqual(len(op),len(cl))

if __name__=='__main__':unittest.main()
