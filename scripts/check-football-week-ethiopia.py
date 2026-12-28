"""Offline tests for prior positions from a different division in Ethiopia."""
import datetime as dt
from pathlib import Path
import runpy
import unittest

E = runpy.run_path(str(Path(__file__).with_name('football-week-ethiopia.py')))
NOW = dt.datetime(2026,12,28,12,tzinfo=E['TZ'])
MEN,WOMEN = E['MEN'],E['WOMEN']
HALABA = dict(country='Ethiopia',date='2026-12-28',competition='Ethiopia. Premier League',
              provider='Betapilive',a='Ethiopian Insurance',b='Halaba Ketema',
              aId='68a77e2f9930a40b3c771a27',bId='6abfc5c47762417de871128a')
ADDIS = dict(country='Ethiopia',date='2026-12-28',competition='Ethiopia Higher League Women',
             provider='MoviOdds',gender='women',a='Addis Ababa Ketema (W)',b='Lemi Kura (W)')


def page(url):
    tid,heading,size,target,slug,name = E['TABLES'][url]
    games = 2*(size-1)
    fields = ''.join(f'<div>{col}</div>' for col in '# Club P W D L GF GA GD Pt'.split())
    for rank in range(1,size+1):
        club,ident,label = ('team-'+str(rank),str(rank),f'Other {rank}'+(' [W]' if url==WOMEN else ''))
        if rank==4:
            club,ident,label = slug,target,name
        link = f'<a href="https://soccer.et/club/{club}/">{label}</a>'
        played = f'<a data-club="{ident}" data-standing="{tid}">{games}</a>'
        values = [rank,link,played,0,games,0,0,0,0,games]
        for field,value in zip(E['COLUMNS'],values):
            fields += f'<div class="standing-table__{field} club-{ident} place-{rank}">{value}</div>'
    return (f'<link rel="canonical" href="{url}"><h1>{heading}</h1>'
            f'<div class="standing-{tid}"><div class="standing-table">{fields}</div></div>').encode()


def parse(url,raw=None):
    return E['parse'](page(url) if raw is None else raw,url,NOW.isoformat(),NOW)


class PriorDivisionTests(unittest.TestCase):
    def test_position_only_with_team_side_and_league(self):
        pages = {url:parse(url) for url in (WOMEN,MEN)}
        for fixture,url,side in [(ADDIS,WOMEN,0),(HALABA,MEN,1)]:
            self.assertEqual(E['jobs'](fixture,NOW),{url:True})
            data = E['lookup'](fixture,pages,NOW)
            self.assertEqual(data['standings'],[None,None])
            self.assertIsNone(data['previous'][1-side])
            item = data['previous'][side]
            self.assertEqual(item['rank'],4)
            self.assertEqual(item['seasonYear'],2025)
            self.assertNotIn('wins',item)
            self.assertEqual(item['source'],url)
            self.assertIn('B' if url==MEN else 'หญิง',item['scope'])

    def test_wrong_division_or_identity(self):
        for row in [dict(HALABA,bId='wrong'),dict(ADDIS,gender='men'),dict(ADDIS,aId='1'),
                    dict(HALABA,gender='women'),dict(ADDIS,country='Eritrea'),
                    dict(HALABA,competition='Ethiopia Higher League Women')]:
            self.assertFalse(E['jobs'](row,NOW))
        self.assertIsNone(E['lookup'](HALABA,{MEN:parse(WOMEN)},NOW))
        self.assertIsNone(E['lookup'](HALABA,{MEN:parse(MEN)},NOW+dt.timedelta(days=7)))

    def test_source_shape_full_season_and_gender(self):
        for url,old,new in [(MEN,'Group B','Group A'),(MEN,'club-924','club-999'),
                (MEN,'>20<','>19<'),(MEN,'>0<','>2<'),(MEN,'place-4','place-8'),
                (WOMEN,'Ketema [W]','Ketema'),(WOMEN,'addis-ababa-ketema/','addis-ababa-ketema-2/'),
                (WOMEN,'data-standing="101244"','data-standing="1"'),(WOMEN,'2025/26','2024/25')]:
            with self.subTest(old=old), self.assertRaises(ValueError):
                parse(url,page(url).replace(old.encode(),new.encode(),1))


if __name__=='__main__':
    unittest.main()
