import datetime as dt
import runpy
from pathlib import Path
import unittest

M=runpy.run_path(str(Path(__file__).with_name("sync-volleyball-daily-odds.py")))
NOW=dt.datetime(2026,11,30,15,0,tzinfo=dt.timezone.utc)

def fixture(**kw):
    return dict(dict(id="v1",a="Alpha",b="Beta",aId="team-alpha",bId="team-beta",provider="Scores24",status="scheduled",start="2026-11-30T16:00:00Z",prices=[None,None]),**kw)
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
    def test_archive_binding_requires_real_distinct_team_ids(self):
        m=fixture()
        self.assertEqual(apply([m],[quote("A"),quote("B")])["changed"],1)
        self.assertEqual(m["priceInfo"]["rowBinding"],{k:m[k] for k in ("id","aId","bId","start","provider")})
        for patch in (dict(aId=None),dict(aId="-1"),dict(bId="team-alpha"),dict(bId=0)):
            m=fixture(**patch)
            result=apply([m],[quote("A"),quote("B")])
            self.assertEqual(result["changed"],0)
            self.assertEqual(result["activeArchiveRejectionDetails"]["recordsByFirstRejectedGate"],{"invalidFixtureTeamIds":2})
        m=fixture()
        del m["aId"]
        self.assertEqual(apply([m],[quote("A"),quote("B")])["changed"],0)
        self.assertEqual(m["prices"],[None,None])
    def test_never_mix(self):
        for kw in (dict(bookmaker="Other"),dict(checkedAt="2026-11-30T14:31:00Z"),dict(provider="Other"),dict(b="Other"),dict(phase="live")):
            self.assertEqual(apply([fixture()],[quote("A"),quote("B",**kw)])["changed"],0)
    def test_book_label_formatting_recovery_preserves_scope(self):
        m=fixture()
        records=[quote("A",bookmaker=" Example   Book "),quote("B",bookmaker="example book",price=2.1)]
        self.assertEqual(apply([m],records)["changed"],1)
        self.assertEqual(m["prices"],[1.9,2.1])
        self.assertEqual(m["priceInfo"]["period"],"match")
        self.assertEqual(m["priceInfo"]["sides"][0]["bookmaker"],m["priceInfo"]["sides"][1]["bookmaker"])
        self.assertEqual(M["pairs"]([fixture()],records,NOW),M["pairs"]([fixture()],list(reversed(records)),NOW))
        # Normalization must not hide contradictory snapshots or cross source IDs.
        self.assertEqual(apply([fixture()],records+[quote("A",bookmaker="EXAMPLE BOOK",price=2.2)])["changed"],0)
        for change in (dict(sourceMatchId="other"),dict(provider="other"),dict(bookmaker="Example-Book"),dict(checkedAt="2026-11-30T14:31:00Z")):
            self.assertEqual(apply([fixture()],[records[0],dict(records[1],**change)])["changed"],0)
        self.assertEqual(apply([fixture()],[quote("A",sourceMatchId=0),quote("B")])["changed"],0)
        self.assertEqual(apply([fixture()],[quote(s,bookmaker="not   disclosed") for s in ("A","B")])["changed"],0)
        live=fixture(status="live",start="2026-11-30T14:00:00Z")
        self.assertEqual(apply([live],[quote(s,phase="live",period="match-inplay") for s in ("A","B")])["changed"],1)
        self.assertEqual(live["priceInfo"]["period"],"match-inplay")

    def test_stale_and_historical(self):
        for kw in (dict(checkedAt="2026-11-30T13:59:00Z"),dict(checkedAt="2026-11-30T15:01:00Z"),dict(phase="close"),dict(observationBasis="last_price_change")):
            self.assertEqual(apply([fixture()],[quote("A",**kw),quote("B",**kw)])["changed"],0)
    def test_live_only(self):
        self.assertEqual(apply([fixture(status="live",start="2026-11-30T14:00:00Z")],[quote("A"),quote("B")])["changed"],0)
        self.assertEqual(apply([fixture(status="live",start="2026-11-30T14:00:00Z")],[quote("A",phase="live"),quote("B",phase="live")])["changed"],1)
    def test_placeholder_bookmaker_not_projected(self):
        for book in ("null","None","TBD","undefined","—","-","ไม่ระบุ","ไม่มีข้อมูล"):
            m=fixture()
            result=apply([m],[quote(s,bookmaker=book) for s in ("A","B")])
            self.assertEqual(result["changed"],0,book)
            self.assertEqual(result["activeArchiveRejectionDetails"]["recordsByFirstRejectedGate"],{"unnamedBookmaker":2})
        self.assertEqual(apply([fixture()],[quote(s,bookmakerStatus="not_disclosed") for s in ("A","B")])["changed"],0)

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

    def test_active_archive_gap_segments_reconcile(self):
        rows=[fixture(id="pair",country="Japan",competition="V League"),
              fixture(id="missing",country="Japan",competition="V League"),
              fixture(id="live",country="Poland",competition="PlusLiga",status="live",start="2026-11-30T14:00:00Z"),
              fixture(id="unknown"),fixture(id="closed",status="completed",country="Japan",competition="V League")]
        records=[quote("A",matchId="pair"),quote("B",matchId="pair"),
                 quote("A",matchId="live",phase="prematch")]
        result=apply(rows,records)
        segments=result["activeArchiveGapSegments"]
        self.assertEqual(segments["byStatus"]["scheduled"]["matches"],3)
        self.assertEqual(segments["byStatus"]["live"]["reasons"]["allRecordsRejectedByEligibility"],1)
        leagues={(x["country"],x["competition"]):x for x in segments["byLeague"]}
        self.assertEqual(leagues["Japan","V League"]["matches"],2)
        self.assertEqual(leagues["Japan","V League"]["reasons"]["eligibleArchivePair"],1)
        self.assertEqual(leagues["unknown","unknown"]["reasons"]["noMatchWinnerArchiveRecords"],1)
        for group in (segments["byStatus"].values(),segments["byLeague"]):
            self.assertEqual(sum(x["matches"] for x in group),result["activeFixtures"])
            for reason,count in result["activeArchiveGapReasons"].items():
                self.assertEqual(sum(x["reasons"][reason] for x in group),count)
        duplicate=apply([fixture(),fixture(status="live")],[])
        self.assertEqual(duplicate["activeArchiveGapSegments"]["byStatus"]["unknown"]["reasons"]["fixtureIdentityConflict"],1)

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
    def test_invalid_archive_ids_do_not_block_other_pairs(self):
        m=fixture()
        bad=[quote("A",matchId=v) for v in ([],{},None,True,123,""," ")]
        result=apply([m],bad+[quote("A"),quote("B",price=2.1)])
        self.assertEqual(result["changed"],1)
        self.assertEqual(m["prices"],[1.9,2.1])
        self.assertEqual(result["activeArchiveRejectionDetails"]["invalidArchiveMatchIds"],len(bad))
        self.assertEqual(result["activeArchiveGapReasons"]["eligibleArchivePair"],1)
        for sid in (True,False,[],{},""," "):
            self.assertEqual(apply([fixture()],[quote("A",sourceMatchId=sid),quote("B",sourceMatchId=sid)])["changed"],0)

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

class SuperlegaRoundTests(unittest.TestCase):
    def test_exact_reviewed_round_recovery(self):
        import copy,json
        manifest=json.loads((Path(__file__).resolve().parents[1]/"data/volleyball-superlega-official-round8-20261202.json").read_text())
        now=dt.datetime(2026,12,2,14,tzinfo=dt.timezone.utc)
        recover=M["recover_superlega_round"]
        rows=[dict(b,start=f["startUtc"],status="scheduled",gender="",round="") for f in manifest["fixtures"] for b in f["rows"] if f["matchNumber"]!=46]
        doc=dict(sport="volleyball",date="2026-12-03",matches=rows)
        # Ten provider rows for five official fixtures; never remove duplicates.
        baseline=copy.deepcopy(doc)
        result=recover(doc,manifest,now)
        self.assertEqual((result["matchedRows"],result["genderFilled"],result["roundFilled"]),(10,10,10))
        self.assertEqual(len(doc["matches"]),10)
        self.assertTrue(all(r["gender"]=="men" and r["fieldEvidence"]["round"]["officialMatchNumber"] in (43,44,45,47,48) for r in rows))
        self.assertEqual(recover(doc,manifest,now)["roundFilled"],0)
        existing=copy.deepcopy(baseline["matches"][0])
        existing["fieldEvidence"]={"round":{"provider":"Existing"},"gender":{"provider":"Existing"}}
        before=copy.deepcopy(existing)
        self.assertEqual(recover(dict(sport="volleyball",date="2026-12-03",matches=[existing]),manifest,now)["roundFilled"],0)
        self.assertEqual(existing,before)
        for kw in (dict(aId="wrong"),dict(start="2026-12-02T19:01:00Z"),dict(gender="women"),dict(round="Final"),dict(sourceConflicts=["disputed"]),dict(status="postponed")):
            sample=copy.deepcopy(baseline["matches"][0]);sample.update(kw)
            sample_doc=dict(sport="volleyball",date="2026-12-03",matches=[sample])
            before=copy.deepcopy(sample_doc)
            self.assertEqual(recover(sample_doc,manifest,now)["roundFilled"],0)
            self.assertEqual(sample_doc,before)
        sample=copy.deepcopy(baseline["matches"][0])
        dup=dict(sport="volleyball",date="2026-12-03",matches=[sample,copy.deepcopy(sample)])
        self.assertEqual(recover(dup,manifest,now)["matchedRows"],0)
        self.assertEqual(recover(copy.deepcopy(baseline),manifest,now+dt.timedelta(hours=49))["matchedRows"],0)
        self.assertEqual(recover(dict(baseline,date="2026-12-04"),manifest,now)["matchedRows"],0)
        fixture46=next(f for f in manifest["fixtures"] if f["matchNumber"]==46)
        r=dict(fixture46["rows"][0],start=fixture46["startUtc"],status="scheduled")
        self.assertEqual(recover(dict(sport="volleyball",date="2026-12-04",matches=[r]),manifest,now)["roundFilled"],1)

class CevRoundTests(unittest.TestCase):
    def test_ceV_verified_rounds(self):
        import copy,json
        manifest=json.loads((Path(__file__).resolve().parents[1]/"data/volleyball-cev-official-rounds-20261202.json").read_text())
        now=dt.datetime(2026,12,2,15,tzinfo=dt.timezone.utc)
        recover=M["recover_cev_round"]
        rows=[dict(b,start=f["startUtc"],status="scheduled",round="") for f in manifest["fixtures"] for b in f["rows"]]
        doc=dict(sport="volleyball",date="2026-12-03",matches=rows)
        baseline=copy.deepcopy(doc)
        result=recover(doc,manifest,now)
        self.assertEqual((result["reviewedRows"],result["matchedRows"],result["roundFilled"]),(7,7,7))
        self.assertEqual(len(doc["matches"]),7)
        self.assertEqual(sum(r["round"]=="16th Finals" for r in rows),5)
        self.assertEqual(sum(r["round"]=="Pool B" for r in rows),2)
        self.assertEqual(recover(doc,manifest,now)["roundFilled"],0)
        for change in (dict(aId="wrong"),dict(start="2026-12-01T19:00:00Z"),dict(gender="men"),dict(round="Final"),dict(sourceConflicts=["disputed"]),dict(status="postponed"),dict(fieldEvidence={"round":{"provider":"Other"}})):
            sample=copy.deepcopy(baseline["matches"][0]);sample.update(change)
            d=dict(sport="volleyball",date="2026-12-03",matches=[sample]);before=copy.deepcopy(d)
            self.assertEqual(recover(d,manifest,now)["roundFilled"],0)
            self.assertEqual(d,before)
        sample=copy.deepcopy(baseline["matches"][0])
        duplicate=dict(sport="volleyball",date="2026-12-03",matches=[sample,copy.deepcopy(sample)])
        self.assertEqual(recover(duplicate,manifest,now)["matchedRows"],0)
        self.assertEqual(recover(copy.deepcopy(baseline),manifest,now+dt.timedelta(days=3))["matchedRows"],0)
        invalid=copy.deepcopy(manifest);invalid["fixtures"][0]["officialSource"]="https://example.com"
        self.assertEqual(recover(copy.deepcopy(baseline),invalid,now)["roundFilled"],6)

class TvfMetadataTests(unittest.TestCase):
    def test_exact_official_fixture_metadata(self):
        import copy,json
        manifest=json.loads((Path(__file__).resolve().parents[1]/"data/volleyball-tvf-official-fixtures-20261205.json").read_text())
        rows=[dict(f["binding"],status="scheduled",gender="",round="") for f in manifest["fixtures"]]
        doc=dict(sport="volleyball",date="2026-12-05",matches=rows)
        now=dt.datetime(2026,12,5,4,tzinfo=dt.timezone.utc)
        baseline=copy.deepcopy(doc)
        recover=M["recover_tvf_metadata"]
        res=recover(doc,manifest,now)
        self.assertEqual((res["matchedRows"],res["genderFilled"],res["roundFilled"]),(6,6,6))
        self.assertTrue(all(r["gender"]=="men" and r["round"]=="Regular Season - Round 9" for r in rows))
        self.assertTrue(all(r["fieldEvidence"]["round"]["verifiedDate"]=="2026-12-05" for r in rows))
        self.assertTrue(all(r["fieldEvidence"]["round"]["officialRound"]==9 and r["fieldEvidence"]["round"]["roundSource"]==manifest["roundSource"] for r in rows))
        self.assertEqual(recover(doc,manifest,now)["roundFilled"],0)
        invalid_round=copy.deepcopy(manifest);invalid_round["officialRound"]=10
        self.assertEqual(recover(copy.deepcopy(baseline),invalid_round,now)["matchedRows"],0)
        for change in (dict(aId="wrong"),dict(start="2026-12-05T19:00:00+07:00"),dict(gender="women"),dict(round="Final"),dict(status="postponed"),dict(sourceConflicts=["disputed"]),dict(fieldEvidence={"round":{"provider":"Existing"},"gender":{"provider":"Existing"}})):
            r=dict(baseline["matches"][0],**change)
            before=copy.deepcopy(r)
            self.assertEqual(recover(dict(baseline,matches=[r]),manifest,now)["roundFilled"],0)
            self.assertEqual(r,before)
        self.assertEqual(recover(copy.deepcopy(baseline),manifest,now-dt.timedelta(days=1))["matchedRows"],0)
        r=baseline["matches"][0]
        self.assertEqual(recover(dict(baseline,matches=[r,copy.deepcopy(r)]),manifest,now)["matchedRows"],0)
        invalid=copy.deepcopy(manifest);invalid["fixtures"][0]["officialStart"]="2026-12-05T13:00:00+03:00"
        self.assertEqual(recover(copy.deepcopy(baseline),invalid,now)["matchedRows"],5)

class RoundManifestIntegrityTests(unittest.TestCase):
    def test_duplicate_official_identity_quarantines_distinct_provider_bindings(self):
        import copy,json
        root=Path(__file__).resolve().parents[1]/"data"
        cases=(
            ("volleyball-superlega-official-round8-20261202.json","recover_superlega_round","2026-12-03",dt.datetime(2026,12,2,14,tzinfo=dt.timezone.utc)),
            ("volleyball-cev-official-rounds-20261202.json","recover_cev_round","2026-12-03",dt.datetime(2026,12,2,15,tzinfo=dt.timezone.utc)),
            ("volleyball-tvf-official-fixtures-20261205.json","recover_tvf_metadata","2026-12-05",dt.datetime(2026,12,5,4,tzinfo=dt.timezone.utc)),
        )
        for filename,fn,day,now in cases:
            with self.subTest(source=fn):
                manifest=json.loads((root/filename).read_text())
                fixture=manifest["fixtures"][0]
                duplicate=copy.deepcopy(fixture)
                if fn=="recover_tvf_metadata":
                    original=dict(fixture["binding"],status="scheduled",gender="",round="")
                    duplicate["binding"]["id"]+="duplicate"
                else:
                    original=dict(fixture["rows"][0],start=fixture["startUtc"],status="scheduled",round="")
                    if fn=="recover_superlega_round":original["gender"]=""
                    duplicate["rows"]=[dict(fixture["rows"][0],id="duplicate")]
                doc=dict(sport="volleyball",date=day,matches=[original])
                self.assertEqual(M[fn](copy.deepcopy(doc),manifest,now)["matchedRows"],1)
                manifest["fixtures"].append(duplicate)
                before=copy.deepcopy(doc)
                self.assertEqual(M[fn](doc,manifest,now)["matchedRows"],0)
                self.assertEqual(doc,before)
                manifest["fixtures"].pop()
                self.assertEqual(M[fn](doc,manifest,now.replace(tzinfo=None))["matchedRows"],0)
                self.assertEqual(doc,before)

if __name__=="__main__":
    unittest.main()
