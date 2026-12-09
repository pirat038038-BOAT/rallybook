import datetime as dt,pathlib,runpy,unittest,copy
M=runpy.run_path(str(pathlib.Path(__file__).with_name('football-v943-team-directory.py')))
class Directory(unittest.TestCase):
    def setUp(self):
        self.now=dt.datetime.fromisoformat('2026-12-09T02:00:00+00:00')
        self.row=dict(id='espn-football-42',provider='ESPN',status='completed',date='2026-12-08',start='2026-12-08T12:00:00Z',score=['2','1'],winner=1,a='Team A',b='Team B',aId='11',bId='22',gender='men',competition='Test League')
        self.row['matchMetadata']=dict(provider='ESPN',eventId='42',teamIds=['11','22'],start=self.row['start'],homeAwayVerified=True,checkedAt='2026-12-08T14:00:00Z',source='https://www.espn.com/',lineups=[{'teamId':'11','players':[{'id':'91','name':'Player A','starter':True},{'id':'92','name':'Player B','starter':False}]},{'teamId':'22','players':[{'id':'93','name':'Player C','starter':None}]}])
    def test_directory(self):
        r=M['directory']([self.row],self.now)
        self.assertEqual(r['teamCount'],2)
        self.assertEqual(r['playerCount'],3)
        self.assertEqual(r['players']['ESPN|men|91']['confirmedStarts'],1)
        self.assertEqual(r['players']['ESPN|men|92']['confirmedStarts'],0)
        self.assertEqual(r['players']['ESPN|men|93']['rosterObservations'],1)
    def test_reject_lineups(self):
        for patch in ({'teamIds':['22','11']},{'eventId':'99'},{'checkedAt':'2027-01-01T00:00:00Z'},{'source':'https://example.org/'},{'homeAwayVerified':False}):
            r=copy.deepcopy(self.row);r['matchMetadata'].update(patch)
            self.assertEqual(M['directory']([r],self.now)['playerCount'],0)
        r=copy.deepcopy(self.row);r['matchMetadata']['lineups'][1]['players'][0]['id']='91'
        self.assertEqual(M['directory']([r],self.now)['playerCount'],0)
    def test_identity(self):
        self.assertEqual(M['directory']([self.row,self.row],self.now)['teamCount'],0)
        self.assertEqual(M['directory']([{**self.row,'sourceConflicts':True}],self.now)['teamCount'],0)
        self.assertIn('ESPN|unknown|11',M['directory']([{**self.row,'gender':None}],self.now)['teams'])
if __name__=='__main__':unittest.main()
