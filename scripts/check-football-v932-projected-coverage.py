import datetime as dt,pathlib,runpy,unittest,copy
M=runpy.run_path(str(pathlib.Path(__file__).with_name('football-v932-projected-coverage.py')))
class Coverage(unittest.TestCase):
    def setUp(self):
        self.day='2026-12-08';self.now=dt.datetime.fromisoformat('2026-12-08T22:00:00+07:00')
        self.row=dict(id='betapilive-football-42',provider='Betapilive',date=self.day,start=self.day+'T23:00:00+07:00',time='23:00',a='Team A',b='Team B',aId='11',bId='22',competition='England. Premier League',status='scheduled')
        self.q={'binding':M['B']['binding'](self.row),'standings':[dict(provider='SportAPI.ai',source='https://sportapi.ai/',scope='English Premier League',season='2026/27',checkedAt=self.day+'T21:00:00+07:00',rank=i,played=10,wins=5,draws=2,losses=3,points=17) for i in (1,2)]}
    def audit(self,row=None,q=None):
        return M['audit']([row or self.row],{'providerStandings':{self.row['id']:self.q if q is None else q}},self.day,self.now)
    def test_projection(self):
        r=self.audit()
        self.assertEqual(r['projection']['projectedFixtures'],1)
        self.assertEqual(r['columns']['rankA']['stored']['available'],0)
        self.assertEqual(r['columns']['rankA']['withValidatedProjection']['available'],1)
        self.assertEqual(r['columns']['pointsB']['availableDelta'],1)
        self.assertNotIn('standings',self.row)
    def test_invalid_binding(self):
        r=self.audit({**self.row,'aId':'99'})
        self.assertEqual(r['projection']['invalidBinding'],1)
        self.assertEqual(r['columns']['rankA']['availableDelta'],0)
    def test_invalid_pair(self):
        for patch in ({'rank':2},{'checkedAt':self.day+'T23:30:00+07:00'},{'scope':'League Two'},{'played':11},{'source':'https://example.org/'}):
            q=copy.deepcopy(self.q);q['standings'][0].update(patch)
            self.assertEqual(self.audit(q=q)['projection']['invalidPair'],1,patch)
    def test_existing(self):
        row={**self.row,'standings':[{**self.q['standings'][0],'points':18},None]}
        r,stats=M['project']([row],{'providerStandings':{row['id']:self.q}},self.day,self.now)
        self.assertEqual(r[0]['standings'][0]['points'],18)
        self.assertEqual(r[0]['standings'][1]['rank'],2)
if __name__=='__main__':unittest.main()
