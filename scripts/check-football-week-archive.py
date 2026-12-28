"""Offline archive checks with synthetic, balanced tables and explicit stage markers."""
import html
from pathlib import Path
import runpy
import unittest

A = runpy.run_path(str(Path(__file__).with_name('football-week-archive.py')))
archive = A['archive_table']


def rows(size, played, promoted=(), names=None):
    names = names or {}
    return 'Final Table:\n\n' + '\n'.join(
        f"{i}.{names.get(i, 'Club '+str(i))}  {played} 0 {played} 0 0- 0 {played}" +
        ('  Promoted' if i in promoted else '') for i in range(1, size+1))


def section(anchor, heading, body):
    return f'<h4><a name="{anchor}">{heading}</a></h4>\n<pre>\n{body}\n</pre>'


def page(key, text=None, extra=''):
    country, anchor, heading, size, played = A['LEAGUES'][key]
    title = country+' 2025/26'
    by = ('Authors: Hans Sch&ouml;ggl and Karel Stokkermans' if key in ('ivo','ugan','rwan','uae')
          else 'Author: Karel Stokkermans')
    body = section(anchor, heading.format('2025/26'), text or rows(size,played))
    return (f'<TITLE>{title}</TITLE>\n<H2>{title}</H2>\n{body}\n{extra}\nAbout this document\n'
            f'{by}\n<br>\nLast updated: 5 Jul 2026<BR>\nCopyright by authors and RSSSF').encode('latin-1')


class Archive(unittest.TestCase):
    def test_exact_season_author_and_date(self):
        raw = page('jord')
        author, ranks = archive(raw, 'jord', 2026)
        self.assertEqual(author, 'Karel Stokkermans / RSSSF')
        self.assertEqual(ranks['Club 10'], {'rank':10})
        for text in (raw.replace(b'2025/26',b'2024/25',1), raw.replace(b'Jordan',b'Jamaica'),
                     raw.replace(b'Karel',b'Other'), raw.replace(b'5 Jul',b'31 Feb'),
                     raw.replace(b'Jul 2026',b'Jul 2025'), raw.replace(b'Final Table:',b'Provisional Final Table:')):
            with self.assertRaises(ValueError):
                archive(text,'jord',2026)

    def test_incomplete_or_conflicting_final_tables(self):
        good = rows(12,22)
        for bad in (good.rsplit('\n',1)[0], good.replace('2.Club 2','1.Club 2'),
                    good.replace('2.Club 2','2.Club 1'), good.replace('0 22 0','0 21 0',1),
                    good.replace('0- 0','1- 0',1), good.replace('0- 0 22','0- 0 21',1)):
            with self.assertRaises(ValueError):
                archive(page('trin', bad), 'trin', 2026)
        with self.assertRaises(ValueError):
            archive(page('trin', good+'\n\n'+good.replace('Club 3','Changed')), 'trin', 2026)

    def test_jamaica_regular_table_and_promotion_final_are_separate(self):
        table = rows(14,39)
        upper = ('<a name="reg">Regular Stage</a>\n'+table+'\n\n'+table+
                 '\n\n<a name="play">Playoff Stage</a>\n'+table.replace('Club 1','Playoff club'))
        lower = section('2nd','Tier II','1.Tru Juice SC 16 10 5 1 42-11 35 Final Stage\n'
                        '1.Humble Lion FC 16 10 4 2 34-10 34 Final Stage\n<b>Final Stage</b>\n'
                        'Final [May 31]\nTru Juice 2-0 Humble Lion\nNB: both finalists promoted')
        _, result = archive(page('jam',upper,lower),'jam',2026)
        self.assertEqual(result['Club 1'], {'rank':1})
        self.assertEqual(result['Tru Juice SC'], {'division':'Tier II','rank':1})
        self.assertEqual(result['Humble Lion FC'], {'division':'Tier II','rank':2})
        _, incomplete = archive(page('jam',upper,lower.replace('2-0','0-0')),'jam',2026)
        self.assertEqual(len(incomplete),14)

    def test_only_named_emirates_division_and_verified_promotions(self):
        top = section('leagp','Professional League',rows(14,26))
        lower = rows(15,28,(1,2),{1:'Hatta',2:'Dubai United'})
        author, result = archive(page('uae',lower,top),'uae',2026)
        self.assertIn('Hans Schöggl',author)
        self.assertEqual(result, {'Hatta':{'division':'Division 1','rank':1},
                                  'Dubai United':{'division':'Division 1','rank':2}})

    def test_mali_group_winners_not_combined_into_one_ranking(self):
        lower = section('deux','Second Level','<a name="2mont">Tournoi de Montée</a>\n'
                        'Poule A (Bamako)\n'+rows(5,4,(1,),{1:'Centre Sportif de Bamako'})+
                        '\nPoule B (Bougouni)\n'+rows(4,3,(1,),{1:'AS Kayes'}))
        _, result = archive(page('mali',extra=lower),'mali',2026)
        a, b = result['Centre Sportif de Bamako'], result['AS Kayes']
        self.assertEqual((a['rank'],b['rank']),(1,1))
        self.assertIn('Poule A (Bamako)',a['division'])
        self.assertIn('Poule B (Bougouni)',b['division'])

    def test_misnumbered_uganda_row_is_omitted_not_relabelled(self):
        table = rows(16,30,names={16:'Buhimba United Saints'}).replace('16.Buhimba','14.Buhimba')
        _, result = archive(page('ugan',table),'ugan',2026)
        self.assertEqual(len(result),15)
        self.assertEqual(result['Club 14'], {'rank':14})
        self.assertNotIn('Buhimba United Saints',result)
        with self.assertRaises(ValueError):
            archive(page('ugan',table.replace('Buhimba','Unknown')),'ugan',2026)

    def test_tanzania_championship_verified_independently(self):
        lower = section('first','Championship League 2025/26',rows(16,30,(1,2),
                        {1:'Geita Gold FC',2:'Kagera Sugar FC'}))
        _, result = archive(page('tanz',extra=lower),'tanz',2026)
        self.assertEqual(result['Kagera Sugar FC'], {'division':'Championship League','rank':2})
        _, partial = archive(page('tanz',extra=lower.replace('16.Club','18.Club')),'tanz',2026)
        self.assertEqual(len(partial),16)


def ifa_page(key):
    _, last, members = A['IFA'][key]
    cols = ['Position','Team','Game','Wins','Tie','Losses','Goal','Points']
    heading = ''.join(f'<div>{x}</div>' for x in cols)
    table = [f'<div class="league-table"><div class="table_header_row">{heading}</div>']
    ids = sorted(members)
    if key == 'southB':
        ids.remove(2256)
        ids.insert(0,2256)
    for rank, ident in enumerate(ids, 1):
        played = last - int(rank > (14 if key=='southB' else 12))
        name = A['IFA_CLUBS'].get(ident, f'Club {ident}')
        values = [rank,name,played,0,played,0,'0-0',played]
        cells = ''.join(f'<div><span>{col}</span>{val}</div>' for col,val in zip(cols,values))
        link = f'/en/team-details/?season_id=27&amp;team_id={ident}'
        table.append(f'<a class="table_row" href="{link}">{cells}</a>')
    fragment = html.escape(''.join(table)+'</div>', quote=False)
    return (f'<ResponseData xmlns="http://tempuri.org/"><HtmlData>{fragment}</HtmlData>'
            '<HaveLink>false</HaveLink></ResponseData>').encode()


class IsraelArchive(unittest.TestCase):
    def test_only_reviewed_edition_and_group(self):
        self.assertIsNone(A['israel_url']('north',2027))
        for key, league, round_no in [('north',61,22),('south',62,22),('southB',73,23)]:
            self.assertIn(f'league_id={league}&season_id=27&box=20&round_id={round_no}&',
                          A['israel_url'](key,2026))
            source, positions = A['israel_table'](ifa_page(key),key,2026)
            self.assertEqual(source,'Israel Football Association')
            self.assertEqual(len(positions),16)
            if key == 'southB':
                self.assertEqual(positions['Hapoel Mahane Yehuda'], {'rank':1,'division':'League B - South A'})
            else:
                self.assertTrue(all(set(x) == {'rank'} for x in positions.values()))

    def test_wrong_season_club_name_division_or_invalid_xml(self):
        page = ifa_page('north')
        for invalid in [page.replace(b'season_id=27',b'season_id=26',1),
                        page.replace(b'Ironi Nesher',b'Unrelated club'),
                        page.replace(b'0-0',b'1-0',1), ifa_page('south'), page[:80]]:
            with self.assertRaises(ValueError):
                A['israel_table'](invalid,'north',2026)


if __name__ == '__main__':
    unittest.main()
