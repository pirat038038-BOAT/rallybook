"""Offline regressions for the historical price supplements."""
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
import gzip, json, runpy, unittest

lib=runpy.run_path(str(Path(__file__).resolve().parents[1]/'scripts/history-odds-source.py'))
start='2026-03-01T17:00:00Z'
checked='2026-03-02T05:00:00Z'
now=lib['instant']('2026-03-04T00:00:00Z')
source=['a-v-b','Z812',start,'Left','Right',3,1]
match=dict(id='TT/2026/1',date='2026-03-02',start=start,a='Left',b='Right',winner='a',
           score='3 - 1',provider='Scores24',status='completed',checkedAt=start,
           source='https://scores24.live/en/table-tennis/m-a-v-b')
market=dict(id=source[1],slug=source[0],sport_slug='table-tennis',
            markets=[dict(name='w2',value=1.6),dict(name='w1',value=2.3)])
def parsed(*board):
    return lib['parse']('TT',[source],board,checked)

def apply(*games):
    return lib['apply_scores']('TT',{'edition':games},now,parsed(market))

class HistoryOdds(unittest.TestCase):
    def test_complete_market_and_timestamp(self):
        g=dict(match)
        self.assertEqual(apply(g),1)
        self.assertEqual(g['prices'],[2.3,1.6])
        self.assertEqual(g['phase'],'archive')
        self.assertEqual(g['matchCheckedAt'],start)
        self.assertEqual(g['checkedAt'],checked)
        self.assertNotIn('at',g)
        self.assertNotIn('history',g)
        self.assertEqual(apply(g),0)

    def test_conflicting_and_partial_data_rejected(self):
        self.assertFalse(parsed(market,market))
        for change in (dict(id='X'),dict(slug='z'),dict(sport_slug='tennis'),
                       dict(markets=market['markets'][:1]),dict(suspended=True),
                       dict(markets=market['markets']+[dict(name='x',value=3)]),
                       dict(markets=market['markets']+[dict(name='w1',value=4)]),
                       dict(markets=[dict(name='w1',value=1.0),dict(name='w2',value=2.0)])):
            self.assertFalse(parsed(dict(market,**change)))
        board=dict(market,sport_slug='soccer',markets=[
            dict(name='w2',value=3.4),dict(name='w1',value=2.2),dict(name='x',value=3.0)])
        self.assertEqual(lib['parse']('FB',[source],[board],checked)['Z812'][-2],[2.2,3.0,3.4])

    def test_exact_source_match_required(self):
        for change in (dict(id='scores24-tabletennis-other'),dict(source='https://scores24.live/other'),
                       dict(a='Someone else'),dict(score='3-2'),dict(winner='b'),dict(status='live'),
                       dict(start='2026-03-01T17:30:00Z'),dict(prices=[2.1,1.77]),dict(date='2026-03-01'),
                       dict(history={'closing':[2.1,1.77]}),dict(provider='X',source='')):
            g=dict(match,**change)
            prior=dict(g)
            self.assertEqual(apply(g),0)
            self.assertEqual(g,prior)
        self.assertEqual(apply(dict(match),dict(match)),0)
        self.assertEqual(lib['apply_scores']('TT',{'x':[dict(match)]},lib['instant'](start),parsed(market)),0)
        self.assertEqual(lib['apply']('TN',{}, {},now),0)

    def test_ufc_reversed_and_wrong_winner(self):
        g=dict(match,id='espn-ufc-827',provider='ESPN')
        doc=dict(version=1,rows=[['2026-03-01','Right','Left',1,[2.3,1.6]]])
        def run(g):return lib['mma_apply']({'id':{'league':'UFC'}},{'id':[g]},doc)
        self.assertEqual(run(dict(g,winner='b')),0)
        self.assertEqual(run(g),1)
        self.assertEqual(g['prices'],[1.6,2.3])
        self.assertEqual(g['matchProvider'],'ESPN')
        self.assertEqual(lib['american'](-125,105),[1.8,2.05])
        self.assertIsNone(lib['american'](0,110))

    def test_hockey_ambiguous_match_withheld(self):
        g=dict(match,id='market-na-123',provider='archive',dateBasis='source',
               a='Boston Bruins',b='Philadelphia Flyers')
        g.pop('start')
        q=['2026-03-01','Bruins','Flyers',3,1,[2,1.8],[1.7,2.1]]
        def run(rows):
            return lib['north_apply']('IH',{'id':{'division':'IH-IHNHL'}},{'id':[g]},'IH',rows)
        self.assertEqual(run([q,['2026-03-02',*q[1:]]]),0)
        self.assertEqual(run([q]),1)
        self.assertEqual(g['history']['opening'],[2,1.8])
        self.assertIsNone(g['history']['closeAt'])
        self.assertEqual(g['prices'],[1.7,2.1])

    def test_cross_source_kickoff_and_host_day(self):
        # T20 cricket may be archived in batting order, not the board's order.
        prices=[1.8,2.1]
        q={'Z812':source[:5]+[109,120,'T20 Vitality Blast',prices,checked]}
        league={'g':{'league':'Vitality Blast Men'}}
        g=dict(id='c1',date='2026-03-01',provider='Cricsheet',status='completed',
               a='Right',b='Left',score='120 - 109',winner='a')
        def run(row):return lib['apply_scores']('CR',{'g':[row]},now,q,league)
        self.assertEqual(run(dict(g,provider='Other')),0)
        self.assertEqual(run(dict(g,date='2026-03-02')),0)
        self.assertEqual(run(dict(g,start='2026-03-01T17:02:00Z')),0)
        self.assertEqual(run(g),1)
        self.assertEqual(g['prices'],prices[::-1])
        self.assertEqual(g['matchProvider'],'Cricsheet')

    def test_additional_football_books(self):
        g=dict(match,id='fd-01',provider='Football-Data.co.uk',date='2000-08-12',
               source='https://www.football-data.co.uk/mmz4281/0001/B1.csv')
        doc=[['0001','B1',g['date'],'Left','Right',3,1,'Interwetten',[1.8,3,3.5]]]
        run=lambda r:lib['football_apply']({},{'u':[r]},doc)
        self.assertEqual(run(dict(g,id='another-provider')),0)
        self.assertEqual(run(dict(g,source=g['source'].replace('B1','D1'))),0)
        self.assertEqual(run(g),1)
        self.assertEqual(g['prices'],[1.8,3,3.5])
        self.assertEqual(g['book'],'Interwetten')

    def test_request_budget_and_snapshot_preservation(self):
        refresh=lib['refresh']
        saved=source+[[2.1,1.77],checked]
        files={lib['PATH']+'TT.json.gz':lib['packed']({'existing':saved})}
        def stream(code,*args):
            return [source]+[[source[0]+str(i),'k'+str(i)]+source[2:] for i in range(180)]
        with patch.dict(refresh.__globals__,sources=stream,collect=lambda *args:parsed(market),
                        ufc_refresh=lambda *args:{}):
            out=refresh(files.get,limit=1)
        stored=json.loads(gzip.decompress(out[lib['PATH']+'TT.json.gz']))
        self.assertEqual(stored['existing'],saved)
        self.assertEqual(stored['Z812'][-2:],[ [2.3,1.6],checked])

    def test_backoff_retains_records(self):
        prefix=lib['PATH']
        files={prefix+'TT.json.gz':lib['packed']({'existing':source+[[2.1,1.77],checked]})}
        refresh=lib['refresh']
        err=HTTPError('https://scores24.live/',429,'wait',{'Retry-After':'86400'},None)
        with patch('builtins.print'),patch.dict(refresh.__globals__,sources=lambda *args:[source],collect=lambda *args:(_ for _ in ()).throw(err)):
            out=refresh(files.get,limit=1)
            self.assertEqual(list(out),[prefix+'checkpoint.json'])
            files.update(out)
            self.assertEqual(refresh(files.get),{})
            self.assertIn('existing',json.loads(gzip.decompress(files[prefix+'TT.json.gz'])))

if __name__=='__main__':unittest.main()
