"""Offline checks for the athlete projection and roster-only boundaries."""
from pathlib import Path
import runpy
import unittest

m=runpy.run_path(str(Path(__file__).with_name('athletes.py')))

class AthleteTests(unittest.TestCase):
    def test_roster_only(self):
        self.assertEqual(m['starter']({'starter':False}),'b')
        self.assertEqual(m['starter']({'starter':True,'dnp':True}),'d')
        self.assertEqual(m['starter']({'starter':False,'subIn':True}),'p')
        self.assertEqual(m['starter']({'starter':True}),'s')
        self.assertEqual(m['starter']({'name':'a'}),'r')
    def test_incomplete_events(self):
        stats=['goals','assists']
        doc={'ft':[1,0],'events':[]}
        self.assertEqual(m['numbers']('FB',{'name':'a'},doc,0,stats),[])
        doc['events']=[{'name':'b','side':0,'type':'goal','other':'a'}]
        self.assertEqual(m['numbers']('FB',{'name':'a'},doc,0,stats),[0,1])
        self.assertEqual(m['numbers']('FB',{'name':'b'},doc,0,stats),[1])
    def test_roster_age(self):
        self.assertEqual(m['iso']('2004-02-29T00:00:00Z'),'2004-02-29')
        self.assertEqual(m['iso']('2005-02-29'),'')
        self.assertEqual(m['iso']('1998'),'')
    def test_rugby_bench(self):
        people={};games=[]
        game=dict(id='m1',a='Home',b='Away',date='2025-03-21',provider='test',competition='league',status='completed',
                  lineups=[['alpha','beta'],['gamma']],lineupStarters=[1,1])
        m['squads']('RG',{'matches':[game]},[],people,games,{})
        self.assertEqual(people['beta','Home']['x'],[[0,0,'r']])
        self.assertEqual(people['gamma','Away']['x'],[[0,1,'s']])

if __name__=='__main__':unittest.main()
