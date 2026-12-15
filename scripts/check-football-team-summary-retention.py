import pathlib,runpy,unittest
M=runpy.run_path(str(pathlib.Path(__file__).with_name('refresh-football-summaries.py')))
def item(stats,stamp='2026-12-12T16:00:00Z'):
    return dict(binding=dict(id='espn-football-1',teamIds=['1','2'],start='2026-12-12T12:00:00Z',score=[1,0]),feed='soccer/eng.1',source='https://site.api.espn.com/apis/site/v2/sports/soccer/eng.1/summary?event=1',checkedAt=stamp,teamStats=stats)
class Tests(unittest.TestCase):
    def test_partial(self):
        a=item({'1':{'totalShots':7,'yellowCards':0},'2':{'possessionPct':44}})
        b=item({'1':{'totalShots':7}},'2026-12-13T16:00:00Z')
        x=M['retain_sections'](a,b)
        self.assertEqual(x['teamStats'],a['teamStats'])
        self.assertEqual(x['teamStatsCheckedAt'],a['checkedAt'])
        self.assertEqual(x['teamStatsRetryReview']['missingRetainedCells'],2)
        self.assertEqual(x['teamStatsRetryReview']['conflictingCells'],0)
    def test_conflict(self):
        a=item({'1':{'totalShots':7}});b=item({'1':{'totalShots':8,'shotsOnTarget':2}})
        x=M['retain_sections'](a,b)
        self.assertEqual(x['teamStats'],a['teamStats'])
        self.assertEqual(x['teamStatsRetryReview']['conflictingCells'],1)
        self.assertEqual(x['teamStatsRetryReview']['additionalCellsDeferred'],1)
    def test_superset(self):
        a=item({'1':{'totalShots':7}})
        b=item({'1':{'totalShots':7,'shotsOnTarget':2}},'2026-12-13T16:00:00Z')
        self.assertEqual(M['retain_sections'](a,b)['teamStats'],b['teamStats'])
    def test_zero_and_invalid(self):
        x=M['team_stats_cells'](item({'1':{'totalShots':2,'shotsOnTarget':3,'yellowCards':0,'possessionPct':101,'redCards':True}}))
        self.assertEqual(x,{('1','yellowCards'):0})
    def test_other_binding(self):
        a=item({'1':{'totalShots':7}});b=item({'2':{'totalShots':2}})
        b['binding']['id']='espn-football-2'
        self.assertEqual(M['retain_sections'](a,b),b)
if __name__=='__main__':unittest.main()
