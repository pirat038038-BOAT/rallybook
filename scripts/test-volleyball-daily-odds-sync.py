import datetime as dt
import runpy
from pathlib import Path
import unittest

M=runpy.run_path(str(Path(__file__).with_name("sync-volleyball-daily-odds.py")))
NOW=dt.datetime(2026,11,30,15,0,tzinfo=dt.timezone.utc)

def fixture(**kw):
    return dict(dict(id="v1",a="Alpha",b="Beta",status="scheduled",start="2026-11-30T16:00:00Z",prices=[None,None]),**kw)
def quote(side,**kw):
    return dict(dict(matchId="v1",a="Alpha",b="Beta",market="moneyline",period="match",unit="winner",line="",bookmaker="Book",selection=side,price=1.9,checkedAt="2026-11-30T14:30:00Z",phase="prematch",source="https://example.invalid/odds",provider="Example"),**kw)
def apply(rows,records):
    doc=dict(sport="volleyball",date="2026-11-30",matches=rows)
    return M["apply"](doc,dict(sport="volleyball",date=doc["date"],records=records),NOW)

class SyncTests(unittest.TestCase):
    def test_archive_pair(self):
        m=fixture()
        self.assertEqual(apply([m],[quote("A"),quote("B",price=2.1)])["changed"],1)
        self.assertEqual(m["prices"],[1.9,2.1])
        self.assertEqual(m["priceInfo"]["checkedAt"],"2026-11-30T14:30:00+00:00")
    def test_never_mix(self):
        for kw in (dict(bookmaker="Other"),dict(checkedAt="2026-11-30T14:31:00Z"),dict(provider="Other"),dict(b="Other"),dict(phase="live")):
            self.assertEqual(apply([fixture()],[quote("A"),quote("B",**kw)])["changed"],0)
    def test_stale_and_historical(self):
        for kw in (dict(checkedAt="2026-11-30T13:59:00Z"),dict(checkedAt="2026-11-30T15:01:00Z"),dict(phase="close"),dict(observationBasis="last_price_change")):
            self.assertEqual(apply([fixture()],[quote("A",**kw),quote("B",**kw)])["changed"],0)
    def test_live_only(self):
        self.assertEqual(apply([fixture(status="live",start="2026-11-30T14:00:00Z")],[quote("A"),quote("B")])["changed"],0)
        self.assertEqual(apply([fixture(status="live",start="2026-11-30T14:00:00Z")],[quote("A",phase="live"),quote("B",phase="live")])["changed"],1)
    def test_no_overwrite_existing_newer(self):
        m=fixture(prices=[2.0,1.8],priceInfo=dict(sameBookmaker=True,phase="prematch",checkedAt="2026-11-30T14:45:00Z",sides=[dict(bookmaker="Book",price=2.0),dict(bookmaker="Book",price=1.8)]))
        self.assertEqual(apply([m],[quote("A"),quote("B")])["changed"],0)
        self.assertEqual(m["prices"],[2.0,1.8])
    def test_conflicting_duplicate(self):
        self.assertEqual(apply([fixture()],[quote("A"),quote("A",price=2.0),quote("B")])["changed"],0)
    def test_completed_and_overdue(self):
        for m in (fixture(status="completed"),fixture(start="2026-11-30T14:00:00Z")):
            self.assertEqual(apply([m],[quote("A"),quote("B")])["changed"],0)
    def test_mismatched_day(self):
        with self.assertRaises(ValueError):
            M["apply"](dict(sport="volleyball",date="2026-11-30",matches=[]),dict(sport="volleyball",date="2026-12-01",records=[]),NOW)

    def test_match_inplay_projection(self):
        m=fixture(status="live",start="2026-11-30T14:00:00Z")
        self.assertEqual(apply([m],[quote("A",phase="live",period="match-inplay"),quote("B",phase="live",period="match-inplay")])["changed"],1)
    def test_live_scope_separation(self):
        m=fixture(status="live",start="2026-11-30T14:00:00Z")
        for scope in ("set-1-inplay","match"):
            self.assertEqual(apply([m],[quote("A",phase="live",period="match-inplay"),quote("B",phase="live",period=scope)])["changed"],0)
    def test_conflicting_phase(self):
        for kw in (dict(phase="prematch",stage="live"),dict(phase="live",inPlay=False)):
            self.assertEqual(apply([fixture()],[quote("A",**kw),quote("B",**kw)])["changed"],0)
    def test_live_before_start(self):
        m=fixture(status="live",start="2026-11-30T14:45:00Z")
        self.assertEqual(apply([m],[quote("A",phase="live"),quote("B",phase="live")])["changed"],0)
    def test_malformed_url(self):
        self.assertEqual(apply([fixture()],[quote("A",source="https://["),quote("B",source="https://[")])["changed"],0)

    def test_active_live_diagnostics(self):
        m=fixture(status="live",start="2026-11-30T14:00:00Z")
        r=apply([m,fixture(id="missing"),fixture(id="finished",status="completed")],[quote("A",phase="live",period="match-inplay"),quote("B",phase="live",period="match-inplay")])
        self.assertEqual((r["activeFixtures"],r["activeWithArchivePair"],r["liveFixtures"],r["liveWithArchivePair"]),(2,1,1,1))

    def test_active_archive_gap_reasons(self):
        rows=[fixture(id=i) for i in ("pair","empty","stale","partial","conflict","identity")]
        rows[-1]["sourceConflicts"]=["disputed"]
        rows.append(fixture(id="closed",status="completed"))
        records=[quote("A",matchId="pair"),quote("B",matchId="pair"),
                 quote("A",matchId="stale",checkedAt="2026-11-30T13:00:00Z"),
                 quote("B",matchId="stale",checkedAt="2026-11-30T13:00:00Z"),
                 quote("A",matchId="partial"),
                 quote("A",matchId="conflict"),quote("A",matchId="conflict",price=2.2),quote("B",matchId="conflict"),
                 quote("A",matchId="identity"),quote("B",matchId="identity"),
                 quote("A",matchId="closed"),quote("B",matchId="closed")]
        result=apply(rows,records)
        reasons=result["activeArchiveGapReasons"]
        self.assertEqual(reasons,dict(eligibleArchivePair=1,fixtureIdentityConflict=1,
            noMatchWinnerArchiveRecords=1,allRecordsRejectedByEligibility=1,
            conflictingEligibleGroup=1,incompleteEligibleGroup=1,otherUnpairedGroup=0))
        self.assertEqual(sum(reasons.values()),result["activeFixtures"])
        self.assertEqual(result["changed"],1)
        self.assertEqual(rows[0]["prices"],[1.9,1.9])
        self.assertTrue(all(row["prices"]==[None,None] for row in rows[1:]))
        self.assertEqual(M["pairs"](rows,records,NOW),M["pairs"](rows,records,NOW,{}))

    def test_archive_rejection_gate_details(self):
        rows=[fixture(id=i) for i in ("stale","unknown","wrong","live","pair","empty")]
        records=[quote("A",matchId="stale",checkedAt="2026-11-30T13:00:00Z"),
                 quote("B",matchId="stale",bookmaker="unknown"),
                 quote("A",matchId="unknown",bookmaker="unknown"),
                 quote("B",matchId="unknown",bookmaker="unknown"),
                 quote("A",matchId="wrong",b="Other"),
                 quote("A",matchId="live",phase="live"),
                 quote("A",matchId="pair"),quote("B",matchId="pair"),
                 quote("A",matchId="pair",bookmaker="unknown")]
        result=apply(rows,records)
        details=result["activeArchiveRejectionDetails"]
        self.assertEqual(details["fixtures"],4)
        self.assertEqual(details["recordsByFirstRejectedGate"],dict(
            staleObservation=1,unnamedBookmaker=3,fixtureSidesMismatch=1,stageMismatch=1))
        self.assertEqual(details["fixturesByRejectedGate"],dict(
            staleObservation=1,unnamedBookmaker=2,fixtureSidesMismatch=1,stageMismatch=1))
        self.assertEqual(details["fixtures"],result["activeArchiveGapReasons"]["allRecordsRejectedByEligibility"])
        self.assertEqual(result["changed"],1)
        self.assertEqual(M["pairs"](rows,records,NOW),M["pairs"](rows,records,NOW,{},{}))

    def test_conflicted_identity(self):
        for m in (fixture(sourceConflicts=["disputed"]),fixture(a="Beta",b="Beta")):
            self.assertEqual(apply([m],[quote("A"),quote("B")])["changed"],0)
        for kw in (dict(identityVerified=False),dict(sourceConflicts=["disputed"]),dict(conflict=True)):
            self.assertEqual(apply([fixture()],[quote("A",**kw),quote("B",**kw)])["changed"],0)
        self.assertEqual(apply([fixture(),fixture()],[quote("A"),quote("B")])["changed"],0)
    def test_source_identity_and_basis(self):
        for kw in (dict(sourceMatchId="other"),dict(observationBasis="provider_snapshot_update")):
            self.assertEqual(apply([fixture()],[quote("A",sourceMatchId="id",observationBasis="market_polled_at"),quote("B",**({"sourceMatchId":"id","observationBasis":"market_polled_at"}|kw))])["changed"],0)
        m=fixture()
        self.assertEqual(apply([m],[quote(s,sourceMatchId="id",observationBasis="market_polled_at") for s in ("A","B")])["changed"],1)
        self.assertEqual(m["priceInfo"]["sourceMatchId"],"id")
        self.assertEqual(m["priceInfo"]["archiveObservationBasis"],"market_polled_at")

    def test_invalid_newer_board_pair_does_not_block_recovery(self):
        valid=dict(sameBookmaker=True,phase="prematch",checkedAt="2026-11-30T14:45:00Z",sides=[dict(bookmaker="Book",price=2.0),dict(bookmaker="Book",price=1.8)])
        for info in (dict(valid,sides=[]),dict(valid,identityVerified=False),dict(valid,sourceConflicts=["disputed"]),dict(valid,sides=[dict(bookmaker="Book",price=2.0),dict(bookmaker="Other",price=1.8)]),dict(valid,sides=[dict(bookmaker="Book",price=2.0),dict(bookmaker="Book",price=3.0)]),True):
            with self.subTest(info=info):
                m=fixture(prices=[2.0,1.8],priceInfo=info)
                self.assertEqual(apply([m],[quote("A"),quote("B",price=2.1)])["changed"],1)
                self.assertEqual(m["prices"],[1.9,2.1])

    def test_unknown_kickoff_does_not_project(self):
        for status in ("scheduled","live"):
            for start in (None,"bad","2026-11-30T14:00:00"):
                m=fixture(status=status,start=start)
                phase="live" if status=="live" else "prematch"
                self.assertEqual(apply([m],[quote("A",phase=phase),quote("B",phase=phase)])["changed"],0)

    def test_extended_audit_window_uses_bangkok_date(self):
        t=dt.datetime(2026,12,1,18,0,tzinfo=dt.timezone.utc)
        days=M["audit_days"](t)
        self.assertEqual(len(days),10)
        self.assertEqual(days[0].isoformat(),"2026-11-30")
        self.assertEqual(days[-1].isoformat(),"2026-12-09")
        self.assertEqual(days[2].isoformat(),"2026-12-02")

    def test_snapshot_input_health(self):
        import gzip,json,tempfile
        with tempfile.TemporaryDirectory() as root:
            p=Path(root)/"day.json.gz"
            load=M["load_snapshot"]
            day="2026-12-01"
            self.assertEqual(load(p,"daily",day),(None,"missing"))
            p.write_bytes(b"damaged")
            self.assertEqual(load(p,"daily",day),(None,"unreadable"))
            def put(doc):p.write_bytes(gzip.compress(json.dumps(doc).encode()))
            put([])
            self.assertEqual(load(p,"archive",day),(None,"invalid_schema"))
            put(dict(sport="football",date=day,records=[]))
            self.assertEqual(load(p,"archive",day),(None,"identity_mismatch"))
            put(dict(sport="volleyball",date=day,matches=[fixture(),fixture()]))
            self.assertEqual(load(p,"daily",day),(None,"duplicate_fixture"))
            put(dict(sport="volleyball",date=day,matches=[fixture(),True]))
            self.assertEqual(load(p,"daily",day),(None,"invalid_fixture"))
            put(dict(sport="volleyball",date=day,matches=[fixture()]))
            self.assertEqual(load(p,"daily",day)[1],"ok")
            put(dict(matches={}))
            self.assertEqual(load(p,"form",day)[1],"ok")
            put(dict(date="2026-12-02",matches={}))
            self.assertEqual(load(p,"form",day),(None,"identity_mismatch"))

if __name__=="__main__":
    unittest.main()
