import datetime as dt
import pathlib
import runpy
import unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
M=runpy.run_path(str(ROOT/'scripts/football-v101062-native-odds-evidence.py'))
A=runpy.run_path(str(ROOT/'scripts/build-odds-history.py'))
class Evidence(unittest.TestCase):
    def setUp(self):
        self.day='2026-12-10'
        self.now=dt.datetime.fromisoformat(self.day+'T12:00:00+07:00')
        source='https://scores24.live/en/soccer/m-test-match'
        self.row=dict(id='scores24-football-101',provider='Scores24',date=self.day,status='scheduled',
            start=self.day+'T20:00:00+07:00',a='Alpha',b='Beta',aId='11',bId='22',source=source,
            sourceContexts=[dict(provider='Scores24',providerMatchId='101',teamIds=['11','22'],sourceTeamIds=['11','22'],source=source)])
        self.q=dict(provider='Scores24',source=source,sourceMatchId='101',identityVerified=True,
            teamIds=['11','22'],sourceTeamIds=['11','22'],market='match_winner',sameBookmaker=True,
            phase='source_display',stage='prematch',period='match',observationBasis='market_polled_at',
            checkedAt=self.day+'T11:30:00+07:00',sides=[dict(price=2.1,bookmaker='Book'),dict(price=3,bookmaker='Book')],
            draw=3.2,drawBookmaker='Book')
    def test_validation(self):
        status=M['quote_status']
        self.assertEqual(status(self.row,self.q,self.now),'verified_fresh')
        for patch,reason in [({'stage':None},'explicit_stage_or_basis_missing'),({'drawBookmaker':'Other'},'unnamed_or_mixed_book'),
            ({'sourceMatchId':'102'},'native_binding_missing'),({'teamIds':['22','11']},'native_binding_missing'),
            ({'checkedAt':self.day+'T13:00:00+07:00'},'invalid_clock'),({'phase':'close'},'non_current_or_wrong_stage'),
            ({'identityVerified':False},'disputed'),({'draw':None},'incomplete_1x2')]:
            self.assertEqual(status(self.row,dict(self.q,**patch),self.now),reason,patch)
        self.assertEqual(status(self.row,dict(self.q,checkedAt=self.day+'T09:00:00+07:00'),self.now),'verified_stale')
    def test_audit(self):
        self.row['priceQuotes']=[self.q]
        board=dict(sport='football',date=self.day,matches=[self.row])
        archive=dict(sport='football',date=self.day,records=[dict(matchId=self.row['id'],provider='Scores24',market='1x2')])
        d=M['audit'](board,archive,self.day,self.now)
        self.assertEqual(d['missingDailyFresh'],1)
        self.assertEqual(d['byProvider']['Scores24']['fixturesWithVerifiedFreshOffer'],1)
        self.assertEqual(d['canonicalWrites'],0)
    def test_archive_proof(self):
        proof=A['football_archive_evidence'](self.row,self.q)
        self.assertEqual(proof['sourceMatchId'],'101')
        self.assertEqual(proof['teamIds'],['11','22'])
        self.assertIs(proof['identityVerified'],True)
        self.assertEqual(A['football_archive_evidence'](self.row,{'provider':'ESPN'}),{})
        self.assertIs(A['football_archive_evidence'](self.row,dict(self.q,rowBinding={'id':'wrong'}))['identityVerified'],False)
if __name__=='__main__':unittest.main()
