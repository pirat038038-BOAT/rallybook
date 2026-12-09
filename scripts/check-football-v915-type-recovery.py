"""Offline tests for evidence-bound football type recovery."""
import copy
import datetime as dt
import pathlib,runpy,unittest
M=runpy.run_path(str(pathlib.Path(__file__).with_name("football-daily-field-recovery.py")))
class Recovery(unittest.TestCase):
    def setUp(self):
        self.now=dt.datetime.fromisoformat("2026-12-08T22:00:00+07:00")
        self.row=dict(id="betapilive-football-42",provider="Betapilive",date="2026-12-08",time="23:00",start="2026-12-08T23:00:00+07:00",a="Roma",b="Bologna",aId="11",bId="22",country="Italy",countryBasis="league",competition="Italy. Serie A",source="https://example.org/fixture",checkedAt="2026-12-08T21:00:00+07:00")
    def test_exact_mapping(self):
        r=copy.deepcopy(self.row)
        self.assertEqual(M["recover_verified_competition_type"](r,self.now),2)
        self.assertEqual((r["gender"],r["discipline"]),("men","teams"))
        self.assertEqual(r["fieldEvidence"]["gender"]["leagueCode"],"ita.1")
        self.assertEqual(M["recover_verified_competition_type"](r,self.now),0)
    def test_not_guessed(self):
        for patch in ({"competition":"Unknown Cup"},{"a":"Roma Women"},{"b":"Bologna U19"},{"countryBasis":"venue"},{"provider":"ESPN","id":"espn-football-42"}):
            r={**self.row,**patch}
            self.assertEqual(M["recover_verified_competition_type"](r,self.now),1)
            self.assertNotIn("gender",r)
    def test_reject_invalid_identity(self):
        for patch in ({"aId":"22"},{"a":"TBD"},{"sourceConflicts":True},{"checkedAt":"2026-12-09T01:00:00+07:00"},{"kickoffConfirmed":False},{"supplemental":True}):
            r={**self.row,**patch}
            before=copy.deepcopy(r)
            self.assertEqual(M["recover_verified_competition_type"](r,self.now),0)
            self.assertEqual(r,before)
    def test_preserve_explicit_type(self):
        r={**self.row,"gender":"women","discipline":"teams"}
        self.assertEqual(M["recover_verified_competition_type"](r,self.now),0)
        self.assertEqual(r["gender"],"women")
    def test_extended_domestic_scope(self):
        for country,league,code in (('England','England. Premier League','eng.1'),('Portugal','Portugal. Primeira Liga','por.1'),('Netherlands','Netherlands. Eredivisie','ned.1'),('Germany','Germany. 2. Bundesliga','ger.2')):
            r={**self.row,'country':country,'competition':league}
            self.assertEqual(M['recover_verified_competition_type'](r,self.now),2)
            self.assertEqual(r['fieldEvidence']['gender']['leagueCode'],code)
            self.assertNotIn('standings',r)
    def test_espn_independent_league_title(self):
        source='https://www.espn.com/soccer/match/_/gameId/42'
        ctx={'provider':'ESPN','leagueSlug':'eng.1','feed':'soccer/eng.1','seasonYear':2026,'tableKey':'ESPN|soccer/eng.1|2026','teamIds':['11','22'],'source':source}
        base={**self.row,'provider':'ESPN','id':'espn-football-42','source':source,'competition':'English Premier League','sourceContexts':[ctx]}
        r=copy.deepcopy(base)
        self.assertEqual(M['recover_verified_competition_type'](r,self.now),2)
        self.assertEqual(r['gender'],'men')
        for patch in ({'competition':'Football'},{'competition':'English Women Super League'},{'sourceContexts':[{**ctx,'teamIds':['22','11']}]},{'sourceContexts':[{**ctx,'tableKey':'ESPN|soccer/eng.2|2026'}]},{'sourceContexts':[{**ctx,'source':'https://www.espn.com/other'}]},{'sourceContexts':[ctx,{**ctx,'tableEligible':False}]},{'a':'Team U19'}):
            r={**copy.deepcopy(base),**patch}
            M['recover_verified_competition_type'](r,self.now)
            self.assertNotIn('gender',r,patch)
    def test_v959_new_scopes(self):
        for country,league,code in (('Turkey','Turkey. Super Lig','tur.1'),('Poland','Poland. Ekstraklasa','pol.1'),('Scotland','Scotland. Championship','sco.2'),('Brazil','Brazil. Serie A','bra.1'),('Japan','Japan. J-League 2','jpn.2')):
            r={**self.row,'country':country,'competition':league}
            self.assertEqual(M['recover_verified_competition_type'](r,self.now),2)
            self.assertEqual(r['fieldEvidence']['gender']['leagueCode'],code)
            for patch in ({'country':'Other'},{'competition':league+' Women'},{'b':'Team U21'},{'countryBasis':'venue'}):
                bad={**self.row,'country':country,'competition':league,**patch}
                M['recover_verified_competition_type'](bad,self.now)
                self.assertNotIn('gender',bad,patch)
        source='https://www.espn.com/soccer/match/_/gameId/42'
        ctx={'provider':'ESPN','leagueSlug':'tur.1','feed':'soccer/tur.1','seasonYear':2026,'tableKey':'ESPN|soccer/tur.1|2026','teamIds':['11','22'],'source':source}
        r={**self.row,'provider':'ESPN','id':'espn-football-42','source':source,'competition':'Turkish Super Lig','sourceContexts':[ctx]}
        self.assertEqual(M['recover_verified_competition_type'](r,self.now),2)
        self.assertEqual(r['gender'],'men')
        bad={**self.row,'provider':'ESPN','id':'espn-football-42','source':source,'competition':'Super Lig','sourceContexts':[ctx]}
        M['recover_verified_competition_type'](bad,self.now)
        self.assertNotIn('gender',bad)
if __name__=="__main__":unittest.main()
