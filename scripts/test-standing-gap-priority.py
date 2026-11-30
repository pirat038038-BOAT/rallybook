import runpy
import unittest
from pathlib import Path
M=runpy.run_path(str(Path(__file__).with_name("standing-gap-priority.py")))

class PriorityTests(unittest.TestCase):
    def test_zero_is_available(self):
        s=dict(rank=1,wins=0,losses=0,points=0)
        self.assertEqual(M["missing_fields"](dict(standings=[s,s])),[])
    def test_overall_record(self):
        s=dict(rank=1,points=0,views=dict(overall=dict(wins=0,losses=2)))
        self.assertEqual(M["missing_fields"](dict(standings=[s,s])),[])
    def test_today_scoped(self):
        ctx=dict(tableKey="V")
        rows=[dict(date="2026-11-30",sourceContexts=[ctx,ctx,dict(tableKey="X",tableEligible=False)]),dict(date="2026-11-29",sourceContexts=[dict(tableKey="old")])]
        self.assertEqual(M["priorities"](rows,"2026-11-30"),{"V":8})
    def test_interleave(self):
        jobs=[("a",{"sport":"football"}),("b",{"sport":"football"}),("v",{"sport":"volleyball"}),("x",{"sport":"volleyball"})]
        self.assertEqual([k for k,_ in M["order_jobs"](jobs,{"v":10,"b":5})],["v","b","x","a"])

if __name__=="__main__":
    unittest.main()
