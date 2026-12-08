"""Offline guard for suspicious football live clocks."""
import datetime as dt
import pathlib,runpy,unittest
M=runpy.run_path(str(pathlib.Path(__file__).with_name("free-odds-supplement.py")))
class RecoveryGuard(unittest.TestCase):
    def test_live_clock(self):
        now=dt.datetime.fromisoformat("2026-12-08T22:05:00+07:00")
        def row(i,hours):
            return dict(id="betapilive-football-"+str(i),provider="Betapilive",status="live",start=(now+dt.timedelta(hours=hours)).isoformat(),competition="Example")
        rows=[row(1,-15),row(2,-2),row(3,1),{**row(4,0),"start":None},row(5,-4)]
        r=M["recovery_queue"](rows,[],["1x2","explicitAsianHandicap"],now)
        actions={v["matchId"]:v["action"] for v in r["fixtures"]}
        self.assertEqual(actions,{"betapilive-football-1":"verify_fixture_status","betapilive-football-2":"live","betapilive-football-3":"verify_fixture_status","betapilive-football-4":"verify_fixture_status","betapilive-football-5":"live"})
        self.assertEqual(r["activeRecoveryCandidates"],2)
        self.assertEqual(r["marketGaps"]["1x2"]["unconfirmedStatusMissing"],3)
        self.assertEqual(r["marketGaps"]["1x2"]["terminalMissing"],0)
    def test_other_sport_unchanged(self):
        now=dt.datetime.fromisoformat("2026-12-08T22:05:00+07:00")
        row=dict(id="basketball-1",status="live",start=(now-dt.timedelta(hours=8)).isoformat())
        r=M["recovery_queue"]([row],[],["moneyline"],now)
        self.assertEqual(r["fixtures"][0]["action"],"live")
if __name__=="__main__":unittest.main()
