import copy,datetime as dt,pathlib,runpy,unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
M=runpy.run_path(str(ROOT/'scripts/football-daily-all-column-review.py'))
S=runpy.run_path(str(ROOT/'scripts/football-daily-column-stage.py'))
NOW=dt.datetime(2026,12,15,1,tzinfo=dt.timezone.utc)
DAY='2026-12-15'
ROW=dict(id='scores24-football-123',provider='Scores24',aId='1',bId='2',a='Club A',b='Club B',date=DAY,time='22:00',start='2026-12-15T15:00:00Z',country='England',countryBasis='league',competition='Premier League',status='scheduled',checkedAt='2026-12-15T00:30:00Z',source='https://scores24.live/en/soccer/m-club-a-club-b',kickoffConfirmed=True,prices=[None,None],score=[None,None])
ROW['sourceContexts']=[dict(provider='Scores24',providerMatchId='123',source=ROW['source'],leagueName=ROW['competition'],leagueSlug='premier-league',tableKey='Scores24|football|premier-league',teamIds=['1','2'],sourceTeamIds=['1','2'])]
def board(rows=None):return dict(sport='football',date=DAY,matches=copy.deepcopy([ROW] if rows is None else rows))
class Tests(unittest.TestCase):
    def test_classification(self):
        b=board();out,r=S['stage'](b,[],NOW)
        self.assertEqual(out['matches'][0]['gender'],'men')
        self.assertEqual(r['fields']['gender']['filled'],1)
        self.assertNotIn('gender',b['matches'][0])
    def test_native_and_peer_conflicts(self):
        for patch in ({'sourceContexts':[]},{'a':'Club A Women'},{'countryBasis':'venue'},{'source':'https://example.com'}):
            out,_=S['stage'](board([{**ROW,**patch}]),[],NOW)
            self.assertNotIn('gender',out['matches'][0])
        out,r=S['stage'](board(),[{**ROW,'gender':'women'}],NOW)
        self.assertNotIn('gender',out['matches'][0])
        self.assertEqual(r['fields']['gender']['conflicting'],1)
    def test_women(self):
        r=copy.deepcopy(ROW);r['competition']="The FA Women's Super League";r['sourceContexts'][0]['leagueName']=r['competition']
        self.assertEqual(S['stage'](board([r]),[],NOW)[0]['matches'][0]['gender'],'women')
    def test_audit(self):
        b=board();m,_=S['stage'](b,[],NOW)
        d=M['compare'](b,m,b,{},NOW)
        self.assertEqual(d['fields']['gender'],dict(eligible=1,before=0,after=1))
        self.assertNotIn('score',d['fields'])
        self.assertEqual(d['fields']['verified1X2Fresh']['eligible'],1)
        t=M['summarize']([d])['totals']
        self.assertEqual(t['gender']['coveragePct'],100)
        self.assertEqual(t['verified1X2Fresh']['state'],'belowTarget')
        self.assertEqual(t['verified1X2Fresh']['shortfall'],1)
    def test_protection(self):
        b=board();m=board([{**ROW,'a':'Wrong'}])
        with self.assertRaisesRegex(ValueError,'Unexpected field mutation'):M['compare'](b,m,b,{},NOW)
        with self.assertRaisesRegex(ValueError,'Board scope mismatch'):M['compare'](b,board([]),b,{},NOW)
    def test_empty(self):
        b=board([]);r=M['summarize']([M['compare'](b,b,b,{},NOW)])
        self.assertEqual(r['totals']['verified1X2Fresh']['state'],'unknown')
if __name__=='__main__':unittest.main()
