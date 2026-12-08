import datetime as dt
import pathlib,runpy,unittest
M=runpy.run_path(str(pathlib.Path(__file__).with_name('football-v919-history-linkage.py')))
class Linkage(unittest.TestCase):
    def setUp(self):
        self.before=dt.date(2026,12,8)
        I=M['AUDIT']['IMPORT']
        fixture={'date':'2026-08-21','team1':'Team A','team2':'Team B','score':{'ft':[2,1],'ht':[1,0]}}
        self.doc=I['snapshot']('a'*40,{f:{'name':'Test','matches':[fixture]} for f in I['FILES']})
        self.row=dict(id='espn-football-42',provider='ESPN',status='completed',gender='men',a='Team A',b='Team B',aId='11',bId='22',start='2026-08-21T20:00:00Z',date='2026-08-22',score=['2','1'],competition='English Premier League',tableKeys=['ESPN|soccer/eng.1|2026'],source='https://www.espn.com/')
    def check(self,rows):
        return M['review']([self.doc],rows,self.before)
    def test_local_date_and_exact_order(self):
        r=self.check([self.row])
        self.assertEqual(r['counts']['reviewCandidate'],1)
        self.assertEqual(r['counts']['candidateWithHT'],1)
        self.assertFalse(r['canonicalImport'])
        self.assertFalse(r['kickoffTimezoneVerified'])
        self.assertEqual(self.check([{**self.row,'a':'Team B','b':'Team A'}])['counts']['noExactSourceNamesAndDate'],1)
    def test_reject(self):
        for patch in ({'gender':'women'},{'sourceConflicts':True},{'tableKeys':['ESPN|soccer/ita.1|2026']},{'date':'2026-08-21'},{'aId':'22'},{'status':'scheduled'}):
            self.assertEqual(self.check([{**self.row,**patch}])['counts'],{})
        self.assertEqual(self.check([{**self.row,'score':[3,1]}])['counts']['scoreMismatch'],1)
        self.assertEqual(self.check([self.row,self.row])['counts']['ambiguousCanonical'],2)
if __name__=='__main__':unittest.main()
