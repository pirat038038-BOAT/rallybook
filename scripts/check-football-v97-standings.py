"""Offline regression for approved football standings recovery."""
import copy
import datetime as dt
import pathlib
import runpy
import unittest

ROOT=pathlib.Path(__file__).resolve().parents[1]
P=runpy.run_path(str(ROOT/'scripts/football-published-standings.py'))['project']

class Standings(unittest.TestCase):
    def setUp(self):
        self.day='2026-12-08'
        self.now=dt.datetime.fromisoformat('2026-12-08T12:00:00+00:00')
        self.checked='2026-12-08T11:00:00+00:00'
        self.row=dict(id='betapilive-football-1',provider='Betapilive',country='Italy',
                      competition='Italy. Serie B',a='Carrarese',b='Pisa',
                      aId='11',bId='22',start='2026-12-08T14:00:00+00:00',time='21:00',date=self.day)
        self.a=dict(rank=8,played=15,wins=7,draws=1,losses=7,points=22)
        self.b=dict(rank=6,played=15,wins=6,draws=5,losses=4,points=23)
        self.source=dict(time='21:00',competition='Italian Serie B',a='Carrarese',b='Pisa',
                         checkedAt=self.checked,standings=dict(season='2026/27',checkedAt=self.checked,a=self.a,b=self.b))
        self.board=dict(provider='SportAPI.ai',enabled=True,checkedAt=self.checked,
                        days={self.day:dict(window='complete',sourceCheckedAt={self.day:self.checked},matches=[self.source])})

    def run_projection(self,row=None):
        return P([self.row if row is None else row],self.day,self.board,{},self.now)

    def test_new_scope_and_points_only_gap(self):
        self.row['standings']=[{k:v for k,v in s.items() if k!='points'} for s in (self.a,self.b)]
        before=copy.deepcopy(self.row)
        result=self.run_projection()[self.row['id']]['standings']
        self.assertEqual([s['points'] for s in result],[22,23])
        self.assertEqual(before,self.row)
        self.row['standings']=[self.a,self.b]
        self.assertEqual(self.run_projection(),{})

    def test_conflicting_points_and_scope(self):
        self.row['standings']=[{'points':99},None]
        self.assertEqual(self.run_projection(),{})
        self.row.pop('standings')
        for patch in ({'country':'Brazil'},{'competition':'Serie B','country':''},{'gender':'women'},{'a':'Wrong team'},{'kickoffConfirmed':False}):
            self.assertEqual(self.run_projection({**self.row,**patch}),{})

    def test_duplicate_rank_and_partial_board(self):
        self.source['standings']['b']={**self.b,'rank':8}
        self.assertEqual(self.run_projection(),{})
        self.source['standings']['b']=self.b
        self.board['days'][self.day]['window']='partial'
        self.assertEqual(self.run_projection(),{})

    def test_la_liga_scope(self):
        self.row.update(country='Spain',competition='Spain. La Liga')
        self.source['competition']='Spanish La Liga'
        self.assertIn(self.row['id'],self.run_projection())

    def test_expanded_country_scopes(self):
        for source,country,label in (
            ('Portuguese Primeira Liga','Portugal','Portugal. Primeira Liga'),
            ('Norwegian Eliteserien','Norway','Norway. Eliteserien'),
            ('Indian Super League','India','India. Super League'),
            ('Nigerian Premier League','Nigeria','Nigeria. Premier League'),
            ('Turkish Super Lig','Turkey','Turkey. Super Lig')):
            self.source['competition']=source
            self.row.update(country=country,countryBasis='league',competition=label)
            self.assertIn(self.row['id'],self.run_projection())
            for patch in ({'country':''},{'countryBasis':'venue'},{'aId':'22'},{'aId':'unknown'},{'supplemental':True},{'gender':'women'}):
                self.assertEqual(self.run_projection({**self.row,**patch}),{})
            self.assertEqual(self.run_projection({**self.row,'a':self.row['b'],'b':self.row['a']}),{})

    def test_expanded_no_stale_cache(self):
        self.source['competition']='Indian Super League'
        self.row.update(country='India',countryBasis='league',competition='India. Super League')
        old=self.run_projection()
        self.assertIn(self.row['id'],old)
        self.board['days'][self.day]['window']='partial'
        self.assertEqual(P([self.row],self.day,self.board,old,self.now),{})

    def test_multiple_expanded_fixtures_and_english_source_scope(self):
        self.row.update(country='England',countryBasis='league',competition='England. Premier League')
        self.source['competition']='Premier League'
        second={**self.row,'id':'betapilive-football-2','competition':'England. League One','a':'Third Team','b':'Fourth Team','aId':'33','bId':'44'}
        donor={**self.source,'competition':'League One','a':second['a'],'b':second['b']}
        self.board['days'][self.day]['matches'].append(donor)
        result=P([self.row,second],self.day,self.board,{},self.now)
        self.assertEqual(set(result),{self.row['id'],second['id']})
        self.assertEqual(result[self.row['id']]['standings'][0]['scope'],'English Premier League')
        self.assertEqual(result[second['id']]['standings'][0]['scope'],'English League One')
        for patch in ({'country':'Russia'},{'country':''},{'competition':'Premier League'},{'gender':'women'}):
            self.assertEqual(P([{**self.row,**patch}],self.day,self.board,{},self.now),{})
        self.row['competition']='England. League Two'
        self.source['competition']='League Two'
        self.assertIn(self.row['id'],self.run_projection())

    def test_turkish_scope_country_and_competition(self):
        self.source['competition']='Turkish Super Lig'
        self.row.update(country='Türkiye',countryBasis='league',competition='Türkiye. Süper Lig')
        self.assertEqual(self.run_projection()[self.row['id']]['standings'][0]['scope'],'Turkish Super Lig')
        for patch in ({'country':'Greece'},{'competition':'Turkey. 1. Lig'},{'competition':'Turkey. Super Lig Women'},{'competition':'Super Lig'},{'gender':'women'}):
            self.assertEqual(self.run_projection({**self.row,**patch}),{})

if __name__=='__main__':unittest.main()
