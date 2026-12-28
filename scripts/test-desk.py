"""Offline coverage tests for the Sports Center release."""
from datetime import datetime,timezone
import gzip,json,runpy,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parent
series=runpy.run_path(str(ROOT/'stage-series.py'))
desk=runpy.run_path(str(ROOT/'stage-desk.py'))

class Desk(unittest.TestCase):
    def test_priority_days(self):
        with tempfile.TemporaryDirectory() as path:
            public=Path(path)
            tour=public/'center/data/tour'
            write=series['write']
            stamp='2026-12-31T17:01:00Z'
            sports={code:dict(upcoming=0,pricedNext=0) for code in series['CODES']}
            write(tour/'index.json.gz',dict(built=stamp,sports=sports))
            write(tour/'seasons.json.gz',dict(sports={s:dict(total=0) for s in sports},seasons=[]))
            write(tour.parent/'world/index.json.gz',{})
            base=dict(code='TN',status='scheduled',provider='test',checkedAt=stamp)
            write(tour/'schedule.json.gz',dict(rows=[
                dict(base,date='2026-12-31',id='old'),dict(base,date='2027-01-01',id='today'),
                dict(base,date='2027-01-02',id='price',prices=[2,2]),
                dict(base,date='2027-01-02',id='bad',checkedAt='invalid'),
                dict(base,date='2027-01-02',id='match',prices=[2,2],matchCheckedAt='2026-12-31T16:50:00Z')]))
            status=desk['stage'](public)
            self.assertEqual(status,desk['read'](tour/'health.json.gz'))
            self.assertEqual((status['day'],status['tomorrow']),('2027-01-01','2027-01-02'))
            self.assertEqual(len(status['sports']),19)
            tennis=status['sports']['TN']
            self.assertEqual((tennis['dayCount'],tennis['checked'],tennis['lastCheck']),(1,1,stamp))
            tomorrow=tennis['tomorrow']
            self.assertEqual((tomorrow['dayCount'],tomorrow['checked'],tomorrow['lastCheck']),
                             (3,1,'2026-12-31T16:50:00Z'))
            self.assertIsNone(status['sports']['BD']['tomorrow']['lastCheck'])

    def test_alias(self):
        original=dict(id='G0416/2026/96',date='2026-12-09',a='Man United',b='RB Leipzig',
                      start='2026-12-08T20:00:00.000Z',status='completed',score='1 - 1')
        replica=dict(original,id='XFBD5B6B68D1/2026/7b3c0a85a63f',a='Manchester United',b='Leipzig')
        def merge(*other):
            return series['consolidate']('FB',[original,*other],series['meeting']['_CLUBS'])
        for case in (dict(start='2026-12-08T20:01:00Z'),dict(a='Manchester City'),
                     dict(score='1 - 2'),dict(prices=[1.2,2.3]),dict(status='scheduled')):
            self.assertEqual(merge(dict(replica,**case)),{})
        self.assertEqual(merge(replica,replica),{})
        self.assertEqual(merge(replica),{replica['id']:original['id']})
        self.assertEqual(original['also'][0]['id'],replica['id'])

    def test_directory_counts(self):
        with tempfile.TemporaryDirectory() as path:
            file=Path(path)/'people.json.gz'
            series['write'](file,dict(people=[{'k':'4','c':'THA','count':4},{'k':'4','t':'B'},{'d':'1999-12-01'}]))
            data=desk['summarize_directory'](file,[{'country':'Thailand','priced':0},{'scored':3}])
            self.assertEqual((data['count'],data['ids'],data['fields']['k']),(3,1,2))
            self.assertEqual(data['fields']['count'],1)
            self.assertEqual(data['competition']['priced'],0)
            self.assertEqual(data['competition']['scored'],1)
            self.assertEqual(data['seasons'],2)

    def test_day_readback(self):
        with tempfile.TemporaryDirectory() as path:
            folder=Path(path)
            rows=[{'date':'2026-12-28','code':c,'id':str(n),'padding':'x'*1000}
                  for c in series['CODES'] for n in range(180)]
            index=desk['slices'](folder,rows)
            for c in series['CODES']:
                found=[]
                for name in index['2026-12-28'][c]:
                    with gzip.open(folder/(name+'.json.gz')) as f:
                        found.extend(r['id'] for r in json.load(f)['rows'] if r['code']==c)
                self.assertEqual(found,[str(i) for i in range(180)])

if __name__=='__main__':unittest.main()
