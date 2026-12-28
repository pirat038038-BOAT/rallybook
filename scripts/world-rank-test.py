"""Release checks for world ranking schema, dated snapshots and source failure."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import gzip,json,runpy,time,unittest

api=runpy.run_path(str(Path(__file__).with_name('world-rank.py')))
root=api['ROOT']

class TestRankings(unittest.TestCase):
    def test_packets(self):
        with TemporaryDirectory() as d:
            public=Path(d)
            summary=api['stage'](public)
            folder=public/'center/data/world'
            self.assertEqual(summary,json.loads(gzip.decompress((folder/'index.json.gz').read_bytes())))
            for code,groups in summary.items():
                book=json.loads(gzip.decompress((folder/(code+'.json.gz')).read_bytes()))
                for key,meta in groups.items():
                    self.assertEqual(len(book[key]),meta['lists'])
                    for day,item in book[key].items():
                        self.assertEqual(day,item['date'])
                        self.assertTrue(item['source'].startswith('https://'))
                        ids=[r[1] for r in item['rows']]
                        self.assertEqual(len(set(ids)),len(ids))
                        ranks=[r[0] for r in item['rows']]
                        self.assertEqual(ranks,sorted(ranks))
            self.assertTrue({'CH-open','CH-men','CH-women','CH-boys','CH-girls','CH-juniors'} <= set(summary['CH']))
            self.assertGreaterEqual(summary['CH']['CH-open']['lists'],12)
    def test_failure_and_cooldown(self):
        state='data/world-rank/checkpoint.json'
        def read(path):
            if path=='data/racket-ranks/TN.json.gz':raise FileNotFoundError()
            return b'{}' if path==state else (root/path).read_bytes()
        def offline(*args):raise OSError()
        with patch.dict(api['refresh'].__globals__,get=offline,wtt_pairs=offline):
            changes=api['refresh'](read)
        self.assertEqual(list(changes),[state])
        self.assertGreater(json.loads(changes[state])['next'],time.time())
        self.assertFalse(api['refresh'](changes.__getitem__))
    def test_doubles(self):
        examples=[dict(SubEventCode=k,CategoryCode='YOU',PublishDate='12/21/2025 00:00:00',
                       PlayerName1='A Player',PlayerName1d='B Player',
                       AssociationCountryCode1='THA',AssociationCountryCode1d='THA',
                       IttfId1=str(i),IttfId1d='999',RankingPosition=str(i),Points=str(101-i))
                  for k in ('MD','WD','XD') for i in range(1,101)]
        def fetch(url):return json.dumps(dict(Source='ITTF/WTT',StatusCode=200,Result=examples))
        issues=api['wtt_pairs']('YOU',fetch)
        self.assertEqual([d['key'] for d in issues],['TT-Youth-MD','TT-Youth-WD','TT-Youth-XD'])
        self.assertEqual(issues[0]['rows'][0][1],'ittf-pair-1+999')
        examples[1]['IttfId1']='1'
        with self.assertRaises(ValueError):api['wtt_pairs']('YOU',fetch)

    def test_history_identity(self):
        book={'TT-MS':{'a':dict(mode='wiki',rows=[[1,'old','Wang Chuqin',20,'China'],[2,'ambiguous','A Name',5,'Japan']]),
                       'b':dict(mode='official',rows=[[3,'ittf-1','WANG Chuqin',19,'CHN'],
                           [4,'ittf-2','A Name',3,'JPN'],[5,'ittf-3','A Name',2,'JPN']])}}
        api['link_racket_history'](book)
        self.assertEqual([r[1] for r in book['TT-MS']['a']['rows']],['ittf-1','ambiguous'])

    def test_tennis_ids_and_deep_ranks(self):
        day='2025-12-01'
        with TemporaryDirectory() as folder:
            public=Path(folder)
            output=public/'official-ranking-history'
            output.mkdir()
            people={'https://www.tennisexplorer.com/player/'+str(i)+'/':dict(
                officialId=i,name='Player '+str(i),points=1000-i,rank=i) for i in range(1,751)}
            doc=dict(gender='women',discipline='singles',source='https://api.wtatennis.com/tennis/players/ranked',
                     date=day,players=people)
            (output/(day+'-women-singles.json.gz')).write_bytes(api['packed'](doc))
            fallback=dict(date=day,players={'wta-'+str(i):[i,'Player '+str(i)] for i in range(1,752)})
            issue,=api['rolling_singles']({'women':fallback})
            with patch.dict(api['tennis'].__globals__,ROOT=public):
                row=api['tennis'](public,{'TN-WS':{day:issue}})['TN-WS'][day]['rows']
            self.assertEqual(len(row),751)
            self.assertEqual(row[-2][3],250)
            self.assertEqual(row[-1][1:4],['wta-751','Player 751',None])

    def test_source_precedence(self):
        raw={'key':'CH-women','date':'2026-12-01','rows':[],'mode':'official'}
        records={}
        api['insert'](records,[raw,dict(raw,mode='derived')])
        self.assertEqual(records[raw['key']][raw['date']]['mode'],'official')
if __name__=='__main__':unittest.main()
