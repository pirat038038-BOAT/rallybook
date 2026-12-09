"""Regression for categorized line evidence, without accepting new prices."""
import pathlib,runpy,unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
M=runpy.run_path(str(ROOT/'scripts/free-odds-supplement.py'))
class SplitEvidence(unittest.TestCase):
    def shape(self,**patch):
        q={'label':'-0.5,-1','side':'Team A','line':-0.75,'handicap':-0.75,**patch}
        return M['football_line_rejection_shape'](q,{'home':'Team A','away':'Team B'})
    def test_relations(self):
        for patch,expected in (
            ({},'midpoint_agreement'),
            ({'line':-0.5,'handicap':-0.5},'scalar_agreement_midpoint_disagreement'),
            ({'line':-0.5},'scalar_disagreement'),
            ({'line':None},'missing_scalar_confirmation'),
            ({'label':'-1,0.5'},'invalid_adjacent_components')):
            self.assertIn('label_relation='+expected,self.shape(**patch))
    def test_goal_line_and_no_raw_values(self):
        shape=self.shape(label='Over',line='2,2.5',handicap=2.25)
        self.assertIn('line_relation=midpoint_agreement',shape)
        self.assertNotIn('2.25',shape)
        self.assertNotIn('Team A',shape)
if __name__=='__main__':unittest.main()
