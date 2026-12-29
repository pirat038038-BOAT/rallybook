"""Exercise historical quote and ranked-division joins offline."""
from datetime import datetime, timezone
from pathlib import Path
import runpy, unittest
scripts=Path(__file__).resolve().parents[1]/'scripts'
f=runpy.run_path(str(scripts/'history-markets.py'))
ufc=runpy.run_path(str(scripts/'history-ufc.py'))
fight=dict(id='espn-ufc-100',date='2026-03-22',start='2026-03-21T23:30:00Z',
           status='completed',a='Blue One',b='Red Two',winner='b')
bout=dict(date='2026-03-21',weight_class='Featherweight',Winner='Red',R_fighter='Red Two',B_fighter='Blue One',
          R_match_weightclass_rank='2.0',R_Featherweight_rank='2',B_match_weightclass_rank='0',B_Featherweight_rank='0')
release=dict(date='2026-03-17',weightclass='Featherweight',fighter='Red Two',rank='2')

class RankingTests(unittest.TestCase):
    def test_only_earlier_division(self):
        for issue in (dict(release,date='2026-03-21'),dict(release,date='2026-02-13'),
                      dict(release,weightclass='Heavyweight'),dict(release,rank='1')):
            self.assertFalse(ufc['compile_rows']([issue],[bout]))
        self.assertFalse(ufc['compile_rows']([release,release],[bout]))

    def test_order_and_no_replacement(self):
        data=ufc['compile_rows']([release,dict(release,fighter='Blue One',rank='0')],[bout])
        self.assertEqual(data[0][-2:],[2,None])
        def join(games):
            return ufc['apply']({'x':{'league':'UFC'}},{'x':games},dict(issues=47,rows=data))
        a=dict(fight)
        self.assertEqual(join([a]),1)
        self.assertIsNone(a['historyRanks'][0])
        self.assertEqual(a['historyRanks'][1][0],2)
        self.assertEqual(join([a]),0)
        self.assertEqual(join([dict(fight),dict(fight)]),0)
        self.assertEqual(join([dict(fight,winner='a')]),0)

    def test_last_listed(self):
        row=dict(market='moneyline',price_type='last_listed',home_odds='1.5',away_odds='2.9',
                 bookmaker='Test',game_id='77',line='',home_american='-200',away_american='190')
        def select(*quotes):return f['candidates']('mlb',lambda _:quotes)
        self.assertEqual(select(row)['77'][1],[1.5,2.9])
        self.assertFalse(select(dict(row,market='spread')))
        self.assertFalse(select(dict(row,home_american='110')))
        self.assertFalse(select(dict(row,price_type='open')))
        self.assertFalse(select(row,dict(row,away_odds='3.0',away_american='200')))

    def test_exact_original_id(self):
        event=dict(id='market-mlb-77',date='2025-03-22',start='2025-03-21T23:30:00Z',
                   status='completed',a='Home',b='Away',score='4 - 1',winner='a')
        saved=['BS-BSMLB','2025',event['date'],event['start'],'Home','Away',4,1,'Test',[1.5,2.9]]
        fn=f['apply']
        original=fn.__globals__['read']
        def attach(game):
            return fn('BS',{'x':dict(division='BS-BSMLB',season='2025')},{'x':[game]},datetime(2026,1,1,tzinfo=timezone.utc))
        try:
            fn.__globals__['read']=lambda *_:dict(version=4,rows={'77':saved})
            for row in (dict(event,id='market-mlb-78'),dict(event,score='3 - 1'),dict(event,a='Away'),
                        dict(event,prices=[2,1.8]),dict(event,start=None)):
                self.assertEqual(attach(row),0)
            self.assertEqual(attach(event),1)
            self.assertEqual(event['quoteKind'],'lastListed')
            self.assertEqual(event['phase'],'archive')
            self.assertNotIn('history',event)
            self.assertEqual(attach(event),0)
        finally:fn.__globals__['read']=original

    def test_two_games_are_ambiguous(self):
        r=dict(id='market-na-4',date='2007-10-31',dateBasis='source',status='completed',
               a='San Antonio Spurs',b='Portland Trail Blazers',winner='a',score='106 - 97')
        q=['2007-10-30',2008,r['a'],r['b'],106,97,[1.07,10]]
        def apply(doc):
            return f['nba_apply']({'x':dict(division='BB-NBA',season='2007/08')},{'x':[r]},dict(version=4,rows=doc))
        self.assertEqual(apply([q,q]),0)
        self.assertEqual(apply([q]),1)
        self.assertEqual(apply([q]),0)

if __name__=='__main__':unittest.main()
