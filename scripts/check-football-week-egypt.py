"""Synthetic FilGoal tables, including the archive's 29-game exceptions."""
import datetime as dt
from pathlib import Path
import runpy
import unittest

E = runpy.run_path(str(Path(__file__).with_name('football-week-egypt.py')))
CURRENT, PRIOR = E['CURRENT'], E['PREVIOUS']
NOW = dt.datetime(2026,12,28,10,tzinfo=E['TZ'])
MATCH = dict(provider='MoviOdds',competition='Egypt Premier League Women',country='',gender='',
             a='ENPPI (W)',b='Wadi Degla (W)')


def fixture(url):
    league,year,ids=E['TABLES'][url]
    names={key:label for key,label in E['CLUBS'].values()}
    headers=''.join(f'<div>{s}</div>' for s in E['HEADERS'])
    rows=[]
    # Use asymmetric losses and draws in a balanced synthetic competition.
    order=sorted(ids,key=lambda key:(key in ('13762','14006'),key))
    for rank,key in enumerate(order,1):
        p=1 if url==CURRENT else 29 if key in ('13762','14006') else 30
        w,l=(1,0) if rank==1 else (0,1) if rank==len(ids) else (0,0)
        d=p-w-l
        cells=''.join(f'<div>{n}</div>' for n in (p,0,p,w,l,d,w,l,3*w+d))
        label=names.get(key,'Club '+key)
        rows.append(f'<div class="fg_rw active"><div>{rank}</div>'
                    f'<div><a href="/teams/{key}/club" data-tmid="{key}">{label} | سيدات</a></div>'
                    f'{cells}<div><span data-team-id="{key}" data-championship-id="{league}"></span>'
                    '</div><div></div></div>')
    return (f'<link rel="canonical" href="{E["unquote"](url)}">'
            f'<title>FilGoal | ترتيب فرق البطولة الدوري المصري | سيدات - {year+1}/{year}</title>'
            f'<div class="fg_tbl a arg expandable"><div>{headers}</div>{"".join(rows)}</div>')


def parse(text,url=CURRENT):
    return E['parse'](text.encode(),url,NOW.isoformat(),NOW)


class Egypt(unittest.TestCase):
    def test_malawi_report_confirms_only_previous_champions(self):
        url=E['MALAWI']
        match=dict(provider='MoviOdds',country='Malawi',competition='Malawi League Women',gender='women',
                   a='Mighty Wanderers (W)',b='Silver Strikers (W)')
        self.assertEqual(E['jobs'](match,NOW),{url:True})
        self.assertFalse(E['jobs'](dict(match,gender='men'),NOW))
        report=(f'<link rel="canonical" href="{url}">'
                '<meta property="article:published_time" content="2026-09-21T07:54:37+00:00">'
                '<article id="the-post"><div class="entry-content"><p>Silver Strikers Ladies on Saturday '
                'started their National Bank of Malawi (NBM) Women’s Premiership title defence campaign '
                'with a 3-1 comeback victory.</p><p>Silver Ladies interim head coach Shadreck Chikhosi, '
                'whose side won the inaugural title last season with 48 points from 18 games, spoke.</p>'
                '</div></article>')
        result=E['lookup'](match,{url:parse(report,url)},NOW)
        self.assertEqual(result['standings'],[None,None])
        self.assertIsNone(result['previous'][0])
        self.assertEqual(result['previous'][1]['rank'],1)
        for bad in (report.replace('won','lost'),report.replace('2026-09','2025-09'),
                    report.replace('Silver Strikers','Other'),report.replace('last season','this season')):
            with self.assertRaises(ValueError):
                parse(bad,url)

    def test_restricted_to_reviewed_competition_and_teams(self):
        self.assertEqual(E['jobs'](MATCH,NOW),{CURRENT:False,PRIOR:True})
        for bad in (dict(MATCH,competition='Egypt Division 1'),dict(MATCH,a='ENPPI'),dict(MATCH,gender='men'),
                    dict(MATCH,country='Ghana'),dict(MATCH,provider='Betapilive'),dict(MATCH,b=MATCH['a'])):
            self.assertFalse(E['jobs'](bad,NOW))
        self.assertFalse(E['jobs'](MATCH,NOW.replace(year=2027)))

    def test_counts_scoped_archive_and_rollover(self):
        tables={url:parse(fixture(url),url) for url in (CURRENT,PRIOR)}
        now=E['lookup'](MATCH,tables,NOW)
        a,b=now['standings']
        self.assertEqual((a['teamId'],b['teamId']),('13762','13750'))
        self.assertEqual((b['wins'],b['draws'],b['losses']),(0,1,0))
        old=now['previous']
        self.assertIn('29 matches',old[0]['scope'])
        self.assertIn('30 matches',old[1]['scope'])
        self.assertEqual([s['source'] for s in old],[PRIOR,PRIOR])
        tomorrow=E['lookup'](MATCH,tables,NOW+dt.timedelta(days=1))
        self.assertEqual(tomorrow['standings'],[None,None])
        self.assertEqual(tomorrow['previous'],old)
        self.assertIsNone(E['lookup'](MATCH,tables,NOW+dt.timedelta(days=8)))

    def test_reject_wrong_identity_season_order_and_missing_club(self):
        source=fixture(CURRENT)
        for bad in (source.replace('1684','1517'),source.replace('2027/2026','2026/2025'),
                    source.replace('هزيمة','تعادل'),source.replace('إنبي','آخر'),
                    source.replace('data-tmid="13762"','data-tmid="13750"'),
                    source.replace('<div>1</div>','<div>3</div>',1),source.replace('سيدات','رجال')):
            with self.assertRaises(ValueError):
                parse(bad)
        with self.assertRaises(ValueError):
            parse(fixture(PRIOR).replace('>29<','>28<'),PRIOR)


if __name__=='__main__':
    unittest.main()
