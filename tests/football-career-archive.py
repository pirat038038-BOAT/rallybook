"""Offline regression tests for rotating historical discovery and incremental publication."""
import datetime as dt
import gzip
import json
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
from unittest import TestCase, main
from unittest.mock import patch
from urllib.error import HTTPError

ROOT=Path(__file__).resolve().parents[1]
games=runpy.run_path(str(ROOT/'scripts/football-career-games.py'))
archive=games['HISTORY']
refresh=games['refresh']
fixture=runpy.run_path(str(ROOT/'tests/football-career-games.py'))['example']
rosters=archive['CLUB_SEASONS']
now=dt.datetime.now(dt.timezone.utc)
def gz(d):
    return gzip.compress(json.dumps(d).encode(),mtime=0)


def summary(k,year):
    row=fixture()
    h=row['header']
    h['id']=str(k)
    h['league']['slug']='den.1'
    h['season']['year']=year
    h['competitions'][0].update(id=str(k),date=f'{year}-09-01T15:00Z')
    return row


class Tests(TestCase):
    def test_japan_transition(self):
        verify=games['check_edition']
        with patch.dict(verify.__globals__,stamp=dt.datetime.fromisoformat):
            with self.assertRaises(ValueError):
                verify('jpn.1',2026,'2026-05-24')
            verify('jpn.1',2026,'2026-08-16')
            verify('jpn.1',2026,'2027-03-20')
            verify('jpn.1',2025,'2025-05-24')

    def test_roster_rollover(self):
        import io
        refresh_roster=runpy.run_path(str(ROOT/'scripts/football-career-rosters.py'))['refresh']
        edition=now.year
        old=f'usa.1/364/{edition-1}'
        new=f'usa.1/364/{edition}'
        prior={'checked':'2022-01-01','players':{'500':['Player',[17]]}}
        files={rosters:gz({old:prior}),'data/athletes/rosters.json.gz':gz({'soccer/usa.1/teams/364':[None,edition-1]})}
        def get(req,timeout):
            body={'season':{'displayName':'US','year':int(req.full_url.split('=')[-1])},'team':{'id':364,'displayName':'Club'},
                  'athletes':[{'id':i,'displayName':'Player'} for i in range(500,512)]}
            return io.BytesIO(json.dumps(body).encode())
        with patch.dict(refresh_roster.__globals__,urlopen=get):
            updates=refresh_roster(files.get)
            result=json.loads(gzip.decompress(updates[rosters]))
            self.assertEqual(result[old],prior)
            self.assertIn(new,result)
            files.update(updates)
            self.assertEqual(refresh_roster(files.get),{})

    def test_targets(self):
        register={'den.1/364/2023':{},'jpn.1/1/2025':{},'../bad/7/2020':{}}
        recent={'teams':{'soccer/arg.1|5':{'feed':'soccer/arg.1','teamId':'5'}}}
        jobs,clubs=archive['targets'](register,recent,dt.date(2026,9,1),games['calendar'])
        self.assertEqual(len(clubs),3)
        self.assertIn(('den.1','364',2023),jobs)
        self.assertIn(('arg.1','5',2026),jobs)
        state={}
        first=list(archive['selection'](jobs,clubs,{},state))
        self.assertIn(('den.1','364',2025),first)
        second=list(archive['selection'](jobs,clubs,state,{}))
        self.assertNotEqual(first,second)
        self.assertFalse(archive['valid_slug']('some.host/../1'))
        self.assertEqual(games['season_label']('nor.1',2025),'2025')
        self.assertEqual(games['season_label']('jpn.1',2026),'2026/27')

    def test_append_and_rollover(self):
        src={}
        with patch.dict(archive['append'].__globals__,MAX_ROWS=2),TemporaryDirectory() as folder:
            for i in range(1,6):
                index=archive['checked_index'](games['read'](src.get,archive['INDEX']))
                g={'id':str(i),'start':'2024-04-01T13:00Z'}
                if i==4:old=src[archive['part'](0)]
                src.update(archive['append'](src.get,index,{str(i):g},games['packed']))
            self.assertEqual(old,src[archive['part'](0)])
            for key,raw in src.items():
                (Path(folder)/Path(key).name).write_bytes(raw)
            result=list(archive['rows'](Path(folder)))
            self.assertEqual(len(result),5)
            with self.assertRaises(ValueError):
                archive['append'](src.get,index,{'1':result[0]},games['packed'])
            (Path(folder)/Path(archive['part'](0)).name).write_bytes(b'corrupt')
            with self.assertRaises(ValueError):
                list(archive['rows'](Path(folder)))

    def test_capacity_continuation_contradiction_and_backoff(self):
        # Existing immutable archive plus a provider which only has older fixtures.
        src={games['FILE']:gz({'schema':1,'games':[{'id':str(i),'feed':'eng.1'} for i in range(1,6001)]}),
             rosters:gz({'den.1/364/2023':{}})}
        def season(feed,tid,year):
            if year==2023:
                for k in range(8000,8030):
                    yield str(k),[feed,'2023-09-01T15:00Z','364',1,'359',0]
        calls=[]
        def fetch(url):
            mid=url.split('=')[-1]
            calls.append(mid)
            return json.dumps(summary(mid,2023 if mid!='8001' else 2022)).encode()
        with patch.dict(refresh.__globals__,scheduled=lambda *_:[],team_season=season,fetch=fetch):
            changes=refresh(src.get)
            self.assertNotIn(games['FILE'],changes)
            src.update(changes)
            checkpoint=json.loads(src[games['CHECKPOINT']])
            self.assertEqual(len(calls),24)
            self.assertEqual(checkpoint['last']['added'],23)
            self.assertEqual(len(checkpoint['pending']),6)
            self.assertIn('8001',checkpoint['failed'])
            self.assertEqual(refresh(src.get),{})
            checkpoint['next']=0
            src[games['CHECKPOINT']]=json.dumps(checkpoint).encode()
            def blocked(u):
                raise HTTPError(u,429,'',{'Retry-After':'86400'},None)
            with patch.dict(refresh.__globals__,fetch=blocked):
                later=refresh(src.get)
                backoff=json.loads(later[games['CHECKPOINT']])
                self.assertGreaterEqual(backoff['next'],int(now.timestamp())+86400)
                self.assertEqual(backoff['pending'],checkpoint['pending'])
                self.assertNotIn(archive['INDEX'],later)
            src.update(refresh(src.get))
            self.assertEqual(len(calls),30)
            self.assertEqual(len(games['read'](src.get,archive['INDEX'])['ids']),29)

    def test_deadline_preserves_progress(self):
        state={}
        jobs=[('arg.1','1',2024),('arg.1','2',2024),('arg.1','3',2024)]
        def poll(feed,tid,year):
            return [] if tid=='1' else None
        archive['history_jobs'](jobs,[],{},state,poll,set(),{},0,(ValueError,),HTTPError)
        self.assertEqual(state['historical'],1)
        self.assertEqual(next(archive['selection'](jobs,[],state,{})),jobs[1])

    def test_conflict(self):
        item=['fra.2','2024-01-22T15:00Z','364',1,'359',0]
        candidate=['fra.2','2024-01-22T15:00Z','364',0,'359',0]
        state={}
        pending=archive['history_jobs']([],[],{'pending':{'9000':[item,2023]}},state,None,
                                        set(),{'9000':candidate},0,(ValueError,),HTTPError)
        self.assertEqual(pending,{})
        self.assertIn('9000',state['conflicts'])


if __name__=='__main__':
    main()
