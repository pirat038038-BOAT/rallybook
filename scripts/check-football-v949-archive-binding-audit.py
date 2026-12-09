import datetime as dt,pathlib,runpy,unittest
M=runpy.run_path(str(pathlib.Path(__file__).with_name('football-v949-archive-binding-audit.py')))
class Binding(unittest.TestCase):
    def setUp(self):
        self.day='2026-12-09';self.now=dt.datetime.fromisoformat('2026-12-09T03:00:00+00:00')
        self.f=dict(id='espn-football-42',date=self.day,a='Team A',b='Team B',provider='ESPN',start='2026-12-09T10:00:00+00:00')
        self.q=dict(matchId=self.f['id'],a='Team A',b='Team B',provider='ESPN')
        self.e=dict(sourceMatchId='42',home='Team C',away='Team D',league='Test League',kickoffUtc=self.f['start'])
        self.sid=M['M']['supplemental_id']('football',{'id':'42','home':'Team C','away':'Team D','league':'Test League','kickoff_utc':self.f['start']})
        self.s=dict(matchId=self.sid,a='Team C',b='Team D',provider='MoviOdds',sourceMatchId='42',source='https://moviodds.com/odds?sport=soccer')
    def audit(self,records,fixtures=None,catalog=None):
        return M['audit'](fixtures if fixtures is not None else [self.f],records,self.day,catalog if catalog is not None else [self.e],self.now)
    def test_canonical(self):
        r=self.audit([self.q,{**self.q,'a':'Team B','b':'Team A'},{**self.q,'a':'Other'},{**self.q,'matchId':'espn-football-99'}])
        self.assertEqual(r['counts'],{'canonical_names_agree':1,'canonical_names_reversed':1,'canonical_names_disagree':1,'canonical_id_not_on_selected_board':1})
        self.assertEqual(self.audit([self.q],[self.f,self.f])['counts'],{'canonical_identity_quarantined':1})
    def test_supplemental(self):
        self.assertEqual(self.audit([self.s])['counts'],{'supplemental_signature_agrees_review_only':1})
        self.assertEqual(self.audit([self.s],catalog=[self.e,self.e])['counts'],{'supplemental_catalog_missing_or_ambiguous':1})
        self.assertEqual(self.audit([{**self.s,'matchId':'mo-football-42-other'}])['counts'],{'supplemental_signature_mismatch':1})
        self.assertEqual(self.audit([{**self.s,'a':'Wrong'}])['counts'],{'supplemental_names_or_source_disagree':1})
if __name__=='__main__':unittest.main()
