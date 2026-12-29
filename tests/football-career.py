"""Offline football identity, coverage and participation regression cases."""
import unittest,runpy,json,gzip,datetime
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
career=runpy.run_path(str(ROOT/'scripts/stage-football-career.py'))
roster=runpy.run_path(str(ROOT/'scripts/football-career-rosters.py'))
class Tests(unittest.TestCase):
    def test_wrong_club_season(self):
        d=dict(team=dict(id='7',displayName='A',seasonSummary='2026-27'),season=dict(year=2024,displayName='2024-25'),
               athletes=[dict(id=str(i),displayName='P'+str(i))for i in range(1,12)])
        with self.assertRaises(ValueError):roster['parse'](d,'7',2024)
    def test_no_roster_apps(self):
        r=career['Registry']()
        r.team('7','A','eng.1');r.person('23','P','7')
        self.assertEqual(len(r.logs),0)
    def test_no_cross_match_dupes(self):
        r=career['Registry']()
        g=dict(id='123',day='2026-01-01',a='A',aId='1',b='B',bId='2',score=[1,0],
               players=[dict(id='7',name='P',teamId='2',role='unused'),dict(id='8',name='Q',teamId='3',role='starter')])
        r.add(dict(g));r.add(dict(g))
        self.assertEqual(len(r.games),1)
        self.assertEqual(r.logs['7'],[[0,1,dict(role='unused')]])
        self.assertNotIn('8',r.logs)
    def test_roster_id_season(self):
        d=dict(team=dict(id='7',displayName='A'),season=dict(year=2026,displayName='Premier League'),
               athletes=[dict(id=str(i),displayName='P'+str(i))for i in range(1,12)])
        self.assertEqual(len(roster['parse'](d,'7',2026)['players']),11)
        for t,y in [('8',2026),('7',2025)]:
            with self.assertRaises(ValueError):roster['parse'](d,t,y)
        d['athletes'].append(d['athletes'][0])
        with self.assertRaises(ValueError):roster['parse'](d,'7',2026)
    def test_no_expired_data_replaced_on_backoff(self):
        data={'data/football-profiles/rosters.json.gz':gzip.compress(b'{}'),'data/sports-source-backoff.json':b'{"site.api.espn.com":{"retryAfter":9999999999}}'}
        self.assertEqual(roster['refresh'](data.get),{})
    def test_timezone_and_unreported_goals(self):
        self.assertEqual(career['bangkok']('2026-12-31T22:05Z'),'2027-01-01')
        self.assertEqual(career['career_stats']([4,0,None,1]),dict(apps=4,subs=0,assists=1))
        self.assertIsNone(career['unique']({'a','b'}))
    def test_shootout(self):
        fn=career['event_in_play']
        e=dict(scoringPlay=True,type='Penalty - Scored',penaltyKick=True,clock="120'")
        self.assertFalse(fn(e,'FT-Pens'))
        self.assertTrue(fn(e,'AET'))
        self.assertTrue(fn(dict(e,clock="27'"),'FT-Pens'))
    def test_namesakes(self):
        r=career['Registry']()
        for j in ['7','9']:
            r.add(dict(id=j,aId=j,bId='1',a='team '+j,b='opponent',day='2025-01-01',score=[1,0],
                players=[dict(id='300',name='A B',teamId=j,role='starter',goals=2)]))
        r.totals['300'].append(['7'])
        r.disambiguate()
        self.assertEqual(r.people['300']['teams'],['7'])
        self.assertEqual(len(r.logs['300']),1)
        self.assertNotIn('goals',r.logs['300'][0][2])
        self.assertEqual(len(r.logs),2)
    def test_timed_goal_evidence(self):
        rg=career['Registry']()
        players=[dict(id='a',name='A',teamId='1',role='starter',events=[dict(type='goal'),dict(type='penalty')]),
                 dict(id='b',name='B',teamId='1',role='sub',events=[dict(type='own')]),
                 dict(id='c',name='C',teamId='2',role='starter')]
        rg.add(dict(id='f1',aId='1',bId='2',a='home',b='away',day='2026-03-03',score=[2,1],players=players))
        self.assertEqual(rg.logs['a'][0][2]['goals'],2)
        for person in ('b','c'):
            self.assertNotIn('goals',rg.logs[person][0][2])
    def test_partial_sheet(self):
        role=career['lineup_role']
        missing={'starter':False,'pos':'SUB'}
        self.assertEqual(role(missing,False,[]),'listed')
        self.assertEqual(role(missing,True,[]),'bench')
        self.assertEqual(role(dict(missing,out=77),False,[]),'played')
        self.assertEqual(role(missing,False,[{'type':'goal'}]),'played')
        self.assertEqual(role(missing,True,[{'type':'goal'}]),'sub')
        self.assertEqual(role(dict(missing,subIn=True),False,[]),'sub')
        self.assertEqual(role(dict(missing,dnp=True),False,[]),'unused')
    def test_sources(self):
        rg=career['Registry']()
        rg.rosters()
        self.assertEqual(rg.teams['364']['name'],'Liverpool')
        self.assertNotEqual(rg.clubs['eng.w.1','liverpool'],rg.clubs['eng.1','liverpool'])
        self.assertEqual(rg.births['274632'],{'2002-05-16'})
        self.assertFalse(rg.logs)
if __name__=='__main__':unittest.main()
