"""Offline regression tests for closed domestic editions and unknown identities."""
import datetime as dt
import json
from pathlib import Path
import runpy
import unittest

BR = runpy.run_path(str(Path(__file__).with_name('football-week-brazil.py')))
NOW = dt.datetime(2026,12,28,12,tzinfo=BR['TZ'])
CHECKED = NOW.isoformat()
PB = BR['source']('PB',2026)
PRIOR = BR['source']('PB',2025)
RN = BR['source']('RN',2026)


def friendly(a='Botafogo PB',b='Campinense PB',**changes):
    base = dict(a=a,b=b,aId=BR['ESPN'][a][0],bId=BR['ESPN'][b][0],date='2026-12-31',
                competition='Club Friendly',country='Brazil',provider='ESPN',gender='')
    return dict(base,**changes)


def wiki(url,heading,content):
    return (f'<link rel="canonical" href="{url}">'
            f'<link rel="license" href="{BR["LICENSE"]}deed.pt">'
            f'<h2 id="{heading}">Stage</h2>{content}').encode()


def table(header,rows):
    fields = ''.join(f'<th>{column}</th>' for column in header)
    body = ''.join('<tr>'+''.join(f'<td>{c}</td>' for c in row)+'</tr>' for row in rows)
    return f'<table><tr>{fields}</tr>{body}</table>'


def link(club):
    key = (BR['ESPN']|BR['MA'])[club][1]
    name = BR['WIKI_NAMES'].get(club,club)
    return f'<a href="/wiki/{key}">{name}</a>'


def pb(url):
    names = [link(c) for c in ('Campinense PB','Treze','Botafogo PB')]
    names += [f'<a href="/wiki/Other_{i}">Other {i}</a>' for i in range(7)]
    rows = [[i,club,9,9,0,9,0,0,0,0] for i,club in enumerate(names,1)]
    return wiki(url,'Primeira_fase',table(BR['PT_COLS'],rows))


def rn():
    title = 'Rio Grande do Norte 2026'
    names = ['ABC','Santa Cruz']+[f'Other {i}' for i in range(6)]
    standings = '\n'.join(f'{i}.{club}   7  0  7  0  0-  0  7' for i,club in enumerate(names,1))
    return (f'<title>{title}</title><h2>{title}</h2><pre>\nParticipants\n'
            'ABC - ABC Futebol Clube (Natal)\nSanta Cruz - Santa Cruz Futebol Clube (Natal)\n'
            'First Stage - Stage Grupo\nRound 1\nStandings\n\n'
            f'{standings}\n\nSecond Stage\nStandings\n\n1.Santa Cruz   2  2  0  0  8-  0  6\n'
            '</pre><h2>About this document</h2>\nLast updated: May 17 2026\n'
            'Author: Gerson R. Magalhães | foothistory.com | futebolnacional.com.br').encode()


class BrazilTests(unittest.TestCase):
    def test_fixture_and_club_gate(self):
        self.assertEqual(BR['jobs'](friendly(),NOW),{PB:False,PRIOR:True})
        for wrong in [dict(gender='women'),dict(provider='MoviOdds'),dict(aId='123'),
                      dict(bId=None),dict(country='Portugal'),dict(competition='Brazil Mineiro'),
                      dict(date='2026-12-99'),dict(date='2027-03-01'),dict(sport='futsal')]:
            self.assertEqual(BR['jobs'](friendly(**wrong),NOW),{})
        opening = friendly('North EC','URT',competition='Brazil Mineiro',date='2027-01-04')
        self.assertEqual(BR['jobs'](opening,NOW),
                         {BR['source']('MG',2026):False,BR['source']('MG2',2025):True})
        self.assertEqual(BR['jobs'](opening,NOW+dt.timedelta(days=60)),{})

    def test_same_source_different_clubs_and_ambiguous_opponent(self):
        tables = {url:BR['parse'](pb(url),url,CHECKED,NOW) for url in (PB,PRIOR)}
        result = BR['lookup'](friendly(),json.loads(json.dumps(tables)),NOW)
        self.assertEqual([x['rank'] for x in result['standings']],[3,1])
        self.assertEqual([x['draws'] for x in result['standings']],[9,9])
        self.assertTrue(all(x['seasonYear']==2025 for x in result['previous']))
        partial = BR['lookup'](friendly('Treze','Palmeira'),tables,NOW)
        self.assertEqual(partial['standings'][0]['teamId'],'Treze_Futebol_Clube')
        self.assertIsNone(partial['standings'][1])
        self.assertIsNone(partial['previous'][1])
        self.assertIsNone(BR['lookup'](friendly(),{PB:tables[PRIOR]},NOW))
        next_day = BR['lookup'](friendly(),tables,NOW+dt.timedelta(days=1))
        self.assertEqual(next_day['standings'],[None,None])
        self.assertTrue(all(next_day['previous']))

    def test_incomplete_or_swapped_table(self):
        raw = pb(PB)
        for phrase,replacement in [(PB,PRIOR),('Primeira_fase','Fase_final'),('license','other'),
                ('Treze_Futebol_Clube','Treze_(youth)'),('>Treze<','>Treze U20<'),
                ('>2<','>3<'),('>9<','>8<'),('Other_1','Other_0'),('>0<','>1<')]:
            with self.subTest(phrase=phrase), self.assertRaises(ValueError):
                BR['parse'](raw.replace(phrase.encode(),replacement.encode(),1),PB,CHECKED,NOW)
        for bad in ('',NOW.replace(tzinfo=None).isoformat(),(NOW+dt.timedelta(seconds=1)).isoformat(),
                    (NOW-dt.timedelta(days=1)).isoformat()):
            with self.assertRaises(ValueError):
                BR['parse'](raw,PB,bad,NOW)
        for broken in (b'',b'<!-- -->',b'<html>'):
            with self.assertRaises(ValueError):
                BR['parse'](broken,PB,CHECKED,NOW)

    def test_archive_club_city_and_separate_leagues(self):
        pages = {RN:BR['parse'](rn(),RN,CHECKED,NOW),PB:BR['parse'](pb(PB),PB,CHECKED,NOW)}
        result = BR['lookup'](friendly('Botafogo PB','Santa Cruz de Natal'),pages,NOW)
        home,away = result['standings']
        self.assertEqual(home['league'],'Campeonato Paraibano')
        self.assertEqual(away['league'],'Campeonato Potiguar')
        self.assertEqual((away['teamId'],away['rank'],away['played']),
                         ('Santa_Cruz_Futebol_Clube_(Natal)',2,7))
        self.assertEqual(result['previous'],[None,None])
        for old,new in [(b'Natal',b'Recife'),(b'First Stage',b'Second Stage'),
                        (b'  7  0',b'  8  0'),(b'May 17',b'Dec 30'),(b'Gerson',b'Guest')]:
            with self.assertRaises(ValueError):
                BR['parse'](rn().replace(old,new),RN,CHECKED,NOW)

    def test_namesakes_in_same_group_and_wrong_group(self):
        url = BR['source']('D',2025)
        clubs = ['<a href="/wiki/Santa_Cruz_Futebol_Clube">Santa Cruz</a>',
                 link('Santa Cruz de Natal')]
        clubs += [f'<a href="/wiki/Other_{i}">Other {i}</a>' for i in range(6)]
        rows = [[i,club,14,0,14,0,0,0,0,14] for i,club in enumerate(clubs,1)]
        body = '<h3 id="Group_A3">Group A3</h3>'+table(BR['EN_COLS'],rows)
        page = wiki(url,'Group_stage',body).replace(b'deed.pt',b'deed.en')
        parsed = BR['parse'](page,url,CHECKED,NOW)
        self.assertEqual(list(parsed['teams']),['Santa_Cruz_Futebol_Clube_(Natal)'])
        selected = next(iter(parsed['teams'].values()))
        self.assertEqual(selected['rank'],2)
        self.assertIn('A3',selected['scope'])
        for old,new in [(b'Group_A3',b'Group_A2'),(b'_(Natal)',b''),
                        (b'Group_stage',b'Finals'),(b'Pld',b'Pts')]:
            with self.assertRaises(ValueError):
                BR['parse'](page.replace(old,new),url,CHECKED,NOW)

    def test_only_previous_position_when_final_has_unlinked_club(self):
        url = BR['source']('SC',2025)
        names = [f'<a href="/wiki/Other_{i}">Other {i}</a>' for i in range(11)]
        names.insert(2,link('HERCÍLIO LUZ'))
        first = [[i,name,11,11,0,11,0,0,0,0] for i,name in enumerate(names,1)]
        final = [f'Other {i}' for i in range(11)]
        final.insert(5,'Hercílio Luz')
        content = (table(BR['PT_COLS'],first)+'<h2 id="Fase_final">Final</h2>'
                   +table(['Pos','Time'],list(enumerate(final,1))))
        page = wiki(url,'Primeira_fase',content)
        parsed = BR['parse'](page,url,CHECKED,NOW)
        selected = parsed['teams']['Hercílio_Luz_Futebol_Clube']
        self.assertEqual(selected['rank'],6)
        self.assertNotIn('played',selected)
        with self.assertRaises(ValueError):
            BR['parse'](page.replace(b'_Luz_',b'_Luz_B_'),url,CHECKED,NOW)

    def test_previous_only_uses_explicit_prior_column(self):
        url = BR['source']('MA',2025)
        row = dict(a='IAPE',b='Araioses MA',date='2026-12-28',competition='Brazil Matches',provider='MoviOdds')
        self.assertEqual(BR['jobs'](row,NOW),{url:True,BR['source']('MA',2026):False,
                                            BR['source']('MA2',2026):False})
        ranks = [('IAPE','4°'),('Maranhao','Campeão'),('Sampaio Corrêa','3º')]
        rows = [['',link(name),pos] for name,pos in ranks]
        rows.extend(['',f'<a href="/wiki/Club_{i}">Club {i}</a>','-'] for i in range(5))
        page = wiki(url,'Participantes',table(['Escudo','Equipe','Colocação em 2025'],rows))
        data = BR['parse'](page,url,CHECKED,NOW)
        result = BR['lookup'](row,{url:data},NOW)
        self.assertEqual(result['standings'],[None,None])
        self.assertEqual(result['previous'][0]['rank'],4)
        self.assertNotIn('wins',result['previous'][0])
        self.assertIsNone(result['previous'][1])
        with self.assertRaises(ValueError):
            BR['parse'](page.replace(b'em 2025',b'em 2024'),url,CHECKED,NOW)


if __name__=='__main__':
    unittest.main()
