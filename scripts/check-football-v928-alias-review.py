import datetime as dt,pathlib,runpy,unittest
M=runpy.run_path(str(pathlib.Path(__file__).with_name('football-v928-alias-review.py')))
class AliasReview(unittest.TestCase):
    def setUp(self):
        self.before=dt.date(2026,12,8)
        I=M['L']['AUDIT']['IMPORT']
        fixture={'date':'2026-08-21','team1':'Arsenal FC','team2':'Chelsea FC','score':{'ft':[2,1],'ht':[1,0]}}
        self.doc=I['snapshot']('a'*40,{f:{'name':'Test','matches':[fixture]} for f in I['FILES']})
        self.row=dict(id='espn-football-42',provider='ESPN',status='completed',gender='men',a='Arsenal',b='Chelsea',aId='11',bId='22',start='2026-08-21T20:00:00Z',date='2026-08-22',score=['2','1'],competition='English Premier League',tableKeys=['ESPN|soccer/eng.1|2026'],source='https://www.espn.com/')
    def check(self,rows):
        return M['review']([self.doc],rows,self.before)
    def test_alias_review_only(self):
        r=self.check([self.row])
        self.assertEqual(r['counts']['aliasReviewCandidate'],1)
        self.assertEqual(r['counts']['candidateWithHT'],1)
        self.assertFalse(r['canonicalImport'])
        self.assertFalse(r['teamIdentityVerified'])
        self.assertEqual(self.check([{**self.row,'score':[3,1]}])['counts']['scoreMismatch'],1)
        self.assertEqual(self.check([{**self.row,'a':'Chelsea','b':'Arsenal'}])['counts']['noAliasDateMatch'],1)
    def test_collision_and_duplicate(self):
        idx=M['alias_index']('en.1',['Arsenal FC','Arsenal'])
        self.assertEqual(len(idx['arsenal']),2)
        r=self.check([self.row,{**self.row,'id':'espn-football-43','a':'Arsenal FC','b':'Chelsea FC'}])
        self.assertEqual(r['counts']['ambiguousTarget'],2)
        self.assertEqual(self.check([self.row,self.row])['counts']['ambiguousCanonical'],2)
    def test_scope(self):
        r=self.check([{**self.row,'competition':'English League Championship','tableKeys':['ESPN|soccer/eng.2|2026']}])
        self.assertEqual(r['counts']['noAliasDateMatch'],1)
if __name__=='__main__':unittest.main()
