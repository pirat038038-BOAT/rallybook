"""Offline checks for dated Czech ranking and European men's clubs."""
from datetime import date
from pathlib import Path
from unittest.mock import patch
import gzip
import json
import runpy
import unittest

ROOT = Path(__file__).resolve().parents[1]
h = runpy.run_path(str(ROOT/'scripts/history-tt-more.py'))
URL = 'https://storage.googleapis.com/stupaprodsguscentral/ettu-website-wordpress/2026/09/rank2026_September_ClubsMT.pdf'


class TTMore(unittest.TestCase):
    def test_points(self):
        body = 'Bodové pořadí pro Základní žebříček mužů za sezónu 2025/2026'
        body += ''.join(f'<TD Align="Right">{n}</TD><TD Align="Right"><a href="{n}.php">Surname {n}</a>' for n in range(1,101))
        body += '<TD Align="Right">100 N</TD><TD Align="Right"><a href="101.php">Supplement</a>'
        parse = h['point_order']
        with patch.dict(parse.__globals__,TODAY=date(2026,12,28)):
            self.assertIsNone(parse('MS',2025,body.encode('cp1250')))
            doc = parse('MS',2025,(body+'Verze:</b> 27.6.2026').encode('cp1250'))
            self.assertEqual((doc['date'],len(doc['rows']),doc['key']),('2026-06-27',100,'TT-CZPMS'))
            with self.assertRaises(ValueError):
                parse('WS',2025,body.encode('cp1250'))
            with self.assertRaises(ValueError):
                parse('MS',2025,(body+'Verze:</b> 29.12.2026').encode('cp1250'))

    def test_clubs(self):
        row = dict(date='2026-09-12',a='1. FC Saarbrücken-TT',b='1. FC Saarbrücken 2')
        meta = dict(country='Germany',gender='Men',league='Tischtennis Bundesliga')
        doc = dict(key='TT-ETTUClubM',mode='official',date='2026-09-11',source=URL,
                   rows=[[1,'ettu-club-GER-1','1. FC Saarbrücken TT',1875,'GER']])
        book = {doc['key']:{doc['date']:doc}}
        resolve = h['match_teams']
        result = resolve(meta,row,book)
        self.assertEqual(result[0][:2],[1,'TT-ETTUClubM'])
        self.assertIsNone(result[1])
        for other in [dict(league='Champions League'),dict(country='Poland'),dict(gender='Women')]:
            self.assertIsNone(resolve({**meta,**other},row,book))
        for other in [dict(date='2026-09-11'),dict(date='2026-10-24'),dict(start='2026-09-11T23:00:00Z')]:
            self.assertIsNone(resolve(meta,{**row,**other},book))
        doc['rows'] *= 2
        self.assertEqual(resolve(meta,row,book),[None,None])

    def test_calendar(self):
        page = '06 November 2026 <a href="'+URL+'">ETTU Clubs Ranking – Men</a>'
        parse = h['club_calendar']
        with patch.dict(parse.__globals__,TODAY=date(2026,12,28)):
            self.assertEqual(list(parse(page)),[('2026-11-06',URL)])
            for other in [page.replace('Men','Women'),page.replace('googleapis','example'),page.replace('06 November 2026','06 November 2027')]:
                self.assertEqual(list(parse(other)),[])

    def test_alias_is_id_specific(self):
        resolve = h['wtt_alias']
        self.assertEqual(resolve('Flavien COTON','ittf-144528'),'Flavien Cotton')
        self.assertEqual(resolve('Flavien COTON','ittf-1'),'')
        self.assertEqual(resolve('Other Name','ittf-144528'),'')
        self.assertEqual(len(set(h['WTT_ALIASES'].values())),len(h['WTT_ALIASES']))

    def test_setka_scope(self):
        resolve = h['setka_entry']
        row = dict(start='2026-12-07T00:25:00.000Z',a='Oleksandr V Kovalchuk',
                   b='Oleksandr Dukhovenko',score='2 - 3',winner='b',provider='Scores24')
        ids = {'setka-301':[17,'setka-301','Oleksandr Kovalchuk']}
        self.assertEqual(resolve(row,'a',ids),ids['setka-301'])
        for change in [dict(score='1 - 3'),dict(b='Other Name'),dict(start='2026-12-07T00:26:00.000Z')]:
            self.assertIsNone(resolve({**row,**change},'a',ids))
        self.assertIsNone(resolve(row,'b',ids))
        ids['setka-301'][2] = 'Changed Identity'
        self.assertIsNone(resolve(row,'a',ids))

    def test_cached_refresh(self):
        marker = h['packed']({'checked':str(h['TODAY'])})
        self.assertEqual(h['refresh'](lambda path:marker),{})

    def test_retain_on_failed_refresh(self):
        previous = {'TT-CZPMS':{'2026-06-27':{'date':'2026-06-27'}}}
        def fail(url):
            raise OSError('offline')
        func = h['refresh']
        with patch.dict(func.__globals__,get=fail):
            delta = func({h['FILE']:h['packed'](previous)}.get)
        self.assertEqual(json.loads(gzip.decompress(delta[h['FILE']])),previous)


if __name__=='__main__':
    unittest.main()
