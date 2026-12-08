import datetime as dt,pathlib,runpy,unittest
M=runpy.run_path(str(pathlib.Path(__file__).with_name('football-v938-history-gap-diagnostic.py')))
class Diagnostic(unittest.TestCase):
    def setUp(self):
        self.before=dt.date(2026,12,8)
        I=M['L']['AUDIT']['IMPORT']
        fixture={'date':'2026-08-21','team1':'Arsenal FC','team2':'Chelsea FC','score':{'ft':[2,1],'ht':[1,0]}}
        self.doc=I['snapshot']('a'*40,{f:{'name':'Test','matches':[fixture]} for f in I['FILES']})
        self.row=dict(id='espn-football-42',provider='ESPN',status='completed',gender='men',a='Arsenal',b='Chelsea',aId='11',bId='22',start='2026-08-21T20:00:00Z',date='2026-08-22',score=['2','1'],competition='English Premier League',tableKeys=['ESPN|soccer/eng.1|2026'],source='https://www.espn.com/')
    def check(self,reason,**patch):
        r=M['diagnose']([self.doc],[{**self.row,**patch}],self.before)
        self.assertEqual(r['counts'],{reason:1})
        self.assertFalse(r['canonicalImport'])
        self.assertFalse(r['kickoffTimezoneVerified'])
    def test_gap_reasons(self):
        self.check('sameDayScoreAgreement')
        self.check('sameDayScoreConflict',score=[3,1])
        self.check('adjacentDateScoreAgreementReview',start='2026-08-22T20:00:00Z',date='2026-08-23')
        self.check('noSourceFixturesOnDate',start='2026-08-25T20:00:00Z',date='2026-08-26')
        self.check('unresolvedTeamNamesOnDate',a='Other Club')
        self.check('knownTeamsNoSameDayFixture',a='Chelsea',b='Arsenal')
    def test_duplicates(self):
        r=M['diagnose']([self.doc],[self.row,self.row],self.before)
        self.assertEqual(r['counts'],{'ambiguousCanonical':2})
if __name__=='__main__':unittest.main()
