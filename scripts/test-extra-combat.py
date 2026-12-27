"""Offline provenance checks for the three combat archives, with synthetic HTML."""
import json
from pathlib import Path
import runpy
from types import SimpleNamespace
import unittest

api=runpy.run_path(str(Path(__file__).with_name('extra-combat.py')))
OBSERVED=api['instant']('2024-03-04T13:00:00Z')
PROFILE=api['BFO']+'fighters/red-12'
OPEN='<th>Open</th><th colspan="3">Closing range</th>'


def profile(prices1=('-150','-120','-120'),prices2=('+120','+105','+105')):
    def row(label,slug,prices,kind=''):
        cells=''.join(f'<td class="moneyline"><span>{p}</span></td>' for p in prices)
        return f'<tr{kind}><th class="oppcell"><a href="/fighters/{slug}">{label}</a></td>{cells}</tr>'
    return (OPEN+'<tr class="event-header item-mobile-only-row"><td><a href="/events/one-11">ONE</a> Mar 1st 2024</td></tr>'
            +row('Red','red-12',prices1,' class="main-row"')+row('Blue','blue-18',prices2))


class Provenance(unittest.TestCase):
    def setUp(self):
        self.row=dict(id='one',date='2024-03-01',start='2024-03-01T12:30:00Z',a='Blue',b='Red',
                      aId='18',bId='12',status='completed')
        self.feed=SimpleNamespace(sport='muaythai',rows={'one':self.row},seen=set())

    def parse(self,body,url=PROFILE):
        api['career_prices'](self.feed,url,body,OBSERVED,api['past_index'](self.feed))
        return self.row.get('quotes',[])

    def test_profile_sides_phases_and_no_fabricated_time(self):
        self.parse(profile())
        opening,closing=self.parse(profile())
        self.assertEqual((opening['phase'],opening['prices']),('open',[2.2,1.66667]))
        self.assertEqual((closing['phase'],closing['prices']),('close',[2.05,1.83333]))
        for q in (opening,closing):
            self.assertEqual(q['source'],PROFILE)
            self.assertEqual(q['checkedAt'],'2024-03-04T13:00:00Z')
            self.assertIsNone(q['at'])

    def test_close_requires_single_price_per_side(self):
        q,=self.parse(profile(prices1=('-150','-120','-110')))
        self.assertEqual(q['phase'],'open')

    def test_archive_board_preserves_sportsbook_and_never_implies_close(self):
        item='/events/one-11'
        body=('<div class="table-header"><a href="/events/one-11">ONE</a>'
              '<table class="odds-table"><th scope="col" data-b="1">Official Book</th>'
              '<tr><span class="t-b-fcc">Red</span><td data-li="[1,1,5]"><span id="oID1">-150</span></td></tr>'
              '<tr><span class="t-b-fcc">Blue</span><td data-li="[1,2,5]"><span id="oID2">+125</span></td></tr></table>')
        day=api['date'].fromisoformat(self.row['date'])
        url=api['BFO']+item[1:]
        for bad in (body.replace(item,'/events/other'), body.replace('[1,1,5]', '[1,1,8]')):
            api['public_lines'](self.feed,url,bad,OBSERVED,archive_day=day)
            self.assertNotIn('quotes',self.row)
        api['public_lines'](self.feed,url,body,OBSERVED,archive_day=day)
        q,=self.row['quotes']
        self.assertEqual((q['phase'],q['prices'],q['book']),('archive',[2.25,1.66667],'Official Book'))
        self.assertIsNone(q['at'])

    def test_ambiguous_bout_wrong_day_or_wrong_fighter(self):
        for body in (profile().replace('Mar 1st','Mar 3rd'), profile().replace('>Red<','>Other<'),
                     profile().replace('one-11','ufc-11'), profile().replace(OPEN,'')):
            self.assertFalse(self.parse(body))
        self.assertFalse(self.parse(profile(),api['BFO']+'fighters/other-13'))
        self.feed.rows['repeat']=dict(self.row,id='repeat')
        self.assertFalse(self.parse(profile()))

    def test_boxing_profile_uses_bout_date(self):
        self.feed.sport='boxing'
        body=profile().replace('/events/one-11">ONE</a> Mar 1st 2024',
                               '/events/2024-03-01-12">Mar 1st 2024</a>')
        url=api['PBO']+'fighters/red-12'
        self.assertFalse(self.parse(body.replace('2024-03-01-','2024-02-28-'),url))
        opening,closing=self.parse(body,url)
        self.assertEqual(opening['provider'],'Pro Boxing Odds')
        self.assertEqual(closing['phase'],'close')

    def test_explicit_espn_open_close_and_athlete_identity(self):
        def side(n,opening,closing):
            def price(v):return dict(moneyLine=dict(decimal=v))
            return {'athlete':{'$ref':'https://example.org/mma/athletes/'+n},
                    'open':price(opening),'close':price(closing),'current':price(100)}
        url=api['CORE']+'123/competitions/456/odds'
        item={'$ref':url+'/1','provider':{'name':'Test book'},
              'homeAthleteOdds':side('12',1.6,1.7),'awayAthleteOdds':side('18',2.1,2.05)}
        api['ufc_line'](self.feed,self.row,url,json.dumps({'items':[item]}),OBSERVED)
        opened,closed=self.row['quotes']
        self.assertEqual((opened['phase'],opened['prices']),('open',[2.1,1.6]))
        self.assertEqual((closed['phase'],closed['prices']),('close',[2.05,1.7]))
        self.assertIsNone(closed['at'])


if __name__=='__main__':
    unittest.main()
