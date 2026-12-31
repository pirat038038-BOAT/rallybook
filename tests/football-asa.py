"""Offline MLS evidence and identity checks."""
import runpy, unittest
from collections import defaultdict
from types import SimpleNamespace
from pathlib import Path

asa=runpy.run_path(str(Path(__file__).resolve().parents[1]/'scripts/football-asa.py'))
stamp='2020-02-02T20:00:00+00:00'
names=['Los Angeles FC','Other']
birth='1995-01-01'
def registry():
    reg=SimpleNamespace(teams={'1':{'name':'LAFC','feeds':['usa.1']},'2':{'name':'Other','feeds':['usa.1']}},
            people={'50':{'name':'Peña','teams':['1'],'dob':birth}},births={'50':{birth}},
            games=[],logs=defaultdict(list),seen=set())
    reg.add=reg.games.append
    return reg

def sample():
    return dict(players={'P':['Pena',birth]},seasons={'2020':{'G':[stamp,names,[1,2],[1.41,.82],[['P',0,50,0,.2]]]}})

def report():
    return dict(aId='1',bId='2',id='123',feed='usa.1',day='2020-02-03',season='2020',start=stamp,score=[1,2])

class Tests(unittest.TestCase):
    def test_roles(self):
        reg=registry()
        asa['apply'](reg,sample())
        self.assertEqual(reg.games[0]['day'],'2020-02-03')
        self.assertEqual(reg.logs['50'],[[0,0,dict(role='played',asaPlayed=True,asaMinutes=50,xg=0,xa=.2)]])
        self.assertEqual(reg.games[0]['stats'],[dict(xg=1.41),dict(xg=.82)])
        self.assertTrue(reg.games[0]['source'].startswith(asa['BASE']))
    def test_existing(self):
        for role in ['starter','sub','unused','bench']:
            reg=registry()
            reg.games.append(report())
            reg.logs['50'].append([0,0,dict(role=role,minutes=45)])
            asa['apply'](reg,sample())
            self.assertEqual(len(reg.games),1)
            self.assertEqual(len(reg.logs['50']),1)
            row=reg.logs['50'][0][2]
            self.assertEqual((row['role'],row['minutes']),(role,45))
            self.assertEqual('xg' in row,role in ('starter','sub'))
    def test_ambiguous_or_conflicting(self):
        for key in ('score','birth','other_sport','alias','duplicate','incomplete','already_used'):
            reg=registry()
            g=report()
            reg.games.append(g)
            data=sample()
            if key=='score':g['score']=[1,0]
            if key=='birth':reg.people['50']['dob']='1998-01-01'
            if key=='other_sport':g['feed']='usa.open'
            if key=='alias':
                reg.people['rb-1']=dict(name='Pena')
                reg.logs['rb-1'].append([0,0,dict(role='sub')])
            if key=='duplicate':
                reg.people['51']=reg.people['50'];reg.births['51']={birth}
            if key=='incomplete':reg.births['50'].add('1996-12-01')
            if key=='already_used':
                reg.games.clear()
                reg.seen.add('asa-G')
            asa['apply'](reg,data)
            self.assertFalse(reg.logs.get('50'),key)
    def test_does_not_speculate(self):
        g=dict(game_id='X',home_team_id='1',away_team_id='2',season_name=2020,
               status='FullTime',home_score=1,away_score=2,date_time_utc='2020-02-02 20:00:00 UTC')
        stats=[dict(game_id='X',team_id=str(i),goals_for=i,goals_against=3-i,
                    xgoals_for=i,xgoals_against=3-i)for i in [1,2]]
        data={'games':[g],'teams/xgoals':stats,'players/xgoals':[dict(game_id='X',player_id='P',team_id='1',minutes_played=0)]}
        def read():
            return asa['read_season'](lambda key,*args:data[key],2020,{'1':names[0],'2':names[1]},{'P'})
        self.assertEqual(read()['X'][-1],[])
        stats[0]['xgoals_for']=4
        self.assertEqual(read(),{})
        data['players/xgoals']*=2
        with self.assertRaises(ValueError):read()

if __name__=='__main__':unittest.main()
