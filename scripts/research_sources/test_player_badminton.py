"""Local checks for the CC BY-SA final records. No network or HTML parser required."""
import gzip
import json
from datetime import date
import unittest

if __package__:
    from . import player_badminton as b
else:
    import player_badminton as b


class BadmintonResults(unittest.TestCase):
    def test_scores_must_decide_the_final(self):
        self.assertEqual(b.scores('Score: 18–21, 21–0, 30–29'), [[18,21],[21,0],[30,29]])
        self.assertEqual(b.scores('Score: 21-19, 22-20'), [[21,19],[22,20]])
        for fields in ('21–20, 21–17', '21–19, 21–18, 18–21', '10–21, 13–21',
                       '22–20, 19–21', '23–21, 6–1 (retired)', 'walkover', '21–12, 31–29'):
            self.assertIsNone(b.scores('Score: '+fields))

    def test_real_calendar_only(self):
        self.assertEqual(b.closing('27–31 January 2021',2020),'2021-01-31')
        self.assertEqual(b.closing('30 Oct – 4 Nov',2018),'2018-11-04')
        self.assertIsNone(b.closing('30–31 February',2025))
        self.assertIsNone(b.closing('1–10 May',2025))
        self.assertIsNone(b.closing('1–6 May (cancelled)',2025))

    def test_asset(self):
        with gzip.open(b.TARGET) as f:
            d=json.load(f)
        self.assertEqual((d['sport'],d['schema']),('badminton',1))
        self.assertEqual(len(d['sources']),len(b.YEARS))
        for s in d['sources']:
            self.assertRegex(s['url'],r'^https://en\.wikipedia\.org/w/index\.php\?oldid=\d+$')
            self.assertIn('CC BY-SA 4.0',s['note'])
        rows=d['rows']
        self.assertEqual(len(rows),len({r['id'] for r in rows}))
        self.assertEqual(len(rows),len({(r['date'],*sorted([r['ak'],r['bk']])) for r in rows}))
        self.assertEqual({r['level']for r in rows},b.LEVELS)
        self.assertEqual({int(r['season'])for r in rows},set(b.YEARS))
        self.assertEqual({r['gender']for r in rows},{'men','women'})
        for r in rows:
            self.assertIn(date.fromisoformat(r['date']).year,[int(r['season']),int(r['season'])+1])
            self.assertEqual(r['provider'],b.PROVIDER)
            self.assertEqual((r['discipline'],r['round'],r['dateBasis']),('singles','F','eventEndLocal'))
            self.assertEqual((r['home'],r['quotes'],r['time']),('unknown',[],''))
            self.assertNotEqual(r['ak'],r['bk'])
            self.assertEqual(r['score'],[2,len(r['periods'])-2])
            self.assertEqual(b.scores('Score: '+', '.join(f'{a}–{z}'for a,z in r['periods'])),r['periods'])


if __name__=='__main__':
    unittest.main()
