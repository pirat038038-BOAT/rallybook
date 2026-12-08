"""Offline previous-rank evidence regression."""
import copy
import datetime as dt
import pathlib
import runpy
import unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
F=runpy.run_path(str(ROOT/'scripts/team-match-form.py'))
class PreviousRank(unittest.TestCase):
    def setUp(self):
        self.now=dt.datetime.fromisoformat('2026-12-08T12:00:00+00:00')
        self.url='https://site.api.espn.com/apis/v2/sports/soccer/ita.1/standings?season='
        common=dict(provider='ESPN',seasonYear=2026,season='2026/27',scope='Serie A',source=self.url+'2026&groups=50',checkedAt='2026-12-08T10:00:00+00:00')
        self.row=dict(id='betapilive-football-1',provider='Betapilive',country='Italy',countryBasis='league',competition='Italy. Serie A',a='Roma',b='Bologna 1909',aId='beta11',bId='beta22',date='2026-12-08',start='2026-12-08T14:00:00+00:00',standings=[dict(common,teamId='11',name='AS Roma'),dict(common,teamId='22',name='Bologna')])
        self.previous={'ESPN|soccer/ita.1|2026':dict(currentSeason=False,end='2026-05-24',checkedAt='2026-06-01T00:00:00+00:00',source=self.url+'2025&groups=50',season='2025/26',teams={'11':[[5,'Serie A']],'22':[[8,'Serie A']]})}
    def check(self,row=None):
        return F['football_previous_from_standings'](self.row if row is None else row,self.previous,self.now)
    def test_exact_aliases_and_integration(self):
        before=copy.deepcopy(self.row)
        self.assertEqual([v['rank'] for v in self.check()],[5,8])
        self.assertEqual([v['rank'] for v in F['previous_ranks'](self.row,self.previous)],[5,8])
        self.assertEqual(self.row,before)
    def test_scope_conflicts(self):
        for p in ({'country':'Spain'},{'gender':'women'},{'a':'Roma U19'},{'sourceConflicts':True},{'kickoffConfirmed':False},{'aId':'beta22'}):
            self.assertEqual(self.check({**self.row,**p}),[None,None])
        self.assertEqual(F['previous_ranks']({**self.row,'sourceConflicts':True},self.previous),[None,None])
    def test_partial_prior_and_wrong_season(self):
        table=self.previous['ESPN|soccer/ita.1|2026']
        del table['teams']['22']
        self.assertEqual(self.check()[0]['rank'],5)
        self.assertIsNone(self.check()[1])
        table['currentSeason']=True
        self.assertEqual(self.check(),[None,None])
    def test_future_and_unmatched_current_table(self):
        for p in ({'checkedAt':'2027-01-01T00:00:00+00:00'},{'teamId':'22'},{'name':'Other'},{'seasonYear':2025}):
            self.assertEqual(self.check({**self.row,'standings':[{**self.row['standings'][0],**p},self.row['standings'][1]]}),[None,None])
if __name__=='__main__':unittest.main()
