import unittest
import runpy
from pathlib import Path

audit=runpy.run_path(str(Path(__file__).with_name("volleyball-column-audit.py")))["audit"]

class AuditTests(unittest.TestCase):
    def row(self,**kw):
        return dict(dict(id="m",aId="a",bId="b",start="2026-11-30T14:00:00Z",status="scheduled",date="2026-11-30",a="A",b="B"),**kw)
    def test_reviewed_cev_alias_diagnostics(self):
        from copy import deepcopy
        from datetime import datetime,timezone
        now=datetime(2026,12,10,4,tzinfo=timezone.utc)
        proof=dict(provider="CEV",identityBasis="exact_reviewed_cev_dec10_cl_provider_fixture",officialMatchCode="CLVM 21",season="2027",verifiedDate="2026-12-10",source="https://www-old.cev.eu/Competition-Area/CompetitionView.aspx?ID=1947",officialStart="2026-12-09T18:00:00+00:00")
        a=self.row(id="scores24-volleyball-77236466",provider="Scores24",date="2026-12-10",start="2026-12-09T18:00:00Z",gender="men",round="Pool A",status="completed",score=[3,0],fieldEvidence={"gender":deepcopy(proof),"round":deepcopy(proof)})
        b=self.row(id="betapilive-volleyball-6b0f7ba3cdd963bcfc47fde5",provider="Betapilive",date="2026-12-10",start="2026-12-10T01:00:00+07:00",gender="men",round="Pool A",fieldEvidence={"gender":deepcopy(proof),"round":deepcopy(proof)})
        rows=[a,b];original=deepcopy(rows)
        raw=audit({"matches":rows},{},now)
        self.assertEqual(raw["matches"],2)
        self.assertEqual(raw["reviewedCevDuplicates"]["groups"],1)
        self.assertEqual(raw["reviewedCevDuplicates"]["statusMismatches"],1)
        self.assertEqual(rows,original)
        result=audit({"matches":[a,dict(b,status="completed",score=[0,3])]}, {},now)["reviewedCevDuplicates"]
        self.assertEqual(result["conflictingFinalScores"],1)
        for patch in (dict(start="2026-12-10T02:00:00+07:00"),dict(sourceConflicts=["dispute"]),dict(aId="-1"),dict(round="Final"),dict(fieldEvidence={"gender":proof}),dict(provider="Scores24")):
            self.assertEqual(audit({"matches":[a,dict(b,**patch)]},{},now)["reviewedCevDuplicates"]["groups"],0,patch)
        self.assertEqual(audit({"matches":[a,b,dict(b,id="extra")]},{},now)["reviewedCevDuplicates"]["groups"],0)
        mod=runpy.run_path(str(Path(__file__).with_name("volleyball-all-column-recovery.py")))
        report=mod["report"]({"2026-12-10":{"audit":raw,"recovered":{},"formStatus":"missing","archiveStatus":"missing"}},now)
        self.assertEqual(report["dates"]["2026-12-10"]["reviewedCevDuplicates"],raw["reviewedCevDuplicates"])

    def test_reviewed_cev_final_candidate(self):
        from copy import deepcopy
        from datetime import datetime,timezone
        now=datetime(2026,12,10,5,tzinfo=timezone.utc)
        mod=runpy.run_path(str(Path(__file__).with_name("volleyball-column-audit.py")))
        proof=dict(provider="CEV",identityBasis="exact_reviewed_cev_dec10_cl_provider_fixture",officialMatchCode="CLVM 21",season="2027",verifiedDate="2026-12-10",source="https://www-old.cev.eu/Competition-Area/CompetitionView.aspx?ID=1947",officialStart="2026-12-09T18:00:00+00:00")
        def fixture(mid,provider,**kw):
            a,b,aid,bid,source,code,round_name=mod["CEV_FINAL_REVIEW_BINDINGS"][mid]
            return self.row(id=mid,provider=provider,a=a,b=b,aId=aid,bId=bid,source=source,date="2026-12-10",start="2026-12-09T18:00:00Z",gender="men",round=round_name,fieldEvidence={"gender":deepcopy(proof),"round":deepcopy(proof)},**kw)
        final=fixture("scores24-volleyball-77236466","Scores24",status="completed",score=[3,1],periodScores=[[25,25,25,25],[22,21,27,19]],winner=1,checkedAt="2026-12-10T03:33:00Z")
        old=fixture("betapilive-volleyball-6b0f7ba3cdd963bcfc47fde5","Betapilive",status="scheduled",score=[None,None],periodScores=[[],[]],checkedAt="2026-12-09T09:56:00Z")
        rows=[final,old];before=deepcopy(rows)
        raw=audit({"matches":rows},{},now)
        self.assertEqual(raw["reviewedFinalCandidates"]["count"],1)
        candidate=raw["reviewedFinalCandidates"]["fixtures"][0]
        self.assertEqual(candidate["proposedScore"],[3,1])
        self.assertEqual(candidate["targetMatchId"],old["id"])
        self.assertEqual(candidate["resultSource"],final["source"])
        self.assertEqual(rows,before)
        view=mod["effective_result_view"]({"matches":rows},now)
        self.assertEqual((view["sourceRows"],view["analysisRows"]),(2,1))
        self.assertEqual(view["matches"][0]["id"],final["id"])
        self.assertEqual(view["matches"][0]["analysisAliasReview"]["matchId"],old["id"])
        self.assertEqual(view["resolvedAliases"][0]["retainedMatchId"],final["id"])
        view["matches"][0]["score"][0]=99
        self.assertEqual(rows,before)
        for patch in (dict(aId="wrong"),dict(status="live"),dict(score=[0,0]),dict(checkedAt="2026-12-10T04:00:00Z")):
            self.assertEqual(mod["effective_result_view"]({"matches":[final,dict(old,**patch)]},now)["analysisRows"],2)
        self.assertEqual(mod["effective_result_view"]({"matches":[final,old,old]},now)["analysisRows"],0)
        self.assertEqual(raw["effectiveResultView"]["analysisRows"],1)
        self.assertEqual(raw["effectiveResultView"]["matchIds"],[final["id"]])
        self.assertEqual(raw["effectiveResultView"]["statuses"],{"completed":1})
        self.assertNotIn("matches",raw["effectiveResultView"])
        for patch in (dict(aId="bad"),dict(source="https://example.org"),dict(checkedAt="2026-12-09T16:00:00Z"),dict(checkedAt="2026-12-11T00:00:00Z"),dict(winner=2),dict(periodScores=[[25,25,25,25],[22,21,25,19]]),dict(score=[3,0])):
            self.assertEqual(audit({"matches":[dict(final,**patch),old]},{},now)["reviewedFinalCandidates"]["count"],0,patch)
        for patch in (dict(b="Wrong"),dict(score=[0,0]),dict(winner=1),dict(status="live"),dict(checkedAt="2026-12-10T04:00:00Z")):
            self.assertEqual(audit({"matches":[final,dict(old,**patch)]},{},now)["reviewedFinalCandidates"]["count"],0,patch)
        report=runpy.run_path(str(Path(__file__).with_name("volleyball-all-column-recovery.py")))["report"]({"2026-12-10":{"audit":raw,"recovered":{},"formStatus":"missing","archiveStatus":"missing"}},now)
        self.assertEqual(report["dates"]["2026-12-10"]["reviewedFinalCandidates"],raw["reviewedFinalCandidates"])

    def test_overdue_status_review(self):
        from copy import deepcopy
        from datetime import datetime,timezone
        now=datetime(2026,12,10,5,tzinfo=timezone.utc)
        mod=runpy.run_path(str(Path(__file__).with_name("volleyball-column-audit.py")))
        def row(mid,**kw):
            return self.row(**dict(dict(id=mid,date="2026-12-10",start="2026-12-10T01:00:00Z",checkedAt="2026-12-09T23:00:00Z",provider="Betapilive"),**kw))
        rows=[row("candidate"),row("old"),row("fresh",checkedAt="2026-12-10T04:00:00Z"),row("invalid",checkedAt="2026-12-11T00:00:00Z"),row("boundary",start="2026-12-10T03:00:00Z"),row("grace",start="2026-12-10T03:01:00Z"),row("final",status="completed"),row("postponed",status="postponed"),row("unconfirmed",kickoffConfirmed=False),row("conflict",sourceConflicts=["dispute"]),row("naive",start="2026-12-10T01:00:00"),row("wrongday",date="2026-12-11"),row("duplicate"),row("duplicate")]
        original=deepcopy(rows)
        result=mod["overdue_status_review"](rows,[{"targetMatchId":"candidate","resultMatchId":"confirmed"}],now)
        self.assertEqual(result["count"],5)
        self.assertEqual(result["byReason"],{"validated_final_candidate":1,"last_observation_before_kickoff":2,"scheduled_after_kickoff":1,"invalid_observation_time":1})
        self.assertEqual(result["byProvider"],{"Betapilive":5})
        self.assertEqual(result["fixtures"][0]["resultMatchId"],"confirmed")
        self.assertEqual(rows,original)
        raw=audit({"matches":rows},{},now)
        self.assertEqual(raw["overdueStatusReview"]["count"],5)
        summary=runpy.run_path(str(Path(__file__).with_name("volleyball-all-column-recovery.py")))["report"]({"2026-12-10":{"audit":raw,"recovered":{},"formStatus":"missing","archiveStatus":"missing"}},now)
        self.assertEqual(summary["dates"]["2026-12-10"]["overdueStatusReview"],raw["overdueStatusReview"])

    def test_analysis_board_summary(self):
        from copy import deepcopy
        from datetime import datetime,timezone
        mod=runpy.run_path(str(Path(__file__).with_name("volleyball-column-audit.py")))
        rows=[self.row(id="first",date="2026-12-10",country="Italy",competition="League",gender="men",start="2026-12-09T18:00:00Z",status="completed"),self.row(id="last",date="2026-12-10",country="Italy",competition="League",gender="men",start="2026-12-10T21:30:00+07:00"),self.row(id="postponed",date="2026-12-10",country="Italy",competition="League",gender="men",start="2026-12-10T23:30:00+07:00",status="postponed"),self.row(id="women",date="2026-12-10",country="Italy",competition="League",gender="women",start="2026-12-10T03:00:00Z",timeValid=False)]
        before=deepcopy(rows)
        raw=audit({"matches":rows},{},datetime(2026,12,10,5,tzinfo=timezone.utc))
        view=raw["effectiveResultView"]
        self.assertEqual(view["matchIds"],["first","last","postponed","women"])
        self.assertEqual(view["statuses"],{"completed":1,"postponed":1,"scheduled":2})
        self.assertEqual(view["analysisRows"],sum(x["matches"] for x in view["byLeague"]))
        men,women=view["byLeague"]
        self.assertEqual(men["firstStart"],"2026-12-10T01:00:00+07:00")
        self.assertEqual(men["lastStart"],"2026-12-10T21:30:00+07:00")
        self.assertIsNone(women["firstStart"])
        self.assertEqual(rows,before)
        self.assertEqual(raw["matches"],4)

    def test_lebanon_postponed_gender_only(self):
        from copy import deepcopy
        from datetime import datetime,timezone
        mod=runpy.run_path(str(Path(__file__).with_name("volleyball-all-column-recovery.py")))
        now=datetime(2026,12,10,8,tzinfo=timezone.utc);day="2026-12-10"
        rows=[]
        for native,(a,b,aid,bid,slug,clock,fixture_slug) in mod["LEBANON_DEC10_POSTPONED"].items():
            rows.append(dict(id="betapilive-volleyball-"+native,a=a,b=b,aId=aid,bId=bid,source="https://stats.betapilive.com/volleyball/match/"+slug+"-"+native,provider="Betapilive",country="Lebanon",competition="Lebanon. 1st Division",discipline="teams",date=day,status="postponed",start="2026-12-09T"+clock+":00Z",checkedAt="2026-12-09T09:56:00Z",timeValid=False,kickoffConfirmed=False,gender="",round="",score=[None,None]))
        def doc(rows):return dict(sport="volleyball",date=day,matches=rows)
        before=deepcopy(rows)
        self.assertEqual(mod["recover"](doc(rows),now),{"gender":4})
        for old,new in zip(before,rows):
            self.assertEqual(new["gender"],"men")
            self.assertEqual(new["fieldEvidence"]["gender"]["scope"],"gender_only_no_kickoff_or_result_confirmation")
            self.assertEqual({k:v for k,v in new.items() if k not in ("gender","fieldEvidence")},{k:v for k,v in old.items() if k not in ("gender","fieldEvidence")})
        self.assertEqual(mod["recover"](doc(rows),now),{})
        for patch in (dict(aId="wrong"),dict(b="Other"),dict(status="scheduled"),dict(start="2026-12-09T17:31:00Z"),dict(sourceConflicts=["disputed"]),dict(checkedAt="2099-01-01T00:00:00Z"),dict(gender="women"),dict(fieldEvidence={"gender":{"provider":"Other"}})):
            r=dict(before[0],**patch);old=deepcopy(r)
            self.assertFalse(mod["recover_postponed_lebanon_gender"](r,day,now),patch)
            self.assertEqual(r,old)
        self.assertEqual(mod["recover"](doc([before[0],deepcopy(before[0])]),now),{})

    def test_domestic_dec10_exact_metadata(self):
        import copy
        from datetime import datetime,timezone
        from zoneinfo import ZoneInfo
        mod=runpy.run_path(str(Path(__file__).with_name("volleyball-all-column-recovery.py")))
        now=datetime(2026,12,10,8,tzinfo=timezone.utc);day="2026-12-10";rows=[]
        for native,(a,b,aid,bid,slug,country,competition,zone,start,round_name,provider,source,corroboration,code) in mod["DOMESTIC_DEC10"].items():
            local=datetime.fromisoformat(start).replace(tzinfo=ZoneInfo(zone))
            rows.append(dict(id="betapilive-volleyball-"+native,a=a,b=b,aId=aid,bId=bid,source="https://stats.betapilive.com/volleyball/match/"+slug+"-"+native,provider="Betapilive",competition=competition,country=country,date=day,discipline="teams",start=local.isoformat(),checkedAt="2026-12-09T09:56:00Z",status="scheduled",gender="",round=""))
        doc=dict(sport="volleyball",date=day,matches=rows)
        before=copy.deepcopy(doc)
        self.assertEqual(mod["recover_domestic_dec10"](doc,now),{"gender":11,"round":10})
        self.assertEqual([r["round"] for r in rows],["Round 11"]*5+["Quarter-finals","Round 7","","Round 5","Regular Season - Round 2","Regular Season"])
        island=rows[-1]
        self.assertEqual(island["fieldEvidence"]["gender"]["venueTimeZone"],"Atlantic/Reykjavik")
        self.assertEqual(island["fieldEvidence"]["round"]["source"],"https://bli-web.dataproject.com/CompetitionMatches.aspx?ID=142&PID=209")
        self.assertEqual(mod["recover_domestic_dec10"](doc,now),{})
        for patch in (dict(aId="wrong"),dict(b="HK Women"),dict(start="2026-12-09T19:01:00Z"),dict(gender="women"),dict(sourceConflicts=["disputed"])):
            row=dict(before["matches"][-1],**patch);original=copy.deepcopy(row)
            self.assertEqual(mod["recover_domestic_dec10"](dict(before,matches=[row]),now),{},patch)
            self.assertEqual(row,original)
        for patch in (dict(aId="wrong"),dict(bId="wrong"),dict(start="2026-12-10T00:00:00Z"),dict(gender="women"),dict(sourceConflicts=["conflict"]),dict(status="postponed"),dict(checkedAt="2099-01-01T00:00:00Z"),dict(source="https://example.org"),dict(fieldEvidence={"gender":{"provider":"Other"}})):
            row=dict(before["matches"][0],**patch);original=copy.deepcopy(row)
            self.assertEqual(mod["recover_domestic_dec10"](dict(before,matches=[row]),now),{})
            self.assertEqual(row,original)
        self.assertEqual(mod["recover_domestic_dec10"](dict(before,matches=[before["matches"][0],copy.deepcopy(before["matches"][0])]),now),{})
        row=dict(before["matches"][1],round="Final");original=copy.deepcopy(row)
        self.assertEqual(mod["recover_domestic_dec10"](dict(before,matches=[row]),now),{})
        self.assertEqual(row,original)

    def test_national_dec10_exact_metadata(self):
        import copy
        from datetime import datetime,timezone
        from zoneinfo import ZoneInfo
        mod=runpy.run_path(str(Path(__file__).with_name("volleyball-all-column-recovery.py")))
        now=datetime(2026,12,10,7,tzinfo=timezone.utc)
        day="2026-12-10";rows=[]
        for native,(a,b,aid,bid,slug,country,competition,zone,clock,round_name,code) in mod["NATIONAL_DEC10"].items():
            local=datetime.fromisoformat(day+"T"+clock+":00").replace(tzinfo=ZoneInfo(zone))
            rows.append(dict(id="betapilive-volleyball-"+native,a=a,b=b,aId=aid,bId=bid,source="https://stats.betapilive.com/volleyball/match/"+slug+"-"+native,provider="Betapilive",competition=competition,country=country,date=day,discipline="teams",start=local.isoformat(),checkedAt="2026-12-10T06:21:00Z",status="scheduled",gender="",round=""))
        doc=dict(sport="volleyball",date=day,matches=rows)
        before=copy.deepcopy(doc)
        self.assertEqual(mod["recover_national_dec10"](doc,now),{"gender":5,"round":5})
        self.assertEqual(sum(r["round"]=="Regular Season - Round 10" for r in rows),4)
        self.assertEqual(rows[-1]["round"],"Quarter-finals")
        self.assertEqual(mod["recover_national_dec10"](doc,now),{})
        for patch in (dict(aId="wrong"),dict(bId="wrong"),dict(start="2026-12-10T00:00:00Z"),dict(gender="women"),dict(round="Final"),dict(sourceConflicts=["conflict"]),dict(status="postponed"),dict(checkedAt="2099-01-01T00:00:00Z"),dict(source="https://example.org"),dict(fieldEvidence={"gender":{"provider":"Other"}})):
            row=dict(before["matches"][0],**patch);original=copy.deepcopy(row)
            self.assertEqual(mod["recover_national_dec10"](dict(before,matches=[row]),now),{})
            self.assertEqual(row,original)
        self.assertEqual(mod["recover_national_dec10"](dict(before,matches=[before["matches"][0],copy.deepcopy(before["matches"][0])]),now),{})

    def test_missing_and_not_applicable(self):
        a=audit({"matches":[self.row()]},{})["columns"]
        self.assertEqual(a["rankA"]["missing"],1)
        self.assertEqual(a["score"]["notApplicable"],1)
        self.assertEqual(a["drawsA"]["notApplicable"],1)
    def test_zero_record(self):
        a=audit({"matches":[self.row(standings=[dict(rank=1,wins=0,losses=0,points=0),None])]}, {})["columns"]
        self.assertEqual(a["winsA"]["available"],1)
        self.assertEqual(a["pointsA"]["available"],1)
        self.assertEqual(a["rankB"]["missing"],1)
    def test_mismatched_form(self):
        row=self.row()
        f={"matches":{"m":{"ids":["a","other"],"start":row["start"],"previous":[{"rank":1},None],"records":[[2,0,1],[1,0,2]]}}}
        a=audit({"matches":[row]},f)["columns"]
        self.assertEqual(a["previousRankA"]["missing"],1)
        self.assertEqual(a["winsA"]["missing"],1)
    def test_matching_form(self):
        row=self.row()
        f={"matches":{"m":{"ids":["a","b"],"start":row["start"],"previous":[{"rank":1},None],"records":[[2,0,1],[1,0,2]]}}}
        a=audit({"matches":[row]},f)["columns"]
        self.assertEqual(a["previousRankA"]["available"],1)
        self.assertEqual(a["winsA"]["available"],1)
        self.assertEqual(a["lossesB"]["available"],1)

    def test_string_scores_and_sets(self):
        r=self.row(status="completed",score=["3","0"],periodScores=[["25","25","25"],["10","20","22"]])
        a=audit({"matches":[r]}, {})["columns"]
        self.assertEqual(a["score"]["available"],1)
        self.assertEqual(a["periodScores"]["available"],1)
    def test_missing_set_scores(self):
        r=self.row(status="completed",score=["3","1"],periodScores=[["25"],[]])
        a=audit({"matches":[r]}, {})["columns"]
        self.assertEqual(a["periodScores"]["missing"],1)

    def test_russian_superliga_reviewed_scope(self):
        from copy import deepcopy
        from datetime import datetime,timezone
        mod=runpy.run_path(str(Path(__file__).with_name("volleyball-all-column-recovery.py")))
        now=datetime(2026,12,10,8,tzinfo=timezone.utc);day="2026-12-10"
        source="https://scores24.live/en/volleyball/m-10-12-2026-alpha-beta"
        ctx=dict(provider="Scores24",providerMatchId="123",leagueSlug="russia-superliga",leagueName="Superliga",tableKey="Scores24|volleyball|russia-superliga",sourceTeamIds=["101","102"],teamIds=["101","102"],source=source)
        row=dict(id="scores24-volleyball-123",provider="Scores24",source=source,country="Russia",countryBasis="league",competition="Superliga",discipline="teams",date=day,status="scheduled",start="2026-12-10T16:00:00Z",time="23:00",checkedAt="2026-12-10T07:00:00Z",aId="101",bId="102",a="Zenit Kazan",b="Dinamo Moscow",gender="",sourceContexts=[ctx])
        def doc(r):return dict(sport="volleyball",date=day,matches=[r])
        sample=deepcopy(row)
        self.assertEqual(mod["recover"](doc(sample),now),{"gender":1})
        self.assertEqual(sample["gender"],"men")
        self.assertEqual(sample["fieldEvidence"]["gender"]["basis"],"reviewed_exact_russian_mens_superliga_scope")
        self.assertEqual(mod["recover"](doc(sample),now),{})
        for patch in (dict(a="Zenit Kazan (Women)"),dict(competition="Superliga, women"),dict(countryBasis="venue"),dict(sourceContexts=[dict(ctx,leagueSlug="russia-superliga-women")]),dict(sourceContexts=[dict(ctx,teamIds=["102","101"])]),dict(sourceContexts=[dict(ctx,tableEligible=False)]),dict(sourceContexts=[ctx,ctx]),dict(aId="-3"),dict(sourceConflicts=["conflict"]),dict(checkedAt="2026-12-10T08:01:00Z"),dict(kickoffConfirmed=False),dict(status="postponed")):
            r=dict(row,**patch);before=deepcopy(r)
            self.assertEqual(mod["recover"](doc(r),now),{},patch)
            self.assertEqual(r,before)
        self.assertIsNone(mod["reviewed_russia_gender"](row,datetime(2027,1,1,tzinfo=timezone.utc)))

    def test_current_price_gap_reasons(self):
        from copy import deepcopy
        from datetime import datetime,timezone
        now=datetime(2026,11,30,12,tzinfo=timezone.utc)
        mod=runpy.run_path(str(Path(__file__).with_name("volleyball-column-audit.py")))
        quote=dict(checkedAt="2026-11-30T11:30:00Z",phase="prematch",sameBookmaker=True,sides=[dict(bookmaker="Book",price=1.8),dict(bookmaker="Book",price=2.0)])
        base=self.row(provider="Scores24",competition="League",prices=[1.8,2.0],priceInfo=quote)
        cases=[
            ("no_selected_quote",{"priceInfo":None},{}),
            ("fixture_conflict_or_unconfirmed",{"sourceConflicts":["disputed"]},{}),
            ("invalid_kickoff",{"start":"bad"},{}),
            ("wrong_market",{},{"market":"total"}),
            ("bookmaker_not_disclosed",{},{"bookmakerStatus":"not_disclosed"}),
            ("identity_mismatch",{},{"rowBinding":{"id":"wrong"}}),
            ("invalid_price_pair",{"prices":[1.8,None]},{}),
            ("unnamed_or_mixed_bookmaker",{},{"sameBookmaker":False}),
            ("unverified_or_conflicting_quote",{},{"identityVerified":False}),
            ("invalid_observation_time",{},{"checkedAt":"2026-11-30T12:01:00Z"}),
            ("expired_quote",{},{"checkedAt":"2026-11-30T10:59:59Z"}),
            ("historical_quote",{},{"phase":"opening"}),
            ("phase_mismatch",{},{"phase":"live"}),
        ]
        rows=[base]
        for reason,patch,qpatch in cases:
            r=dict(base,id=reason,priceInfo=dict(quote,**qpatch))
            r.update(patch)
            self.assertEqual(mod["fresh_pair_reason"](r,now),reason)
            self.assertFalse(mod["fresh_pair"](r,now))
            rows.append(r)
        rows.append(dict(base,id="espn-volleyball-123",provider="ESPN",aId="-1"))
        rows.append(dict(base,id="finished",status="completed",priceInfo=None))
        before=deepcopy(rows)
        result=audit({"matches":rows},{},now)
        gaps=result["freshPriceGaps"]
        self.assertEqual(gaps["count"],len(cases)+1)
        self.assertEqual(gaps["count"],result["columns"]["freshPrice"]["missing"])
        self.assertEqual(gaps["byReason"],{**{reason:1 for reason,_,_ in cases},"unresolved_team":1})
        self.assertEqual(gaps["byProvider"],{"Scores24":len(cases),"ESPN":1})
        self.assertEqual(result["columns"]["freshPrice"]["available"],1)
        self.assertEqual(rows,before)
        report=runpy.run_path(str(Path(__file__).with_name("volleyball-all-column-recovery.py")))["report"]({"2026-11-30":{"audit":result,"recovered":{},"formStatus":"missing","archiveStatus":"missing"}},now)
        self.assertEqual(report["dates"]["2026-11-30"]["freshPriceGaps"],gaps)

    def test_fresh_price_not_same_as_recorded(self):
        from datetime import datetime, timezone
        now=datetime(2026,11,30,12,tzinfo=timezone.utc)
        q=dict(checkedAt="2026-11-30T11:30:00Z",phase="prematch",sameBookmaker=True,sides=[dict(bookmaker="Book",price=1.8),dict(bookmaker="Book",price=2.0)])
        r=self.row(prices=[1.8,2.0],priceInfo=q)
        report=audit({"matches":[r]}, {},now)
        self.assertEqual(report["columns"]["freshPrice"]["available"],1)
        q["checkedAt"]="2026-11-30T10:30:00Z"
        report=audit({"matches":[r]}, {},now)
        self.assertEqual(report["columns"]["priceA"]["available"],1)
        self.assertEqual(report["columns"]["freshPrice"]["missing"],1)
        self.assertIn("MoviOdds",report["sourceRoutes"]["freshPrice"])
    def test_wrong_phase_and_mixed_books(self):
        from datetime import datetime, timezone
        now=datetime(2026,11,30,12,tzinfo=timezone.utc)
        q=dict(checkedAt="2026-11-30T11:30:00Z",phase="prematch",sides=[dict(bookmaker="Book",price=1.8),dict(bookmaker="Book",price=2.0)])
        r=self.row(status="live",start="2026-11-30T11:00:00Z",prices=[1.8,2.0],priceInfo=q)
        self.assertEqual(audit({"matches":[r]}, {},now)["columns"]["freshPrice"]["missing"],1)
        q["phase"]="live"
        self.assertEqual(audit({"matches":[r]}, {},now)["columns"]["freshPrice"]["available"],1)
        q["sides"][1]["bookmaker"]="Other"
        self.assertEqual(audit({"matches":[r]}, {},now)["columns"]["freshPrice"]["missing"],1)
    def test_finished_not_required_fresh(self):
        self.assertEqual(audit({"matches":[self.row(status="completed")]}, {})["columns"]["freshPrice"]["notApplicable"],1)

    def test_set_recovery_priority(self):
        from copy import deepcopy
        from datetime import datetime,timezone
        now=datetime(2026,12,10,7,tzinfo=timezone.utc)
        def row(mid,**kw):
            return self.row(**dict(dict(id=mid,provider="Betapilive",country="Brazil",competition="League",source="https://example.org/match/"+mid,date="2026-12-10",start="2026-12-10T01:00:00Z",checkedAt="2026-12-10T06:00:00Z",status="completed",score=[3,1],winner=1,periodScores=[[],[]]),**kw))
        rows=[row("final"),row("live",status="live",score=[1,0],winner=None),row("bad-total",score=[2,2]),row("conflict",sourceConflicts=["conflict"]),row("future",checkedAt="2026-12-10T08:00:00Z"),row("duplicate"),row("duplicate"),row("complete",periodScores=[[25,25,20,25],[20,20,25,20]])]
        before=deepcopy(rows)
        result=audit({"matches":rows},{},now)
        q=result["setRecoveryPriority"]
        self.assertEqual(q["count"],5)
        self.assertEqual(q["byPriority"],{"completed_verified_total":1,"final_total_review":1,"live_observation_only":1,"identity_or_observation_review":2})
        self.assertEqual(q["fixtures"][0]["matchId"],"final")
        self.assertEqual(q["fixtures"][0]["finalScore"],[3,1])
        self.assertTrue(all(r["finalScore"] is None for r in q["fixtures"][1:]))
        self.assertEqual(rows,before)
        report=runpy.run_path(str(Path(__file__).with_name("volleyball-all-column-recovery.py")))["report"]({"2026-12-10":{"audit":result,"recovered":{},"formStatus":"missing","archiveStatus":"missing"}},now)
        self.assertEqual(report["dates"]["2026-12-10"]["setRecoveryPriority"],q)

    def test_set_score_gap_diagnostics(self):
        import copy
        from datetime import datetime,timezone
        now=datetime(2026,12,10,7,tzinfo=timezone.utc)
        def row(mid,**kw):
            return self.row(**dict(dict(id=mid,provider="Scores24",status="completed",score=[3,0],periodScores=[[25,25,25],[20,20,20]]),**kw))
        rows=[row("ok"),row("conflict",sourceConflicts=["disputed"]),row("bad-final",score=[2,2]),row("structure",periodScores={"a":[25]}),row("missing",periodScores=[[],[]]),row("unequal",periodScores=[[25,25],[20]]),row("bad-score",periodScores=[[25,25,25],[20,"x",20]]),row("truncated",periodScores=[[25],[20]]),row("sequence",periodScores=[[25,20,25],[20,25,20]]),row("live",provider="Betapilive",status="live",score=[0,0],periodScores=[[],[]]),row("scheduled",status="scheduled",periodScores=[[],[]])]
        before=copy.deepcopy(rows)
        raw=audit({"matches":rows},{},now)
        gaps=raw["setScoreGaps"]
        self.assertEqual(gaps["count"],raw["columns"]["periodScores"]["missing"])
        self.assertEqual(gaps["count"],9)
        self.assertEqual(gaps["byProvider"],{"Scores24":8,"Betapilive":1})
        self.assertEqual(gaps["byReason"],{"source_conflict":1,"invalid_final_score":1,"invalid_set_structure":1,"no_set_scores":2,"unequal_side_lengths":1,"invalid_set_score":1,"set_count_mismatch":1,"set_sequence_mismatch":1})
        self.assertEqual(rows,before)
        mod=runpy.run_path(str(Path(__file__).with_name("volleyball-all-column-recovery.py")))
        self.assertEqual(mod["report"]({"2026-12-10":{"audit":raw,"recovered":{},"formStatus":"missing","archiveStatus":"missing"}},now)["dates"]["2026-12-10"]["setScoreGaps"],gaps)

    def test_truncated_completed_sets(self):
        r=self.row(status="completed",score=["3","1"],periodScores=[["25"],["20"]])
        a=audit({"matches":[r]}, {})["columns"]
        self.assertEqual(a["periodScores"]["missing"],1)

    def test_kickoff_and_disputed_pair(self):
        from datetime import datetime, timezone
        now=datetime(2026,11,30,12,tzinfo=timezone.utc)
        q=dict(checkedAt="2026-11-30T11:30:00Z",phase="prematch",sameBookmaker=True,sides=[dict(bookmaker="Book",price=1.8),dict(bookmaker="Book",price=2.0)])
        r=self.row(start="2026-11-30T11:00:00Z",prices=[1.8,2.0],priceInfo=q)
        self.assertEqual(audit({"matches":[r]}, {},now)["columns"]["freshPrice"]["missing"],1)
        r.update(status="live",start="2026-11-30T11:45:00Z")
        q["phase"]="live"
        self.assertEqual(audit({"matches":[r]}, {},now)["columns"]["freshPrice"]["missing"],1)
        r["start"]="2026-11-30T11:00:00Z"
        self.assertEqual(audit({"matches":[r]}, {},now)["columns"]["freshPrice"]["available"],1)
        r["sourceConflicts"]=["disputed"]
        self.assertEqual(audit({"matches":[r]}, {},now)["columns"]["freshPrice"]["missing"],1)

    def test_disputed_final_and_future_score(self):
        r=self.row(status="completed",score=["3","0"],periodScores=[["25"]*3,["20"]*3],sourceConflicts=["disputed"])
        a=audit({"matches":[r]}, {})["columns"]
        self.assertEqual(a["score"]["missing"],1)
        self.assertEqual(a["periodScores"]["missing"],1)
        r=self.row(score=["0","0"])
        self.assertEqual(audit({"matches":[r]}, {})["columns"]["score"]["notApplicable"],1)

    def test_completed_tie_or_wrong_winner_is_missing(self):
        for score,winner in [([0,0],None),([2,2],None),([3,1],2),([3,1],True)]:
            with self.subTest(score=score,winner=winner):
                r=self.row(status="completed",score=score,winner=winner)
                self.assertEqual(audit({"matches":[r]}, {})["columns"]["score"]["missing"],1)

    def test_sets_conflict_with_final(self):
        r=self.row(status="completed",score=[3,0],periodScores=[[25,20,25],[20,25,20]])
        a=audit({"matches":[r]}, {})["columns"]
        self.assertEqual(a["score"]["available"],1)
        self.assertEqual(a["periodScores"]["missing"],1)

    def test_completed_set_sequence_ends_with_match_winner(self):
        for score,parts in (([3,1],[[25,25,25,20],[20,20,20,25]]),
                            ([1,2],[[20,20,25],[25,25,20]])):
            r=self.row(status="completed",score=score,periodScores=parts)
            a=audit({"matches":[r]}, {})["columns"]
            self.assertEqual(a["score"]["available"],1)
            self.assertEqual(a["periodScores"]["missing"],1)
        r=self.row(status="completed",score=[1,2],periodScores=[[25,20,13],[20,25,15]])
        self.assertEqual(audit({"matches":[r]}, {})["columns"]["periodScores"]["available"],1)

    def test_provider_columns_reconcile_to_total(self):
        rows=[self.row(id="a",provider="Scores24"),
              self.row(id="b",provider="Scores24",status="completed",score=[3,0]),
              self.row(id="c",provider="ESPN"),
              self.row(id="d",provider="unknown")]
        report=audit({"matches":rows},{})
        groups=report["columnsByProvider"]
        self.assertEqual(set(groups),{"Scores24","ESPN","unknown"})
        self.assertEqual(groups["Scores24"]["score"],{"available":1,"missing":0,"notApplicable":1})
        for key,counts in report["columns"].items():
            for state,total in counts.items():
                self.assertEqual(sum(group[key][state] for group in groups.values()),total)
        self.assertEqual(audit({"matches":[]},{})["columnsByProvider"],{})

    def test_tied_or_one_point_set_is_missing(self):
        for b in (25,24):
            r=self.row(status="completed",score=[2,0],periodScores=[[25,25],[20,b]])
            self.assertEqual(audit({"matches":[r]}, {})["columns"]["periodScores"]["missing"],1)

    def test_alternative_format_and_live_tie(self):
        r=self.row(status="completed",score=[2,1],winner=1,periodScores=[[25,20,15],[20,25,13]])
        self.assertEqual(audit({"matches":[r]}, {})["columns"]["periodScores"]["available"],1)
        r=self.row(status="live",score=[1,1],periodScores=[[25,20,5],[20,25,5]])
        a=audit({"matches":[r]}, {})["columns"]
        self.assertEqual(a["score"]["available"],1)
        self.assertEqual(a["periodScores"]["available"],1)

    def test_malformed_score_and_sets_do_not_crash(self):
        for score,parts in [(42,True),("30",{}),([3,0],42)]:
            r=self.row(status="completed",score=score,periodScores=parts)
            self.assertEqual(audit({"matches":[r]}, {})["columns"]["periodScores"]["missing"],1)

    def test_invalid_standings_metrics_are_missing(self):
        r=self.row(standings=[dict(rank=1.5,points=-1,wins=True,losses=2.5),None])
        a=audit({"matches":[r]}, {})["columns"]
        for k in ("rankA","pointsA","winsA","lossesA"):
            self.assertEqual(a[k]["missing"],1,k)

    def test_malformed_columns_do_not_stop_audit(self):
        for stands in (True,{"a":{}},[True,{"views":"bad"}]):
            r=self.row(standings=stands,prices=True,priceInfo=True)
            a=audit({"matches":[r]}, {"matches":True})["columns"]
            for k in ("rankA","rankB","priceA","priceB","freshPrice"):
                self.assertEqual(a[k]["missing"],1,k)

    def test_history_requires_non_placeholder_distinct_ids(self):
        for ids in ([None,None],["0","b"],["a","a"],["a","undefined"]):
            r=self.row(aId=ids[0],bId=ids[1])
            f={"matches":{"m":{"ids":ids,"start":r["start"],"previous":[{"rank":1}],"records":[[2,0,1]]}}}
            a=audit({"matches":[r]},f)["columns"]
            self.assertEqual(a["previousRankA"]["missing"],1)
            self.assertEqual(a["winsA"]["missing"],1)

    def test_history_with_draw_or_fractional_count_not_used(self):
        r=self.row()
        for rec in ([2,1,1],[1.5,0,1]):
            f={"matches":{"m":{"ids":["a","b"],"start":r["start"],"records":[rec]}}}
            a=audit({"matches":[r]},f)["columns"]
            self.assertEqual(a["winsA"]["missing"],1)
            self.assertEqual(a["lossesA"]["missing"],1)

    def test_kickoff_date_and_time_bangkok(self):
        for change in (dict(time="24:00"),dict(time="20:00"),dict(time="21:00",timeValid=False),dict(time="21:00",sourceConflicts=["disputed"]),dict(time="21:00",start="2026-11-30T14:00:00"),dict(time="21:00",date="2026-12-01")):
            r=self.row(**change)
            self.assertEqual(audit({"matches":[r]}, {})["columns"]["time"]["missing"],1)
        r=self.row(start="2026-11-30T17:00:00Z",date="2026-12-01",time="00:00")
        a=audit({"matches":[r]}, {})["columns"]
        self.assertEqual(a["date"]["available"],1)
        self.assertEqual(a["time"]["available"],1)

    def test_placeholder_metadata_and_cancelled_time(self):
        r=self.row(country="unknown",competition="TBD",gender=" ",round="ไม่มีข้อมูล",discipline=True,status="cancelled")
        a=audit({"matches":[r]}, {})["columns"]
        for k in ("country","competition","gender","round","discipline"):
            self.assertEqual(a[k]["missing"],1)
        self.assertEqual(a["time"]["notApplicable"],1)
        self.assertEqual(a["status"]["available"],1)

    def test_fresh_pair_scope_and_binding(self):
        from datetime import datetime, timezone
        now=datetime(2026,11,30,12,tzinfo=timezone.utc)
        r=self.row(provider="Scores24",prices=[1.8,2.0])
        binding={k:r[k] for k in ("id","provider","aId","bId","start")}
        q=dict(market="match_winner",period="match",checkedAt="2026-11-30T11:30:00Z",phase="prematch",sameBookmaker=True,rowBinding=binding,sides=[dict(bookmaker="Book",price=1.8),dict(bookmaker="Book",price=2.0)])
        def available(quote):
            return audit({"matches":[dict(r,priceInfo=quote)]},{},now)["columns"]["freshPrice"]["available"]
        self.assertEqual(available(q),1)
        for patch in (dict(market="totals"),dict(period="set-1"),dict(period="match-inplay"),dict(bookmakerStatus="not_disclosed"),dict(phase=" opening "),dict(stage="in play"),dict(observationBasis=" Last-Price-Change "),dict(rowBinding=dict(binding,aId="wrong")),dict(rowBinding=dict(binding,provider="Other")),dict(rowBinding={"id":"m"}),dict(rowBinding=None)):
            self.assertEqual(available(dict(q,**patch)),0,patch)
        for book in ("null","None","TBD","undefined","—","-","ไม่ระบุ","ไม่มีข้อมูล"):
            self.assertEqual(available(dict(q,sides=[dict(bookmaker=book,price=v) for v in (1.8,2.0)])),0,book)

    def test_native_integer_team_binding_and_kickoff(self):
        from datetime import datetime, timezone
        now=datetime(2026,11,30,12,tzinfo=timezone.utc)
        r=self.row(provider="Betapilive",aId=11,bId=12,time="21:00",prices=[1.8,2.0])
        binding={k:r[k] for k in ("id","provider","aId","bId","start")}
        r["priceInfo"]=dict(market="match_winner",period="match",checkedAt="2026-11-30T11:30:00Z",phase="prematch",rowBinding=binding,sides=[dict(bookmaker="Book",price=v) for v in r["prices"]])
        def cols(row):
            return audit({"matches":[row]},{},now)["columns"]
        self.assertEqual(cols(r)["freshPrice"]["available"],1)
        for patch in (dict(kickoffConfirmed=False),dict(timeValid=False)):
            c=cols(dict(r,**patch))
            self.assertEqual(c["freshPrice"]["missing"],1)
            self.assertEqual(c["time"]["missing"],1)
            self.assertEqual(c["priceA"]["available"],1)
        for bad in ("11",True,0,-5):
            q=dict(r["priceInfo"],rowBinding=dict(binding,aId=bad))
            self.assertEqual(cols(dict(r,priceInfo=q))["freshPrice"]["missing"],1)
        r2=dict(r,aId=-5)
        r2["priceInfo"]=dict(r["priceInfo"],rowBinding=dict(binding,aId=-5))
        self.assertEqual(cols(r2)["freshPrice"]["missing"],1)

    def test_standings_require_verified_distinct_team_ids(self):
        standings=[dict(rank=1,points=9,wins=3,losses=0),dict(rank=2,points=6,wins=2,losses=1)]
        for patch in (dict(aId=-5),dict(aId="unknown"),dict(aId=" b "),dict(aId="b"),dict(sourceConflicts=["disputed"])):
            r=self.row(standings=standings,**patch)
            c=audit({"matches":[r]},{})["columns"]
            for field in ("rank","points","wins","losses"):
                for side in ("A","B"):
                    self.assertEqual(c[field+side]["missing"],1,(field,patch))
        r=self.row(aId=11,bId=12,standings=standings)
        self.assertEqual(audit({"matches":[r]},{})["columns"]["rankA"]["available"],1)

    def test_archive_projection_respects_kickoff_and_team_identity(self):
        from datetime import datetime, timezone
        now=datetime(2026,11,30,12,tzinfo=timezone.utc)
        m=runpy.run_path(str(Path(__file__).with_name("sync-volleyball-daily-odds.py")))
        row=self.row(aId=11,bId=12)
        def quote(side,**kw):
            return dict(dict(matchId="m",market="moneyline",period="match",unit="winner",selection=side,price=1.8 if side=="A" else 2.0,bookmaker="Book",provider="Test",source="https://example.org/m",checkedAt="2026-11-30T11:30:00Z",phase="prematch",a="A",b="B",aId=11,bId=12),**kw)
        def run(r,records):
            import copy
            r=copy.deepcopy(r)
            doc={"sport":"volleyball","date":"2026-11-30","matches":[r]}
            result=m["apply"](doc,{"sport":"volleyball","date":"2026-11-30","records":records},now)
            return r,result
        records=[quote("A"),quote("B")]
        r,result=run(row,records)
        self.assertEqual(result["changed"],1)
        self.assertEqual(r["prices"],[1.8,2.0])
        self.assertEqual(r["priceInfo"]["rowBinding"],{"id":"m","aId":11,"bId":12,"start":row["start"]})
        for patch in (dict(aId=99),dict(bId=99),dict(start="2026-11-30T15:00:00Z"),dict(id="different")):
            self.assertEqual(audit({"matches":[dict(r,**patch)]},{},now)["columns"]["freshPrice"]["missing"],1,patch)
        for bad in (None,0,-1,"-2","unknown",12):
            original=dict(row,aId=bad)
            r2,res=run(original,[quote("A",aId=bad),quote("B",aId=bad)])
            self.assertEqual(r2,original)
            self.assertEqual(res["activeArchiveRejectionDetails"]["recordsByFirstRejectedGate"],{"invalidFixtureTeamIds":2})
        for bad in ("2026-11-30T15:00:00Z","invalid",None):
            r2,res=run(row,[quote("A",start=bad),quote("B",start=bad)])
            self.assertEqual(r2,row)
            self.assertEqual(res["activeArchiveRejectionDetails"]["recordsByFirstRejectedGate"],{"archiveKickoffMismatch":2})
        self.assertEqual(run(row,[quote("A",start="2026-11-30T21:00:00+07:00"),quote("B",start="2026-11-30T21:00:00+07:00")])[1]["changed"],1)
        self.assertEqual(audit({"matches":[r]},{},now)["columns"]["freshPrice"]["available"],1)
        self.assertEqual(run(r,records)[1]["changed"],0)
        for patch in (dict(kickoffConfirmed=False),dict(timeValid=False)):
            original=dict(row,prices=[1.4,2.8],**patch)
            r,result=run(original,records)
            self.assertEqual(r,original)
            self.assertEqual(result["changed"],0)
            self.assertEqual(result["activeArchiveRejectionDetails"]["recordsByFirstRejectedGate"],{"unconfirmedKickoff":2})
        for bad in ("11",12,None,True):
            r,result=run(row,[quote("A",aId=bad),quote("B",aId=bad)])
            self.assertEqual(r,row)
            self.assertEqual(result["activeArchiveRejectionDetails"]["recordsByFirstRejectedGate"],{"archiveTeamIdMismatch":2})
        legacy=[{k:v for k,v in q.items() if k not in ("aId","bId")} for q in records]
        self.assertEqual(run(row,legacy)[1]["changed"],1)

    def test_unresolved_espn_bracket_slots_are_not_available_team_names(self):
        from datetime import datetime, timezone
        now=datetime(2026,11,30,12,tzinfo=timezone.utc)
        r=self.row(id="espn-volleyball-123",provider="ESPN",aId="-1",bId="-2",a="Winner Game 1",b="Winner Game 2",country="USA",gender="women",competition="NCAA Women's Volleyball")
        raw=audit({"matches":[r]}, {},now)
        self.assertEqual(raw["columns"]["a"]["missing"],1)
        self.assertEqual(raw["columns"]["b"]["missing"],1)
        self.assertEqual(raw["columns"]["country"]["available"],1)
        self.assertEqual(raw["unresolvedTeams"],{"matches":1,"sides":2,"fixtures":[{"matchId":r["id"],"competition":r["competition"],"sides":["a","b"],"reason":"espn_unresolved_bracket_slot"}]})
        mod=runpy.run_path(str(Path(__file__).with_name("volleyball-all-column-recovery.py")))
        report=mod["report"]({"2026-11-30":{"audit":raw,"recovered":{},"formStatus":"missing","archiveStatus":"missing"}},now)
        self.assertEqual(report["dates"]["2026-11-30"]["unresolvedTeams"],raw["unresolvedTeams"])
        half=dict(r,aId="123",a="Actual Team")
        raw=audit({"matches":[half]}, {},now)
        self.assertEqual(raw["columns"]["a"]["available"],1)
        self.assertEqual(raw["unresolvedTeams"]["sides"],1)
        resolved=dict(half,bId="456",b="Opponent")
        self.assertEqual(audit({"matches":[resolved]}, {},now)["unresolvedTeams"]["matches"],0)
        self.assertEqual(audit({"matches":[dict(r,provider="Other")]}, {},now)["unresolvedTeams"]["matches"],0)
        self.assertEqual(audit({"matches":[]},{},now)["unresolvedTeams"]["sides"],0)

    def test_cev_dec10_exact_fixture_metadata(self):
        import copy
        from datetime import datetime,timezone
        mod=runpy.run_path(str(Path(__file__).with_name("volleyball-all-column-recovery.py")))
        now=datetime(2026,12,10,4,tzinfo=timezone.utc)
        def row(mid,binding):
            a,b,clock,code,pool=binding
            scores=mid.startswith("scores24-")
            return dict(id=mid,provider="Scores24" if scores else "Betapilive",competition="Champions League" if scores else "CEV Champions League",country="World" if scores else "Europe",a=a,b=b,aId="123",bId="456",date="2026-12-10",start="2026-12-09T"+clock+":00Z",checkedAt="2026-12-10T03:00:00Z",status="completed" if scores else "scheduled",discipline="teams",source="https://scores24.live/en/volleyball/m-example" if scores else "https://stats.betapilive.com/volleyball/match/example/"+mid.removeprefix("betapilive-volleyball-"))
        rows=[row(mid,binding) for mid,binding in mod["CEV_DEC10_CL"].items()]
        def doc(rows):
            return {"sport":"volleyball","date":"2026-12-10","matches":rows}
        originals=copy.deepcopy(rows)
        recover=mod["recover_cev_dec10_cl"]
        self.assertEqual(recover(doc(rows),now),{"gender":9,"round":9})
        for before,after in zip(originals,rows):
            self.assertEqual(after["gender"],"men")
            self.assertEqual(after["round"],"Pool "+mod["CEV_DEC10_CL"][before["id"]][-1])
            self.assertEqual({k:v for k,v in after.items() if k not in ("gender","round","fieldEvidence")},before)
        self.assertEqual(recover(doc(rows),now),{})
        original=originals[0]
        for patch in (dict(a="Wrong"),dict(bId="123"),dict(source="https://example.com/"),dict(start="2026-12-09T17:30:00Z"),dict(gender="women"),dict(round="Final"),dict(sourceConflicts=["dispute"]),dict(status="postponed"),dict(checkedAt="2099-01-01T00:00:00Z")):
            changed=dict(original,**patch)
            self.assertEqual(recover(doc([changed]),now),{},patch)
        self.assertEqual(recover(doc([copy.deepcopy(original),copy.deepcopy(original)]),now),{})
        self.assertEqual(recover(dict(doc([original]),date="2026-12-09"),now),{})

    def test_cev_dec10_cup_exact_recovery(self):
        import copy
        from datetime import datetime,timezone
        mod=runpy.run_path(str(Path(__file__).with_name("volleyball-all-column-recovery.py")))
        now=datetime(2026,12,10,4,tzinfo=timezone.utc)
        rows=[]
        for native,(a,b,clock,code,slug) in mod["CEV_DEC10_CUP"].items():
            aid,bid,provider_slug,zone,local_clock=mod["CEV_DEC10_CUP_BINDINGS"][native]
            rows.append(dict(id="betapilive-volleyball-"+native,provider="Betapilive",competition="CEV Cup",country="Europe",discipline="teams",a=a,b=b,aId=aid,bId=bid,date="2026-12-10",start="2026-12-09T"+clock+":00Z",checkedAt="2026-12-10T03:00:00Z",status="scheduled",source="https://stats.betapilive.com/volleyball/match/"+provider_slug+"-"+native))
        def doc(rows):
            return {"sport":"volleyball","date":"2026-12-10","matches":rows}
        original=copy.deepcopy(rows)
        recover=mod["recover_cev_dec10_cup"]
        self.assertEqual(recover(doc(rows),now),{"gender":8,"round":8})
        for before,after in zip(original,rows):
            self.assertEqual((after["gender"],after["round"]),("men","16th Finals"))
            self.assertEqual({k:v for k,v in after.items() if k not in ("gender","round","fieldEvidence")},before)
        alias=next(r for r in rows if r["id"]=="betapilive-volleyball-6b0f7bcacdd963bcfc47fe52")
        self.assertEqual(alias["fieldEvidence"]["gender"]["officialMatchCode"],"CCM 35")
        self.assertEqual(alias["fieldEvidence"]["round"]["teamAliasSource"],"https://www.volejbalcb.cz/article/2504")
        self.assertEqual(recover(doc(rows),now),{})
        for patch in (dict(a="Wrong"),dict(bId="a"*24),dict(aId="c"*24),dict(source=original[0]["source"].replace("-"+original[0]["id"].removeprefix("betapilive-volleyball-"),"/"+original[0]["id"].removeprefix("betapilive-volleyball-"))),dict(competition="CEV Cup Women"),dict(start="2026-12-09T17:01:00Z"),dict(gender="women"),dict(round="Final"),dict(sourceConflicts=["dispute"]),dict(status="postponed"),dict(checkedAt="2099-01-01T00:00:00Z")):
            self.assertEqual(recover(doc([dict(original[0],**patch)]),now),{},patch)
        self.assertEqual(recover(doc([copy.deepcopy(original[0]),copy.deepcopy(original[0])]),now),{})
        # Verify every reviewed fixture rejects a shifted kickoff independently
        # of insertion order or the actual official UTC time.
        from datetime import timedelta
        for r in original:
            shifted=(datetime.fromisoformat(r["start"].replace("Z","+00:00"))+timedelta(minutes=1)).isoformat()
            wrong=dict(r,start=shifted);before=copy.deepcopy(wrong)
            self.assertEqual(recover(doc([wrong]),now),{},r["id"])
            self.assertEqual(wrong,before)

    def test_cev_dec10_challenge_exact_recovery(self):
        import copy
        from datetime import datetime,timezone
        from zoneinfo import ZoneInfo
        mod=runpy.run_path(str(Path(__file__).with_name("volleyball-all-column-recovery.py")))
        now=datetime(2026,12,10,4,tzinfo=timezone.utc)
        rows=[]
        for native,(a,b,aid,bid,slug,zone,clock,code,fid) in mod["CEV_DEC10_CHALLENGE"].items():
            start=datetime.fromisoformat("2026-12-09T"+clock+":00").replace(tzinfo=ZoneInfo(zone)).astimezone(ZoneInfo("Asia/Bangkok"))
            rows.append(dict(id="betapilive-volleyball-"+native,provider="Betapilive",competition="CEV Challenge Cup",country="Europe",discipline="teams",a=a,b=b,aId=aid,bId=bid,date="2026-12-10",start=start.isoformat(),checkedAt="2026-12-09T09:56:00Z",status="scheduled",source="https://stats.betapilive.com/volleyball/match/"+slug+"-"+native))
        def doc(rows):
            return {"sport":"volleyball","date":"2026-12-10","matches":rows}
        original=copy.deepcopy(rows)
        recover=mod["recover_cev_dec10_challenge"]
        self.assertEqual(recover(doc(rows),now),{"gender":4,"round":4})
        for before,after in zip(original,rows):
            self.assertEqual((after["gender"],after["round"]),("men","16th Finals"))
            self.assertEqual({k:v for k,v in after.items() if k not in ("gender","round","fieldEvidence")},before)
        self.assertEqual(recover(doc(rows),now),{})
        for patch in (dict(a="Wrong"),dict(aId="c"*24),dict(bId="d"*24),dict(source="https://example.org"),dict(competition="CEV Cup"),dict(start="2026-12-09T16:00:00Z"),dict(gender="women"),dict(round="Final"),dict(sourceConflicts=["dispute"]),dict(status="postponed"),dict(checkedAt="2099-01-01T00:00:00Z")):
            self.assertEqual(recover(doc([dict(original[0],**patch)]),now),{},patch)
        self.assertEqual(recover(doc([copy.deepcopy(original[0]),copy.deepcopy(original[0])]),now),{})

    def test_cev_dec10_challenge_quarantined_kickoff(self):
        import copy
        from datetime import datetime,timezone
        mod=runpy.run_path(str(Path(__file__).with_name("volleyball-all-column-recovery.py")))
        mid="betapilive-volleyball-6b0e30edcdd963bcfc45f78d"
        conflict=mod["CEV_DEC10_CHALLENGE_TIME_CONFLICTS"][mid]
        row=dict(id=mid,provider="Betapilive",competition="CEV Challenge Cup",country="Europe",discipline="teams",a="Cisneros Alter",b="C.V. Melilla",aId="64bbd1e594fca712b408f621",bId="5ab292df494765f3ca369378",date="2026-12-10",start="2026-12-10T01:00:00+07:00",checkedAt="2026-12-09T09:56:00Z",status="scheduled",source="https://stats.betapilive.com/volleyball/match/cisneros-alter-c-v-melilla-"+mid.removeprefix("betapilive-volleyball-"))
        before=copy.deepcopy(row)
        self.assertEqual(mod["recover_cev_dec10_challenge"]({"sport":"volleyball","date":"2026-12-10","matches":[row]},datetime(2026,12,10,4,tzinfo=timezone.utc)),{})
        self.assertEqual(row,before)
        self.assertEqual(conflict["reason"],"kickoff_mismatch_3600_seconds")
        self.assertEqual((mod["timestamp"](conflict["officialStart"])-mod["timestamp"](conflict["providerStart"])).total_seconds(),3600)

    def test_archive_gap_partition(self):
        from datetime import datetime, timezone
        now=datetime(2026,12,7,5,tzinfo=timezone.utc)
        M=runpy.run_path(str(Path(__file__).with_name("report-odds-freshness.py")))
        ids={"complete","partial","unnamed","stale","missing"}
        def quote(mid,side="A",**kw):
            return dict(dict(matchId=mid,market="moneyline",selection=side,price=1.8,bookmaker="Book",checkedAt="2026-12-07T04:30:00Z",period="match",unit="match",source="test",provider="test"),**kw)
        records=[quote("complete"),quote("complete","B"),quote("partial"),quote("unnamed",bookmaker=None),quote("stale",checkedAt="2026-12-07T03:00:00Z"),quote("missing",checkedAt="2026-12-07T06:00:00Z"),quote("outside")]
        result=M["volleyball_archive_gap_audit"](records,ids,now,True)
        self.assertEqual(result["reasonCounts"],dict(completeFresh=1,freshNamedIncomplete=1,freshUnnamedOnly=1,staleObservationOnly=1,noCurrentObservation=1))
        self.assertEqual(sum(result["reasonCounts"].values()),len(ids))
        self.assertEqual(result["reasonCounts"]["completeFresh"],M["summarize"](records,ids,now)["moneyline"]["matchesWithCompleteFreshPrices"])
        self.assertEqual(M["volleyball_archive_gap_audit"](records,ids,now,False)["status"],"not_measured")

    def test_archive_gap_competition_scopes(self):
        from datetime import datetime, timezone
        now=datetime(2026,12,7,5,tzinfo=timezone.utc)
        M=runpy.run_path(str(Path(__file__).with_name("report-odds-freshness.py")))
        ids={"a","b","c","d","e"}
        def row(mid,**kw):
            return dict(dict(id=mid,country="Italy",competition="Serie A2",gender="men",status="scheduled"),**kw)
        fixture={"matches":[row("a"),row("a"),row("b",status="completed"),row("c",gender="women"),row("d"),row("d",competition="Other",status="live")]}
        records=[dict(matchId="a",market="moneyline",selection=side,price=1.8,bookmaker="Book",checkedAt="2026-12-07T04:30:00Z",period="match",unit="match",source="test",provider="test") for side in ("A","B")]
        report=M["volleyball_archive_gap_audit"](records,ids,now,True,fixture)
        groups=report["byCompetition"]
        self.assertEqual(sum(g["matches"] for g in groups),5)
        self.assertEqual(sum(g["active"]["matches"] for g in groups),2)
        self.assertEqual(report["active"]["completeFreshMatches"],1)
        self.assertEqual(report["active"]["shortfallTo90"],1)
        self.assertEqual(sum(g["completeFreshMatches"] for g in groups),1)
        self.assertEqual(next(g for g in groups if g["country"]=="ambiguous")["matches"],1)
        self.assertEqual(next(g for g in groups if g["country"]=="unknown")["matches"],1)
        self.assertEqual(groups[0]["gender"],"women")
        for reason,total in report["reasonCounts"].items():
            self.assertEqual(sum(g["reasonCounts"][reason] for g in groups),total)

    def test_competition_gap_partition(self):
        rows=[self.row(id="a",provider="Scores24",country="Italy",competition="SuperLega",gender="men"),
              self.row(id="b",provider="Scores24",country="Italy",competition="SuperLega",gender="women"),
              self.row(id="c",provider="Betapilive",country="Italy",competition="SuperLega",gender="men"),
              self.row(id="d",provider="Scores24",country="Italy",competition="SuperLega",gender="men",status="completed",score=[3,0]),
              self.row(id="e",provider="Scores24",country="unknown",competition="SuperLega",gender="")]
        raw=audit({"matches":rows},{})
        groups=raw["columnsByCompetition"]
        self.assertEqual(len(groups),4)
        self.assertEqual(sum(g["matches"] for g in groups),len(rows))
        for k,counts in raw["columns"].items():
            for state,total in counts.items():
                self.assertEqual(sum(g["columns"][k][state] for g in groups),total)
        mod=runpy.run_path(str(Path(__file__).with_name("volleyball-all-column-recovery.py")))
        summary=mod["competition_breakdown"](raw)
        self.assertEqual(sum(g["missingFields"] for g in summary),sum(c["missing"] for c in raw["columns"].values()))
        self.assertEqual(sum(g["availableFields"] for g in summary),sum(c["available"] for c in raw["columns"].values()))
        self.assertEqual([g["missingFields"] for g in summary],sorted((g["missingFields"] for g in summary),reverse=True))
        self.assertTrue(all(sum(g["missingByColumn"].values())==g["missingFields"] for g in summary))
        self.assertTrue(all(g["shortfallTo90"]<=g["missingFields"] for g in summary))
        self.assertEqual(mod["competition_breakdown"](audit({"matches":[]},{})),[])
        self.assertEqual(mod["competition_breakdown"]({}),[])

    def test_metadata_provenance_reconciles_available_columns(self):
        cev={"provider":"CEV","identityBasis":"exact_reviewed_cev_dec9_provider_fixture"}
        pvl={"provider":"Betapilive","basis":"reviewed_exact_pvl_postponed_gender_only"}
        rows=[self.row(id="a",gender="men",round="Pool C",fieldEvidence={"gender":cev,"round":cev}),
              self.row(id="b",gender="men",fieldEvidence={"gender":pvl}),
              self.row(id="c",gender="women",round="Final",fieldEvidence={"gender":{"provider":"Scores24"}}),
              self.row(id="d",gender="",fieldEvidence={"gender":cev}),
              self.row(id="e",gender="men",fieldEvidence=True)]
        raw=audit({"matches":rows},{})
        self.assertEqual(raw["metadataProvenance"]["gender"],{"CEV reviewed fixture":1,"PVL reviewed league":1,"Scores24":1,"no field-level provenance":1})
        self.assertEqual(raw["metadataProvenance"]["round"],{"CEV reviewed fixture":1,"no field-level provenance":1})
        for k,groups in raw["metadataProvenance"].items():
            self.assertEqual(sum(groups.values()),raw["columns"][k]["available"])
        from datetime import datetime,timezone
        mod=runpy.run_path(str(Path(__file__).with_name("volleyball-all-column-recovery.py")))
        report=mod["report"]({"2026-11-30":{"audit":raw,"recovered":{},"formStatus":"missing","archiveStatus":"missing"}},datetime.now(timezone.utc))
        self.assertEqual(report["dates"]["2026-11-30"]["metadataProvenance"],raw["metadataProvenance"])

if __name__=="__main__":
    unittest.main()
