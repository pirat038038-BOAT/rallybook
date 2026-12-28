from pathlib import Path
import runpy,unittest
calc=runpy.run_path(str(Path(__file__).with_name('form-positions.py')))['calculate']

class InternalRanking(unittest.TestCase):
    def setUp(self):
        self.d={'teams':['A','B','C','D','E','TBD'],'keys':list('abcde-'),'editions':[['league'],['other']],
                'events':{'2026-01-01':[[0,1,0,0,1],[0,2,0,1,1],[0,3,0,2,0],[3,1,0,3,-1],[1,2,1,0,3],[4,5,0,4,2]],
                          '2026-01-02':[[1,0,0,5,2],[2,3,0,6,3]]}}
    def test_status_and_date(self):
        boards=calc(self.d,{'league'},'2026-01-01')
        self.assertEqual(set(boards),{'league'})
        rows=boards['league']['rows']
        self.assertEqual(set(rows),set('abc'))
        self.assertEqual(rows['a'][3:6],[2,0,0])
        self.assertEqual(rows['a'][0],1)
        self.assertEqual(rows['b'][0],rows['c'][0])
        self.assertGreater(rows['a'][2],1500)
        self.assertLess(rows['b'][2],1500)
    def test_batches_and_draw(self):
        a=calc(self.d,{'league','other'},'2026-01-02')
        self.d['events']['2026-01-01'].reverse()
        self.assertEqual(a,calc(self.d,{'league','other'},'2026-01-02'))
        self.assertEqual(a['other']['rows']['b'][3:6],[0,1,0])
        self.assertEqual(a['other']['rows']['b'][0],1)
        self.assertEqual(a['other']['rows']['c'][0],1)
        self.assertEqual(a['league']['rows']['a'][3:6],[3,0,0])
        self.assertEqual(a['league']['rows']['b'][5],2)
if __name__=='__main__':unittest.main()
