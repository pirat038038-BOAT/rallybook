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
    def test_previous_targets_require_verified_table_and_missing_cache(self):
        prior=runpy.run_path(str(Path(__file__).with_name("football-standings-gap-jobs.py")))["prior_targets"]
        key="ESPN|soccer/ger.1|2026"
        source="https://site.api.espn.com/apis/v2/sports/soccer/ger.1/standings?season=2026&groups=50&limit=1000"
        stamp=NOW.isoformat()
        rows=[{"name":name,"teamId":ident,"seasonYear":2026,"season":"2026-27","scope":"overall","source":source,"checkedAt":stamp} for name,ident in [("Alpha","101"),("Beta","102")]]
        state={"tables":{key:{"sport":"football","provider":"ESPN","leagueName":"Bundesliga","source":source,"checkedAt":stamp,"rows":rows}}}
        docs={("football",DAY.isoformat()):(None,{"matches":[fixture()]})}
        scores,contexts=prior(docs,DAY,NOW,state,{})
        self.assertEqual(scores[key],2)
        self.assertEqual(contexts[key]["teamIds"],["101","102"])
        self.assertEqual(dict(prior(docs,DAY,NOW,state,{key:{}})[0]),{})
        self.assertEqual(dict(prior(docs,DAY,NOW,{},{} )[0]),{})
    def test_expanded_domestic_scope(self):
        for country,competition,code in (
            ("England","England. National League","eng.5"),
            ("Denmark","Denmark. Superliga","den.1"),
            ("Bolivia","Bolivia. Primera Division","bol.1")):
            rows=[fixture(country=country,competition=competition)]
            self.assertEqual(run(rows)[0][0],f"ESPN|soccer/{code}|2026")
        self.assertEqual(run([fixture(country="England",competition="England. National League North")]),[])
    def test_partial_bound_pair_keeps_recovery_open(self):
        key="ESPN|soccer/ger.1|2026"
        source="https://site.api.espn.com/apis/v2/sports/soccer/ger.1/standings?season=2026&groups=50&limit=1000"
        stamp=NOW.isoformat()
        rows=[{"name":name,"teamId":ident,"seasonYear":2026,"season":"2026-27","scope":"overall","source":source,"checkedAt":stamp,"rank":rank} for name,ident,rank in [("Alpha","101",1),("Beta","102",2)]]
        state={"tables":{key:{"sport":"football","provider":"ESPN","leagueName":"Bundesliga","source":source,"checkedAt":stamp,"rows":rows}}}
        jobs=run([fixture()],state=state)
        self.assertEqual(jobs[0][2],8*3)
        for row in rows:row.update(points=0,wins=0,draws=0,losses=0)
        self.assertEqual(run([fixture()],state=state),[])
    def test_adjacent_prior_for_missing_promoted_team(self):
        adjacent=runpy.run_path(str(Path(__file__).with_name("football-standings-gap-jobs.py")))["adjacent_prior_targets"]
        key="ESPN|soccer/ger.1|2026"
        other="ESPN|soccer/ger.2|2026"
        source="https://site.api.espn.com/apis/v2/sports/soccer/ger.1/standings?season=2026&groups=50&limit=1000"
        stamp=NOW.isoformat()
        rows=[{"name":name,"teamId":ident,"seasonYear":2026,"season":"2026-27","scope":"overall","source":source,"checkedAt":stamp} for name,ident in [("Alpha","101"),("Beta","102")]]
        state={"tables":{key:{"sport":"football","provider":"ESPN","leagueName":"Bundesliga","source":source,"checkedAt":stamp,"rows":rows}}}
        previous={key:{"currentSeason":False,"end":"2026-05-30","checkedAt":stamp,"source":source.replace("season=2026","season=2025"),"season":"2025-26","teams":{"101":[[5,"overall"]]}}}
        docs={("football",DAY.isoformat()):(None,{"matches":[fixture()]})}
        scores,contexts=adjacent(docs,DAY,NOW,state,previous)
        self.assertEqual(dict(scores),{other:1})
        self.assertEqual(contexts[other]["feed"],"soccer/ger.2")
        self.assertEqual(dict(adjacent(docs,DAY,NOW,state,{})[0]),{})
        previous[key]["teams"]["102"]=[[6,"overall"]]
        self.assertEqual(dict(adjacent(docs,DAY,NOW,state,previous)[0]),{})
if __name__=="__main__":
    unittest.main()
