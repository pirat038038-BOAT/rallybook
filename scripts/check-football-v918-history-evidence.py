import datetime as dt
import pathlib,runpy,unittest
M=runpy.run_path(str(pathlib.Path(__file__).with_name('football-v918-history-evidence.py')))
class History(unittest.TestCase):
    def snapshot(self):
        fixtures=[dict(date='2026-08-21',team1='A',team2='B',round='Matchday 1',score={'ft':[2,1],'ht':[1,0]}),dict(date='2026-12-09',team1='B',team2='A',round='Matchday 2',score={'ft':[3,0]})]
        I=M['IMPORT']
        return I['snapshot']('a'*40,{f:{'name':'Test','matches':fixtures} for f in I['FILES']})
    def test_date_cutoff_and_evidence(self):
        r=M['measure'](self.snapshot(),'2026-27',dt.date(2026,12,8))
        self.assertEqual(len(r['leagues']),8)
        for l in r['leagues']:
            self.assertEqual((l['sourceRows'],l['excludedDate'],l['fullTime'],l['halfTime'],l['roundWithFullTime']),(2,1,1,1,1))
    def test_reject_invalid_snapshot(self):
        for patch in ({'canonicalImport':True},{'sourceRows':999},{'sourceRevision':'bad'},{'kickoffTimezoneVerified':True}):
            with self.assertRaises(ValueError):M['measure']({**self.snapshot(),**patch},'2026-27',dt.date(2026,12,8))
if __name__=='__main__':unittest.main()
