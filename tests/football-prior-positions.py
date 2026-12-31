"""Prior rankings must never use future, ambiguous or cross-competition evidence."""
import datetime as dt
import gzip
import json
import runpy
import unittest
from pathlib import Path

M=runpy.run_path(str(Path(__file__).resolve().parents[1]/'scripts/football-prior-positions.py'))
URL='https://site.api.espn.com/apis/v2/sports/soccer/eng.1/standings?season=2025'
CHECK='2025-12-10T20:00:00+07:00'


def table(**kwargs):
    return dict(provider='ESPN',key='ESPN|soccer/eng.1|2025',source=URL,checkedAt=CHECK,
                rows=[dict(teamId='45',rank=3,season='2025/26',scope='First'),
                      dict(teamId='99',rank=4,season='2025/26',scope='First')])|kwargs


def match(**kwargs):
    return dict(id='485',day='2025-12-11',feed='eng.1',start='2025-12-11T03:30:00Z',aId='45',bId='99',
                a='Arsenal',b='Newcastle',season='2025/26',score=[3,1])|kwargs


def sample(n=10):
    teams=list(range(n))
    out=[]
    for leg in (0,1):
        for week in range(n-1):
            day=dt.date(2025,8,1)+dt.timedelta(days=(week+leg*(n-1))*7)
            for j in range(n//2):
                a,b=teams[j],teams[-1-j]
                if leg:a,b=b,a
                out.append(dict(round=f'Matchday {week+1+leg*(n-1)}',date=day.isoformat(),
                                team1=f'Club {chr(65+a)}',team2=f'Club {chr(65+b)}',score=dict(ft=[a,b])))
            teams=[teams[0],teams[-1],*teams[1:-1]]
    return dict(name='League 2025/26',matches=out)


class RankTests(unittest.TestCase):
    def test_provider(self):
        observed=M['observations']([table()])
        for g in (match(aId='99',bId='45'),match()):
            M['apply_observed'](g,observed)
            self.assertEqual(g['rank'],[4,3] if g['aId']=='99' else [3,4])
            self.assertEqual(g['rankChecked'],CHECK)
        old=match(rank=[10,12])
        M['apply_observed'](old,observed)
        self.assertEqual(old['rank'],[10,12])

    def test_wrong_context(self):
        snap=table()
        snap['rows'][1]['scope']='Other'
        for rows in ([table(source='https://example.com')],[table(checkedAt='2025-12-01T00:00Z')],
                     [table(checkedAt='2025-12-11T03:30:00Z')],[table(checkedAt='2025-12-10T13:00:00')],
                     [table(source=URL.replace('2025','2026'))],[snap],[table(provider='other')]):
            g=match()
            M['apply_observed'](g,M['observations'](rows))
            self.assertNotIn('rank',g)

    def test_conflict(self):
        snap=table()
        snap['rows'][1]['rank']=6
        g=match()
        M['apply_observed'](g,M['observations']([snap,table()]))
        self.assertNotIn('rank',g)

    def test_international(self):
        release={'FB-men':{'2025-12-10':dict(key='FB-men',date='2025-12-10',mode='official',
            source='https://inside.fifa.com/api/ranking-overview?locale=en&dateId=id14870',
            rows=[[7,'USA'],[8,'Brazil']])}}
        dates=M['national_releases']([release])
        fixture=match(a='United States',b='Brazil',feed='fifa.friendly')
        M['apply_national'](fixture,dates)
        self.assertEqual(fixture['rank'],[7,8])
        self.assertEqual(fixture['rankKind'],'FIFA')
        for changes in (dict(start='2025-12-10T00:00Z'),dict(start='2026-06-10T00:00Z'),dict(feed='fifa.friendly.w'),
                        dict(feed=None,id='G0532/2025/34'),dict(feed='eng.1'),dict(start=None)):
            g=match(a='United States',b='Brazil',feed='fifa.friendly')|changes
            M['apply_national'](g,dates)
            self.assertNotIn('rank',g)

    def test_prior_round_only(self):
        rounds={1:[('2025-12-01','1','2','i',4,1),('2025-12-01','3','4','j',2,3)],
                2:[('2025-12-08','4','1','k',2,1),('2025-12-08','3','2','l',3,4)]}
        records=dict(M['archived'](rounds))
        self.assertEqual(records['k'],[3,4,1,'2025-12-01'])
        self.assertNotIn('i',records)
        rounds[1][1]=('2025-12-08','3','4','j',2,3)
        self.assertFalse(dict(M['archived'](rounds)))

    def test_incomplete_roster(self):
        self.assertEqual(dict(M['archived']({1:[('2025-12-03','1','2','k',1,2)],
                                             2:[('2025-12-10','1','3','l',1,2)]})),{})
        self.assertEqual(M['ranking']({'a':[1,1,1],'b':[1,1,1],'c':[0,0,0]}),{'c':3})
        with self.assertRaises(ValueError):M['open_records'](dict(name='2025',matches=sample()['matches'][:-1]),2025)

    def test_prior_scores(self):
        doc=sample()
        rows=M['open_records'](doc,2025)
        self.assertTrue(rows)
        self.assertTrue(all(row[0]>row[-1] for row in rows))
        self.assertEqual(rows[0][7:], [1,'2025-08-01'])
        doc['matches'][0]['score']={}
        self.assertEqual(M['open_records'](doc,2025),[])

    def test_same_day(self):
        games=[match(id=str(i),day=r['date'],aId=r['team1'],bId=r['team2'],score=r['score']['ft'])
               for i,r in enumerate(sample()['matches'])]
        M['complete_seasons'](games[:-1])
        self.assertFalse(any(g.get('priorRank') for g in games))
        M['complete_seasons'](games)
        self.assertTrue('priorRank' in games[5])
        self.assertFalse(any(g.get('priorRank') for g in games[:5]))
        self.assertTrue(all(g.get('priorDate')=='2025-08-01' for g in games[5:10]))
        self.assertFalse(any(g.get('rank') for g in games))

    def test_midweek_retention(self):
        now=int(dt.datetime(2025,12,11,tzinfo=dt.timezone.utc).timestamp())
        files={'dist/sports-detail/football/tables.json.gz':{'tables':[table(),table(checkedAt='2025-12-12T00:00Z')]}}
        changes=M['save_snapshots'](lambda k:files.get(k,{}),now)
        self.assertEqual(len(changes),1)
        key,raw=next(iter(changes.items()))
        files[key]=json.loads(gzip.decompress(raw))
        self.assertEqual(len(files[key]['tables']),1)
        self.assertEqual(files[key]['tables'][0]['checkedAt'],CHECK)
        self.assertEqual(M['save_snapshots'](lambda k:files.get(k,{}),now),{})
        files['dist/sports-detail/football/tables.json.gz']['tables'][0]['rows'][0]['rank']=2
        updated=M['save_snapshots'](lambda k:files.get(k,{}),now)
        self.assertEqual(len(json.loads(gzip.decompress(updated[key]))['tables']),2)

    def test_automated_retention(self):
        calls=[]
        def fetch(url):
            calls.append(url)
            return sample()
        now=int(dt.datetime(2025,11,1,tzinfo=dt.timezone.utc).timestamp())
        changes=M['refresh'](lambda key:None,now,fetch)
        self.assertEqual(len(calls),2)
        self.assertEqual(len(json.loads(gzip.decompress(changes[M['SEASONS']]))),2)
        self.assertEqual(M['refresh'](changes.get,now+1,fetch),{})
        changes=M['refresh'](changes.get,now+21601,lambda _:dict())
        self.assertNotIn(M['SEASONS'],changes)


if __name__=='__main__':unittest.main()
