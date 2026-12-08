import datetime as dt
import runpy
import unittest
from pathlib import Path
plan=runpy.run_path(str(Path(__file__).with_name("football-standings-gap-jobs.py")))["plan"]
NOW=dt.datetime.fromisoformat("2026-12-08T18:00:00+07:00")
DAY=NOW.date()
def fixture(**kw):
    row={"id":"beta-football-1","provider":"Betapilive","country":"Germany","countryBasis":"league",
         "competition":"Germany. Bundesliga","gender":"men","status":"scheduled","date":DAY.isoformat(),
         "start":"2026-12-08T22:00:00+07:00","a":"Alpha","b":"Beta","aId":"1","bId":"2"}
    row.update(kw)
    return row
def run(rows,existing=None,state=None,limit=2):
    return plan({("football",DAY.isoformat()):(None,{"matches":rows})},DAY,NOW,existing or {},state or {},limit)
class Jobs(unittest.TestCase):
    def test_exact_mapping(self):
        jobs=run([fixture()])
        self.assertEqual(len(jobs),1)
        self.assertEqual(jobs[0][0],"ESPN|soccer/ger.1|2026")
    def test_exclude_ambiguous_or_unsupported(self):
        self.assertEqual(run([fixture(gender="women"),fixture(country="Spain"),fixture(aId="0"),
                              fixture(kickoffConfirmed=False),fixture(status="completed")]),[])
    def test_respect_existing_and_recent_check(self):
        key="ESPN|soccer/ger.1|2026"
        self.assertEqual(run([fixture()],existing={key:{}}),[])
        self.assertEqual(run([fixture()],state={"tableChecks":{key:{"status":"failed","checkedAt":NOW.isoformat()}}}),[])
    def test_bound(self):
        rows=[fixture(),fixture(country="Spain",competition="Spain. La Liga"),
              fixture(country="Italy",competition="Italy. Serie A")]
        self.assertEqual(len(run(rows,limit=99)),2)
        self.assertEqual(len(run(rows,limit=0)),0)
if __name__=="__main__":
    unittest.main()
