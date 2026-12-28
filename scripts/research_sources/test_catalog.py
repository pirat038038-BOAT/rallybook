"""Offline: verify every shipped supplemental file, its attribution, bindings and counts."""
from pathlib import Path
import datetime as dt
import gzip
import hashlib
import json
import unittest
if __package__:
    from . import collector,open_data
else:
    import collector,open_data

class Catalog(unittest.TestCase):
    def test_published(self):
        directory=collector.OUT
        index=json.loads((directory/'sources.json').read_bytes())
        day=dt.date.fromisoformat(index['date'])
        sources={s['id']:s for s in collector.registry(day)}
        self.assertEqual(set(sources),{r['id'] for r in index['sources']})
        self.assertEqual(len(sources),len(index['sources']))
        self.assertEqual(len(set(v['url'] for v in sources.values())),len(sources))
        detailed=set()
        sports=set()
        for item in index['sources']:
            key=item['id']
            with self.subTest(id=key):
                s=sources[key]
                original=day
                if 'retainedFrom' in item:
                    original=dt.date.fromisoformat(item['retainedFrom'])
                    self.assertLessEqual(original,day)
                    self.assertIn(item['refreshError'],collector.ERRORS)
                    s=next(x for x in collector.registry(original) if x['id']==key)
                else:
                    self.assertNotIn('refreshError',item)
                for field in ('provider','sport','name','link','note','unit'):self.assertEqual(item[field],s[field])
                self.assertEqual(item['source'],s['url'])
                self.assertEqual(item['state'],'ready' if item['count'] else 'empty')
                self.assertLessEqual(item['dated'],item['count'])
                self.assertEqual('kind' in item, 'records' in s)
                if 'kind' not in item:
                    collector.verify(s,item,None,original)
                    continue
                sports.add(item['sport'])
                detailed.add(key+'.json.gz')
                raw=(directory/(key+'.json.gz')).read_bytes()
                collector.verify(s,item,raw,original)
                self.assertEqual(hashlib.sha256(raw).hexdigest(),item['sha256'])
                data=json.loads(gzip.decompress(raw))
                for field in ('provider','sport','id','license','terms','source','kind'):self.assertEqual(item[field],data[field])
                self.assertTrue(data['attribution'] and data['modifications'])
                rows=data['rows']
                self.assertEqual(len(rows),item['count'])
                self.assertEqual(rows[0][0],item['last'])
                self.assertEqual(rows[-1][0],item['first'])
                self.assertTrue(all(len(r)==len(data['columns']) and open_data.date(r[0]) for r in rows))
                if item['kind']=='scores':
                    self.assertEqual(len({r[7] for r in rows}),len(rows))
                    self.assertTrue(all(r[0]<=index['date'] and r[1]!=r[2] and min(r[3:5])>=0 for r in rows))
                    self.assertEqual(item['halves'],sum(r[5]!=None for r in rows))
                    self.assertTrue(all(r[5:7]==[None,None] or (0<=r[5]<=r[3] and 0<=r[6]<=r[4]) for r in rows))
                else:
                    self.assertEqual(len({r[5] for r in rows}),len(rows))
                    self.assertLessEqual({r[3] for r in rows},set(open_data.SERIES[item['sport']].values()))
                    self.assertTrue(all((not r[1] or r[1]>=r[0]) and r[5].startswith('Q') for r in rows))
        self.assertEqual(sports,set(open_data.SERIES))
        history = {
            'events': 'americanfootball baseball basketball chess cricket football hockey mma tennis',
            'extended': 'tennis badminton tabletennis snooker chess boxing muaythai futsal basketball volleyball beachvolleyball baseball hockey americanfootball handball rugby cricket',
            'consensus': 'tennis badminton tabletennis mma boxing basketball volleyball baseball hockey americanfootball',
            'center': 'tabletennis beachvolleyball'
        }
        history['vig']='rugby'
        history['free']='football tennis badminton tabletennis chess snooker mma boxing muaythai basketball baseball hockey americanfootball volleyball beachvolleyball handball futsal rugby cricket'
        for pack in ('europe','americas','asia','clubuk','clubeu','league','egypt'):
            history[pack]='football'
        for prefix, sports_list in history.items():
            for sport in sports_list.split():
                detailed.add(f'{prefix}-{sport}.json.gz')
        self.assertEqual({f.name for f in directory.iterdir()},detailed|{'sources.json','player-tennis.json.gz','player-badminton.json.gz','player-chess.json.gz','player-football.json.gz'}|
                         {f'deep-{s}.json.gz' for s in ('football', 'tennis', 'basketball', 'volleyball', 'badminton', 'beachvolleyball', 'baseball', 'hockey', 'americanfootball', 'tabletennis')})

    def test_missing_half_not_treated_as_goalless(self):
        row=dict(date='2026-01-10',team1='A',team2='B',score=[0,0])
        def parse(rows):
            return open_data.league_matches(json.dumps(dict(name='Test',matches=rows)),'2025-26',dt.date(2026,12,26))
        self.assertEqual(parse([row])[0][5:7],[None,None])
        self.assertEqual(parse([row,row]),[])
        self.assertEqual(parse([row,dict(row,team1='b',team2='A')]),[])
        self.assertEqual(parse([dict(row,team2='a')]),[])
        self.assertEqual(parse([dict(row,score=dict(ft=[2,1],ht=[3,0]))]),[])
        self.assertEqual(parse([dict(row,date='2026-02-29')]),[])

    def test_only_approved_detail_feeds(self):
        for s in collector.registry(dt.date(2026,12,26)):
            if 'records' in s:
                self.assertIn(s['provider'],collector.LICENSES)
                with self.assertRaises((ValueError,KeyError,TypeError)):
                    collector.pack(s,b'[]')

    def test_calendar_conflicts(self):
        series={'Q1':'League'}
        def row(day):
            values={'series':'http://www.wikidata.org/entity/Q1','event':'http://www.wikidata.org/entity/Q2',
                    'eventLabel':'League cup','start':day,'winner':'http://www.wikidata.org/entity/Q99','winnerLabel':'Team'}
            return {k:{'value':v} for k,v in values.items()}
        def read(rows):
            return open_data.calendar(json.dumps({'head':{'vars':list(row(''))+['end']},'results':{'bindings':rows}}),
                                      series,dt.date(2026,12,26))
        self.assertEqual(read([row('2027-01-01')])[0][4],'')
        self.assertEqual(read([row('2026-01-01'),row('2026-01-02')]),[])
        self.assertEqual(len(read([row('2026-02-02')]*2)),1)
