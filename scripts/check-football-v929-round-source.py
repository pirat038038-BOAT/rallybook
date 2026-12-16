"""Offline explicit football source round tests."""
import pathlib,runpy,unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
E=runpy.run_path(str(ROOT/'scripts/expanded-sports.py'))
M=runpy.run_path(str(ROOT/'scripts/refresh-sports-daily.py'))
F=runpy.run_path(str(ROOT/'scripts/football-daily-field-recovery.py'))
class Round(unittest.TestCase):
    def test_explicit_labels(self):
        parse=E['football_explicit_round']
        for label,expected in [('Round 15','Round 15'),('Matchweek 7','Matchweek 7'),('Round of 16','Round of 16'),('Group stage matchday 5','Group stage matchday 5'),('Semifinals','Semi-finals')]:
            self.assertEqual(parse(label),expected)
        for label in ('League 2','2026/27','Week 2','Group 1','First leg','Round 0','Round 101','Round 4 and Round 5','Team A leads 2-1'):
            self.assertIsNone(parse(label),label)
        self.assertEqual(parse('League - Matchweek 15',True),'Matchweek 15')
        self.assertIsNone(parse('League Round 4 - Round 5',True))
    def test_native_stage(self):
        parse=E['beta_football_round'];title='League - Round 7'
        self.assertEqual(parse({'stage':{'title':title}},{'title':title},title),'Round 7')
        self.assertIsNone(parse({'stage':{'title':'Other'}},{'title':title},title))
        self.assertIsNone(parse({}, {'title':'League 2'},'League 2'))
    def test_espn(self):
        event={'id':'42','date':'2026-12-08T12:00:00Z','competitions':[{'status':{'type':{'state':'pre'}},'competitors':[{'id':'11','homeAway':'home','team':{'displayName':'Home'}},{'id':'12','homeAway':'away','team':{'displayName':'Away'}}]}]}
        c=event['competitions'][0]
        def normalize():return M['normalize'](event,'football','League','2026-12-08T10:00:00Z')
        c['series']={'title':'Quarter-finals'}
        self.assertEqual(normalize()['round'],'Quarter-finals')
        c['series']={'title':'Home leads 2-1'}
        self.assertNotIn('round',normalize())
        c['altGameNote']='League - Matchweek 5'
        self.assertEqual(normalize()['round'],'Matchweek 5')
        c['series']={'title':'Round 6'}
        r=normalize()
        self.assertTrue(r['roundConflict'])
        self.assertNotIn('round',r)
        self.assertIsNone(F['field_value']({**r,'round':'Round 5'},'round'))
    def test_scores24_match_round(self):
        S=runpy.run_path(str(ROOT/'scripts/scores24-sports.py'))
        m={'id':42,'slug':'home-away','matchDate':'2026-12-08T12:00:00Z',
           'teams':[{'id':11,'name':'Home'},{'id':12,'name':'Away'}],
           'status':{'name':'not started'}}
        league={'name':'League','slug':'league','country':{'name':'Test'}}
        def norm(patch=None,scope=None,stamp='2026-12-08T10:00:00Z'):
            return S['normalize']({**m,**(patch or {})},{**league,**(scope or {})},'football',stamp)
        for value,expected in [('Matchweek 15','Matchweek 15'),('Round of 128','Round of 128'),
                               ({'name':'Quarterfinals'},'Quarter-finals'),('Group stage matchday 5','Group stage matchday 5')]:
            r=norm({'round':value})
            self.assertEqual(r['round'],expected)
            self.assertEqual(r['roundBasis'],'explicit_native_match_round_fields')
            self.assertEqual(F['proof'](r,'round')['sourceMatchId'],'scores24-football-42')
        for value in (15,True,'League 2','2026/27','Round 0','Round 100','First leg',{'id':5},'Round 4 and Round 5'):
            self.assertNotIn('round',norm({'round':value}))
        self.assertNotIn('round',norm(scope={'name':'League - Matchweek 15','round':'Round 15'}))
        self.assertNotIn('round',norm({'round':'Round 5','roundName':5}))
        self.assertEqual(norm({'round':'Semifinals','roundName':'Semi-finals'})['round'],'Semi-finals')
        with self.assertRaises(ValueError):
            norm({'round':'Round 5','teams':[m['teams'][0],m['teams'][0]]})
        self.assertNotIn('round',norm({'round':'Round 5','teams':[m['teams'][0],{**m['teams'][0],'id':'11'}]}))
        self.assertNotIn('round',norm({'round':'Round 5'},stamp='invalid'))
        conflict=norm({'round':'Round 5','roundName':'Round 6'})
        self.assertTrue(conflict['roundConflict'])
        self.assertNotIn('round',conflict)
        source=norm({'round':'Round 5'})
        other={**norm(),'id':'espn-football-42','provider':'ESPN','source':'https://www.espn.com/soccer/match/_/gameId/42'}
        F['recover']([source,other])
        self.assertEqual(other['round'],'Round 5')
        self.assertEqual(other['fieldEvidence']['round']['sourceMatchId'],source['id'])
        # A later completed provider row must not erase a round conflict.
        earlier={**conflict,'id':'espn-football-42','provider':'ESPN','source':other['source']}
        complete={**source,'status':'completed','score':['1','0'],'winner':1}
        merged=M['deduplicate']([earlier,complete])
        self.assertEqual(len(merged),1)
        self.assertEqual(merged[0]['id'],complete['id'])
        self.assertTrue(merged[0]['roundConflict'])
        self.assertNotIn('round',merged[0])
        self.assertEqual(merged[0]['score'],['1','0'])
if __name__=='__main__':unittest.main()
