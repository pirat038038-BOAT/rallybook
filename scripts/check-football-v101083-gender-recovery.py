import copy
import datetime as dt
import pathlib
import runpy
import unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
M=runpy.run_path(str(ROOT/'scripts/football-v109-hourly-metadata.py'))
S=runpy.run_path(str(ROOT/'scripts/scores24-sports.py'))
class Recovery(unittest.TestCase):
    def setUp(self):
        self.day='2026-12-10'
        self.now=dt.datetime.fromisoformat(self.day+'T12:00:00+07:00')
    def row(self,country='Germany',title='Bundesliga'):
        m=dict(id=123,slug='alpha-beta',matchDate=self.day+'T13:00:00+07:00',status={'name':'not started'},teams=[{'id':11,'name':'Alpha FC'},{'id':22,'name':'Beta FC'}])
        slug={'UEFA Conference League':'uefa-europa-conference-league','Copa del Rey':'spain-copa-del-rey'}.get(title,'example-league')
        return S['normalize'](m,dict(name=title,slug=slug,country={'name':country}),'football',self.now.isoformat())
    def apply(self,row):
        return M['apply']([row],self.day,self.now)
    def test_exact_scopes(self):
        for (country,title),code in M['R']['GENDER_SCORES24_ADDITIONAL'].items():
            r=self.row(country,title);self.assertFalse(r.get('gender'))
            self.assertEqual(self.apply(r)['appliedByField'],{'gender':1})
            self.assertEqual(r['gender'],'men')
            self.assertEqual(r['fieldEvidence']['gender']['leagueCode'],code)
            self.assertNotIn('standings',r)
            self.assertEqual(self.apply(r)['appliedCells'],0)
    def test_invalid_scope(self):
        base=self.row();ctx=base['sourceContexts'][0]
        for patch in ({'country':'Elsewhere'},{'competition':'Bundesliga Women'},{'a':'Alpha U19'},{'a':'Alpha 4x4'},{'countryBasis':'venue'},{'kickoffConfirmed':False},{'sourceConflicts':True},{'sourceContexts':[{**ctx,'providerMatchId':'456'}]},{'sourceContexts':[{**ctx,'sourceTeamIds':['22','11']}]},{'sourceContexts':[{**ctx,'leagueName':'Different league'}]},{'sourceContexts':[ctx,{**ctx,'leagueSlug':'other','tableKey':'Scores24|football|other'}]}):
            r={**copy.deepcopy(base),**patch};self.assertEqual(self.apply(r)['appliedCells'],0,patch)
            self.assertFalse(r.get('gender'),patch)
    def test_saudi(self):
        row={**self.row(),'provider':'Betapilive','id':'betapilive-football-xyz','source':'https://stats.betapilive.com/football/match/alpha-beta-xyz','country':'Saudi Arabia','competition':'Saudi Arabia. Saudi Professional League'}
        bad={**row,'source':'https://example.com/football/match/alpha-beta-xyz'}
        self.assertEqual(self.apply(bad)['appliedCells'],0)
        self.assertEqual(self.apply(row)['appliedCells'],1)
        self.assertEqual(row['gender'],'men')
    def test_existing_and_duplicate(self):
        r=self.row();r['gender']='women'
        self.assertEqual(self.apply(r)['appliedCells'],0)
        self.assertEqual(r['gender'],'women')
        r=self.row()
        self.assertEqual(M['apply']([r,copy.deepcopy(r)],self.day,self.now)['appliedCells'],0)
    def test_native_football_fields(self):
        base=dict(id=123,slug='alpha-beta',matchDate=self.day+'T13:00:00+07:00',
                  status={'name':'not started'},teams=[{'id':11,'name':'Alpha FC'},{'id':22,'name':'Beta FC'}])
        league=dict(name='Unclassified League',slug='example-league',country={'name':'Test'})
        def normalize(match=None,scope=None):
            return S['normalize']({**copy.deepcopy(base),**(match or {})},{**league,**(scope or {})},'football',self.now.isoformat())
        for value,expected in [('male','men'),('female','women'),('mixed','mixed')]:
            r=normalize({'gender':value})
            self.assertEqual(r['gender'],expected)
            self.assertEqual(r['fieldEvidence']['gender']['sourceTeamIds'],['11','22'])
            self.assertEqual(M['R']['proof'](r,'gender'),r['fieldEvidence']['gender'])
        self.assertEqual(normalize(scope={'name':"Women's U19 League"})['gender'],'women')
        self.assertEqual(normalize({'teams':[{**t,'gender':'female'} for t in base['teams']]})['gender'],'women')
        self.assertFalse(normalize({'gender':1})['gender'])
        self.assertFalse(normalize({'teams':[{**base['teams'][0],'gender':'female'},base['teams'][1]]})['gender'])
        self.assertFalse(normalize({'gender':'male'}, {'name':'Simulated Football'})['gender'])
        for match,scope in [({'gender':'male'},{'gender':'female'}),
                            ({'gender':'male'},{'name':"Women's League"}),
                            ({'teams':[{**base['teams'][0],'gender':'male'},{**base['teams'][1],'gender':'female'}]},{}),
                            ({'gender':'female'},{'name':"Men's League"})]:
            r=normalize(match,scope)
            self.assertTrue(r['genderConflict'])
            self.assertFalse(r['gender'])
            self.assertEqual(self.apply(r)['appliedCells'],0)
        r=normalize({'gender':'female'})
        other={**r,'id':'betapilive-football-other','provider':'Betapilive','source':'https://stats.betapilive.com/football/match/alpha-beta-other','gender':'','fieldEvidence':{}}
        self.assertEqual(M['R']['recover']([r,other],self.now)['gender'],1)
        self.assertEqual(other['gender'],'women')
        self.assertIsNone(M['R']['proof'](other,'gender'))
        refresh=runpy.run_path(str(ROOT/'scripts/refresh-sports-daily.py'))
        conflict=normalize({'gender':'male'},{'gender':'female'})
        merged=refresh['deduplicate']([conflict,{**other,'gender':'women'}])
        self.assertEqual(len(merged),1)
        self.assertTrue(merged[0]['genderConflict'])
        self.assertFalse(merged[0]['gender'])
        conflict=normalize({'gender':'male'},{'name':"Women's League"})
        conflict['gender']='men'
        M['R']['clean_evidence'](conflict)
        self.assertFalse(conflict['gender'])
        audit=M['P']['A']['measure']([conflict],{},self.day,self.now)
        self.assertEqual(audit['columns']['gender']['available'],0)
if __name__=='__main__':unittest.main()
