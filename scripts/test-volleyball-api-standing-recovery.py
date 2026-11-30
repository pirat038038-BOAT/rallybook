import runpy,unittest
from pathlib import Path
M=runpy.run_path(str(Path(__file__).with_name("volleyball-api-standing-recovery.py")))

def row(**kw):
    return dict(dict(id="m",a="Alpha",b="Beta",start="2026-11-30T12:00:00Z",status="scheduled",gender="women",discipline="teams",competition="Example League",standings=[None,None]),**kw)
COMP=dict(id="cp_a",name="Example League",season=2026,gender="women",discipline="indoor")
def match(**kw):
    return dict(dict(id="mt_a",team_a=dict(id="tm_a",name="Alpha"),team_b=dict(id="tm_b",name="Beta"),start_utc="2026-11-30T12:00:00Z",gender="women",discipline="indoor",competition=COMP),**kw)
def table():
    return dict(stage="League",pool="A",rows=[dict(rank=1,played=2,won=2,lost=0,points=6,team=dict(id="tm_a",name="Alpha")),dict(rank=2,played=2,won=0,lost=2,points=0,team=dict(id="tm_b",name="Beta"))])
class Tests(unittest.TestCase):
    def test_exact_and_reversed(self):
        for r,expected in [(row(),("tm_a","tm_b")),(row(a="Beta",b="Alpha"),("tm_b","tm_a"))]:
            self.assertEqual(M["bind"]([r],[match()])["m"][3],expected)
    def test_wrong_scope(self):
        for r in (row(gender="men"),row(competition="Other"),row(start="2026-11-30T12:01:00Z"),row(sourceConflicts=["x"])):
            self.assertEqual(M["bind"]([r],[match()]),{})
    def test_ambiguous_identity(self):
        self.assertEqual(M["bind"]([row(),row(id="m2")],[match()]),{})
        self.assertEqual(M["bind"]([row()],[match(),match(id="mt_b")]),{})
    def test_fill_only_empty(self):
        r=row(standings=[{"rank":3},None]);doc={"matches":[r]}
        self.assertEqual(M["fill"](doc,M["bind"]([r],[match()]),dict(competition=COMP,tables=[table()]),"2026-11-30T12:00:00Z"),1)
        self.assertEqual(r["standings"][0]["rank"],3)
        self.assertEqual(r["standings"][1]["points"],0)
    def test_ambiguous_pool(self):
        r=row()
        self.assertEqual(M["fill"]({"matches":[r]},M["bind"]([r],[match()]),dict(competition=COMP,tables=[table(),table()]),"2026-11-30T12:00:00Z"),0)
    def test_invalid_counts(self):
        t=table();t["rows"][0]["won"]=3;r=row()
        self.assertEqual(M["fill"]({"matches":[r]},M["bind"]([r],[match()]),dict(competition=COMP,tables=[t]),"2026-11-30T12:00:00Z"),0)

if __name__=="__main__":unittest.main()
