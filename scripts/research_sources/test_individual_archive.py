"""No network, API key, HTML parser or zstd library needed for the checked feeds."""
import datetime as dt
import gzip
import json
import unittest

if __package__:
    from . import individual_archive as archive
else:
    import individual_archive as archive


class HistoricalIndividualSports(unittest.TestCase):
    def test_complete_score_and_identity_orientation(self):
        self.assertEqual(archive.tennis_score('6-4 1-6 5-7','3',1),([1,2],[[6,4],[1,6],[5,7]]))
        for v in ('6-4 4-0','6-4 6-4 2-6','7-6 7-5 RET','6-4 4-6 10-8','5-5 6-1','7-4 6-3'):
            self.assertIsNone(archive.tennis_score(v,'3',0))
        self.assertIsNone(archive.tennis_score('6-3 6-2','3',1))
        raw=dict(Date='2025-12-31',Tournament='Example',Round='F',Surface='Grass',Player_1='Alpha A.',
                 Player_2='Beta B.',Winner='Beta B.',Score='6-7 4-6',Odd_1='2.5',Odd_2='1.25')
        raw['Best of']='3'
        row=archive.tennis_match(raw,'source','women')
        self.assertEqual(row['score'],[0,2])
        self.assertEqual(row['quotes'][0]['prices'],[2.5,1.25])
        self.assertEqual(row['quotes'][0]['phase'],'archiveSnapshot')
        for price in ('-1','inf','1','nan',''):
            other=archive.tennis_match({**raw,'Odd_2':price},'source','women')
            self.assertEqual(other['quotes'],[])
        self.assertIsNone(archive.tennis_match({**raw,'Winner':'Gamma'},'source','women'))

    def test_game_totals_and_dates(self):
        self.assertEqual(len(archive.tt_score('Score: 3–0 (11–9, 12–10, 11–8)')),3)
        for label in ('3–1 (11–9, 12–10, 11–8)','3–0 (11–9, 12–10, 11–10)',
                      '3–1 (11–9, 11–9, 11–9, 7–11)','3–0 (11–9, 11–9, 11–7) ret'):
            self.assertIsNone(archive.tt_score('Score: '+label))
        self.assertEqual(archive.end_day('29 April–4 May',2025),'2025-05-04')
        self.assertIsNone(archive.end_day('10–30 February',2024))

    def test_chess_verified_result_and_side(self):
        h=dict(Variant='Standard',White='Alpha',Black='Beta',WhiteFideId='112233',
               BlackFideId='884455',WhiteElo='2250',BlackElo='2440',Date='2024.12.13',
               BroadcastName='Event',GameURL='https://lichess.org/broadcast/abc/aa11bb22/ab12cd34',
               Result='1/2-1/2',ECO='C42')
        m=archive.chess_match('source',h,h['Result'])
        self.assertEqual(m['score'],[.5,.5])
        self.assertEqual(m['stats']['Elo'],[2250,2440])
        self.assertEqual(m['sideA'],'white')
        self.assertEqual(m['category'],'C42')
        self.assertIsNone(archive.chess_match('source',h,'0-1'))
        for change in ({'WhiteFideId':'884455'},{'Date':'not a date'},{'BlackElo':''},{'Variant':'From Position'}):
            self.assertIsNone(archive.chess_match('source',{**h,**change},h['Result']))

    def test_verified_archives(self):
        floors={'badminton':500,'tabletennis':1900,'boxing':130,'snooker':400,'tennis':110000,'chess':18000}
        for sport,minimum in floors.items():
            path=archive.DIST/f'extended-{sport}.json.gz'
            with gzip.open(path,'rt',encoding='utf-8') as f:
                doc=json.load(f)
            rows=doc['rows']
            self.assertEqual(doc['sport'],sport)
            self.assertGreaterEqual(len(rows),minimum)
            self.assertEqual(len(rows),len({r['id'] for r in rows}))
            self.assertEqual({s['name'] for s in doc['sources']},{r['provider'] for r in rows})
            self.assertTrue(all(s['url'].startswith('https://') and s['note'] for s in doc['sources']))
            self.assertTrue(all(r['ak']!=r['bk'] and dt.date.fromisoformat(r['date']) and r['home']=='unknown' for r in rows))
            if sport=='tennis':
                self.assertGreater(sum(bool(r['quotes']) for r in rows),105000)
                self.assertEqual({q['phase'] for r in rows for q in r['quotes']},{'archiveOpen','archiveClose','archiveSnapshot'})
                self.assertTrue(all(q['market']=='ml' and q['at'] is None and len(q['prices'])==2 and
                                    all(1<n<10000 for n in q['prices']) for r in rows for q in r['quotes']))
            else:
                self.assertFalse(any(r['quotes'] for r in rows))
            if sport=='boxing':
                self.assertTrue(all(r['outcome'] in ('w','l') and r['score'] is None and not r['round'] for r in rows))
            if sport=='badminton':
                self.assertTrue(all(r['discipline']=='doubles' and r['score'][0]==2 for r in rows))
