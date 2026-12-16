"""Offline regression for seven-day volleyball fixture discovery."""
import datetime as dt
import unittest
import json
from pathlib import Path
from runpy import run_path
from volleyball_upcoming_rotation_v678 import choose,observations,future_rows,BASE

TODAY=dt.date(2026,12,16)
NOW=dt.datetime(2026,12,16,5,tzinfo=dt.timezone.utc)
DAY="2026-12-19"
STAMP=NOW.isoformat()
def job(day,sport="volleyball"):
    return ("scores24",sport,None,None,day)
def report(day=DAY,**kw):
    return dict({"provider":"Scores24","date":day,"source":BASE+day,"scope":"board",
                 "checkedAt":STAMP,"status":"ok","matches":1},**kw)
def fixture(**kw):
    return dict({"id":"scores24-volleyball-123","provider":"Scores24","date":DAY,
                 "start":DAY+"T19:00:00+07:00","status":"scheduled","aId":"1","bId":"2",
                 "a":"Alpha","b":"Beta","checkedAt":STAMP,
                 "fixtureBoardObservation":{"provider":"Scores24","source":BASE+DAY,"date":DAY,"checkedAt":STAMP}},**kw)
DAYS=[TODAY+dt.timedelta(days=i) for i in range(-2,3)]

class RotationTests(unittest.TestCase):
    def test_six_dates_and_no_extra_requests(self):
        jobs=[job(TODAY),job(TODAY+dt.timedelta(days=1)),job(TODAY+dt.timedelta(days=2)),
              job(TODAY,"basketball"),job(TODAY-dt.timedelta(days=1))]
        ledger={};selected=set()
        for hour in range(6):
            now=NOW+dt.timedelta(hours=hour)
            out,day=choose(jobs,TODAY,2,now,ledger)
            self.assertEqual(len(out),len(jobs))
            self.assertEqual(out[:2],jobs[:2])
            self.assertEqual(out[3:],jobs[3:])
            self.assertEqual(out[2],job(day))
            selected.add(day)
            ledger[day.isoformat()]={"attemptedAt":now.isoformat()}
        self.assertEqual(selected,{TODAY+dt.timedelta(days=i) for i in range(2,8)})
        self.assertEqual(choose(jobs,TODAY,7,NOW,ledger),(jobs,None))
        self.assertEqual(choose(jobs[:2],TODAY,2,NOW),(jobs[:2],None))

    def test_attempts_and_usable_observations_separate(self):
        old=observations({},[report()],TODAY,NOW)
        self.assertEqual(old[DAY]["lastUsableRows"],1)
        later=NOW+dt.timedelta(hours=1)
        failed=observations(old,[report(status="failed",matches=0)],TODAY,later)
        self.assertEqual(failed[DAY]["attemptedAt"],later.isoformat())
        self.assertEqual(failed[DAY]["lastUsableAt"],STAMP)
        deferred=observations(failed,[report(status="failed",error="Deferred to next hourly update: time budget reached")],TODAY,later+dt.timedelta(hours=1))
        self.assertEqual(deferred[DAY]["attemptedAt"],later.isoformat())
        self.assertEqual(deferred[DAY]["status"],"deferred")
        self.assertEqual(deferred[DAY]["lastUsableRows"],1)
        empty=observations({},[report(matches=0)],TODAY,NOW)
        self.assertEqual(empty[DAY]["lastUsableRows"],0)
        self.assertNotIn("lastUsableAt",observations({},[report(source="https://example.invalid")],TODAY,NOW)[DAY])

    def test_verified_future_publication_and_midnight(self):
        r=fixture()
        rows,extra,rejected=future_rows([r],DAYS,TODAY,NOW,[report()],{})
        self.assertEqual((rows,extra,rejected),([r],{dt.date.fromisoformat(DAY)},0))
        previous="2026-12-18"
        r=fixture(fixtureBoardObservation={"provider":"Scores24","source":BASE+previous,"date":previous,"checkedAt":STAMP})
        self.assertEqual(future_rows([r],DAYS,TODAY,NOW,[report(previous)],{})[0],[r])
        self.assertEqual(future_rows([],DAYS,TODAY,NOW,[report(matches=0)],{})[1],set())

    def test_reject_unsafe_or_unverified_rows(self):
        for patch in ({"status":"postponed"},{"start":DAY+"T19:00:00"},{"aId":"2"},
                      {"sourceConflicts":True},{"kickoffConfirmed":False},{"a":"TBD"},
                      {"fixtureBoardObservation":None},{"checkedAt":"2026-12-16T04:00Z"}):
            self.assertEqual(future_rows([fixture(**patch)],DAYS,TODAY,NOW,[report()],{})[0],[],patch)
        for reports in ([],[report(status="failed")],[report(matches=0)],
                        [report(retainedObservation=True)],[report(source="https://example.invalid")]):
            self.assertEqual(future_rows([fixture()],DAYS,TODAY,NOW,reports,{})[0],[])
        self.assertEqual(future_rows([fixture()],DAYS,TODAY,NOW,[report()],None)[0],[])

    def test_existing_identity_conflict_and_base_unchanged(self):
        r=fixture();base=fixture(date=TODAY.isoformat(),start=TODAY.isoformat()+"T19:00:00+07:00")
        self.assertEqual(future_rows([r],DAYS,TODAY,NOW,[report()],{r["id"]:{TODAY.isoformat()}})[0],[])
        self.assertEqual(future_rows([r,base],DAYS,TODAY,NOW,[report()],{})[0],[base])
        self.assertEqual(future_rows([r,fixture(aId="3")],DAYS,TODAY,NOW,[report()],{})[0],[])
        self.assertEqual(future_rows([base],DAYS,TODAY,NOW,[],None)[0],[base])

    def test_public_parser_observation_to_future_archive(self):
        parse=run_path(str(Path(__file__).with_name("scores24-sports.py")))["parse_daily_board"]
        raw=dict(id=123,slug="alpha-beta",matchDate=DAY+"T19:00:00+07:00",
                 status={"code":"0","name":"not started"},
                 teams=[{"id":1,"name":"Alpha"},{"id":2,"name":"Beta"}])
        league={"name":"Example League Women","slug":"example","country":{"name":"Italy"}}
        query={"queryKey":[{"_id":"sportLeagues","path":{"sportSlug":"volleyball"},
                            "query":{"date_between[]":[DAY+" 00:00",DAY+" 23:59"]}}],
               "state":{"data":{"data":[{"league":league,"matches":[raw]}]}}}
        body="window.__REACT_QUERY_STATE__=JSON.parse("+json.dumps(json.dumps({"queries":[query]}))+");"
        rows,obs=parse(body,"volleyball",DAY,STAMP,BASE+DAY)
        self.assertEqual(obs["status"],"ok")
        self.assertEqual(obs["checkedAt"],STAMP)
        self.assertEqual(rows[0]["fixtureBoardObservation"]["date"],DAY)
        self.assertEqual(future_rows(rows,DAYS,TODAY,NOW,[obs],{})[1],{dt.date.fromisoformat(DAY)})
        with self.assertRaises(ValueError):
            parse(body,"volleyball","2026-12-20",STAMP,BASE+"2026-12-20")

if __name__=="__main__":unittest.main()
