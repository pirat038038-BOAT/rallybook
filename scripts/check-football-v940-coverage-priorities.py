import pathlib,runpy,unittest
M=runpy.run_path(str(pathlib.Path(__file__).with_name('football-v940-coverage-priorities.py')))
def col(n,c,stored=None):
    s=c if stored is None else stored
    return {'withValidatedProjection':{'eligible':n,'available':c},'stored':{'available':s},'availableDelta':c-s}
class Priorities(unittest.TestCase):
    def test_denominators_and_targets(self):
        r=M['prioritize']({'columns':{'round':col(193,0),'gender':col(193,18),'date':col(193,193),'verifiedFirstHalf':col(54,0),'rankA':col(193,39,38),'previousRankA':col(193,28),'doubleChanceQuoteFresh':col(135,0),'doubleChanceQuote':col(188,65)}})
        self.assertEqual(r['fixture_metadata'][0]['column'],'round')
        self.assertEqual(r['fixture_metadata'][0]['targetCount'],184)
        self.assertEqual(r['results'][0]['targetCount'],52)
        self.assertEqual(r['standings'][0]['column'],'previousRankA')
        self.assertEqual(next(v for v in r['standings'] if v['column']=='rankA')['projectionDelta'],1)
        self.assertEqual(r['freshness'][0]['gapToTarget'],122)
        self.assertEqual(r['stored_prices'][0]['targetCount'],170)
    def test_invalid_counts(self):
        for n,c in ((1,2),(0,-1),(True,1)):
            with self.assertRaises(ValueError):M['prioritize']({'columns':{'rankA':col(n,c)}})
if __name__=='__main__':unittest.main()
