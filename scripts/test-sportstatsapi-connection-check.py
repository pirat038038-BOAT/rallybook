import io
import datetime as dt
from unittest.mock import patch
import json
import runpy
import unittest
from pathlib import Path
from urllib.error import HTTPError, URLError

M=runpy.run_path(str(Path(__file__).with_name("sportstatsapi-connection-check.py")))
NOW=dt.datetime(2026,12,1,tzinfo=dt.timezone.utc)
raw_probe=M["probe"]
raw_report=M["safe_report"]
M["probe"]=lambda *a,**kw:raw_probe(*a,**({"now":NOW}|kw))
M["safe_report"]=lambda *a,**kw:raw_report(*a,**({"now":NOW}|kw))
HEADERS={"X-Quota-Limit":"100","X-Quota-Remaining":"99","X-RateLimit-Limit":"5","X-Data-Delay":"900","Age":"10"}
PAYLOAD={"success":True,"data":[{"home_team":{"id":1,"name":"private-example-home"},"away_team":{"id":2,"name":"private-example-away"},"start_at":"2026-12-01T01:00:00Z","set_scores":{"s1":{"home":25,"away":20}}}],"meta":{"has_more":False}}
class Response(io.BytesIO):
    def __init__(self,body,headers):
        super().__init__(body);self.headers=headers
class Opener:
    def __init__(self,body=None,headers=None,error=None):
        self.body=body;self.headers=HEADERS if headers is None else headers;self.error=error;self.requests=[]
    def open(self,req,timeout):
        self.requests.append(req)
        if self.error:raise self.error
        return Response(self.body,self.headers)
class Tests(unittest.TestCase):
    def test_free_verified_and_sanitized(self):
        o=Opener(json.dumps(PAYLOAD).encode())
        r=M["probe"]("private-test-token","2026-12-01",o)
        self.assertEqual(r["status"],"free_key_verified")
        self.assertEqual(r["returnedMatches"],1)
        self.assertEqual(r["withTeamIdentifiers"],1)
        self.assertEqual(r["withStartTime"],1)
        self.assertEqual(r["withSetScoreObjects"],1)
        self.assertEqual(r["remainingToday"],99)
        self.assertNotIn("private-",json.dumps(r))
        self.assertEqual(len(o.requests),1)
        self.assertEqual(o.requests[0].full_url,M["BASE"]+"?date=2026-12-01&limit=100")
    def test_missing_key(self):
        o=Opener()
        self.assertEqual(M["probe"]("","2026-12-01",o)["status"],"missing_secret")
        self.assertEqual(o.requests,[])
    def test_invalid_date(self):
        o=Opener()
        self.assertEqual(M["probe"]("x","not-a-date",o)["status"],"invalid_date")
        self.assertEqual(o.requests,[])
    def test_quota_headers(self):
        for h in ({},{**HEADERS,"X-Quota-Limit":"30000"},{**HEADERS,"X-Quota-Remaining":"101"},{**HEADERS,"X-RateLimit-Limit":"150"}):
            self.assertEqual(M["safe_report"](PAYLOAD,h)["status"],"free_plan_not_verified")
    def test_response_shape(self):
        for p in (None,{},{"success":False,"data":[]},{"success":True,"data":[None],"meta":{}}):
            self.assertEqual(M["safe_report"](p,HEADERS)["status"],"invalid_response")
    def test_http_stop(self):
        for status,label in ((401,"unauthorized"),(402,"payment_required_stop"),(403,"forbidden"),(429,"rate_limited"),(302,"http_error")):
            o=Opener(error=HTTPError(M["BASE"],status,"private error",{"Retry-After":"60"},None))
            r=M["probe"]("test","2026-12-01",o)
            self.assertEqual(r["status"],label)
            self.assertEqual(len(o.requests),1)
            self.assertNotIn("private error",json.dumps(r))
            if status==429:self.assertEqual(r["retryAfterSeconds"],60)
    def test_network_and_size(self):
        self.assertEqual(M["probe"]("test","2026-12-01",Opener(error=URLError("secret detail")))["status"],"connection_failed")
        self.assertEqual(M["probe"]("test","2026-12-01",Opener(b"x"*2000001))["status"],"response_too_large")
    def test_no_redirect(self):
        self.assertIsNone(M["NoRedirect"]().redirect_request(None,None,302,"",{},"https://other.invalid"))
    def test_coverage_audit(self):
        A=runpy.run_path(str(Path(__file__).with_name("sportstatsapi-volleyball-audit.py")))
        m={"sport":"volleyball","match_id":17,"league_id":8,"league_name":"Example League","start_at":"2026-12-01T01:00:00Z","status":"Finished","home_team":{"id":1,"name":"Alpha","score":3},"away_team":{"id":2,"name":"Beta","score":0},"set_scores":{f"s{i}":{"home":25,"away":20} for i in range(1,4)}}
        row={"id":"x","a":"Beta","b":"Alpha","competition":"Example League","start":"2026-12-01T08:00:00+07:00","status":"completed","score":["0","3"],"winner":2,"periodScores":[["20"],["25",None]]}
        counts=A["compare"]([m],[row],"2026-12-01")
        self.assertEqual(counts["uniqueExactMatches"],1)
        self.assertEqual(counts["potentialFinalSetRecovery"],1)
        self.assertEqual(counts["unmatchedLocal"],0)
        self.assertEqual(A["compare"]([m,m],[row],"2026-12-01")["ambiguousMatches"],1)
        self.assertEqual(A["compare"]([m],[row,row],"2026-12-01")["ambiguousMatches"],2)
        for change in ({"sourceConflicts":["disputed"]},{"competition":"Other"},{"start":"2026-12-01T08:01:00+07:00"}):
            self.assertEqual(A["compare"]([m],[{**row,**change}],"2026-12-01")["uniqueExactMatches"],0)
        self.assertEqual(A["compare"]([m],[{**row,"score":["1","3"]}],"2026-12-01")["conflictingFinals"],1)
        self.assertEqual(A["compare"]([m],[{**row,"periodScores":[["19"],["25"]]}],"2026-12-01")["conflictingFinals"],1)
        self.assertIsNone(A["final_sets"]({**m,"set_scores":{"s1":{"home":25,"away":24}}}))
        self.assertIsNone(A["final_sets"]({**m,"status":"Set 3"}))
        p={"success":True,"data":[m],"meta":{"has_more":False}}
        o=Opener(json.dumps(p).encode())
        result=M["probe"]("test","2026-12-01",o,local=[row])
        self.assertEqual(result["coverageDiagnostic"]["potentialFinalSetRecovery"],1)
        self.assertTrue(result["coverageDiagnostic"]["sourcePageComplete"])
        self.assertEqual(len(o.requests),1)
        self.assertNotIn("Alpha",json.dumps(result))
        self.assertNotIn("Example League",json.dumps(result))
    def test_2027_free_plan_change(self):
        jan=dt.datetime(2027,1,1,tzinfo=dt.timezone.utc)
        h={**HEADERS,"X-Quota-Limit":"30","X-Quota-Remaining":"29"}
        self.assertEqual(M["free_daily_limit"](jan),30)
        self.assertEqual(M["free_daily_limit"](jan-dt.timedelta(seconds=1)),100)
        self.assertEqual(raw_report(PAYLOAD,HEADERS,jan)["status"],"free_plan_not_verified")
        self.assertEqual(raw_report(PAYLOAD,h,NOW)["status"],"free_plan_not_verified")
        result=raw_report(PAYLOAD,h,jan)
        self.assertEqual(result["status"],"free_key_verified")
        self.assertFalse(result["liveIncludedByFreeTerms"])
        self.assertTrue(result["quotaSharedAcrossSports"])
        for day in ("2026-12-28","2027-01-05"):
            o=Opener()
            self.assertEqual(raw_probe("test",day,o,now=jan)["status"],"outside_free_date_window")
            self.assertEqual(o.requests,[])
        for day in ("2026-12-29","2027-01-04"):
            o=Opener(json.dumps(PAYLOAD).encode(),headers=h)
            self.assertEqual(raw_probe("test",day,o,now=jan)["status"],"free_key_verified")
            self.assertEqual(len(o.requests),1)
    def test_main_requires_private_repository(self):
        import os
        env={"GITHUB_ACTIONS":"true","GITHUB_REF":"refs/heads/main","GITHUB_REPOSITORY":"pirat038038-BOAT/rallybook","GITHUB_EVENT_NAME":"schedule","SPORTSTATSAPI_REPOSITORY_PRIVATE":"false"}
        with patch.dict(os.environ,env,clear=True):
            self.assertEqual(M["main"](),1)
    def test_private_preview_only_missing_cells(self):
        m={"sport":"volleyball","match_id":17,"league_id":8,"league_name":"Example League","start_at":"2026-12-01T01:00:00Z","status":"Finished","home_team":{"id":1,"name":"Alpha","score":3},"away_team":{"id":2,"name":"Beta","score":0},"set_scores":{f"s{i}":{"home":25,"away":20} for i in range(1,4)}}
        row={"id":"x","a":"Beta","b":"Alpha","competition":"Example League","start":"2026-12-01T08:00:00+07:00","status":"completed","score":["0","3"],"winner":2,"periodScores":[["20"],["25",None]]}
        credits=[{"name":"Example source","licence":"Example terms","attribution":"Example credit"}]
        meta={"has_more":False,"sources":credits}
        p={"success":True,"data":[m],"meta":meta}
        preview={}
        o=Opener(json.dumps(p).encode())
        result=M["probe"]("test","2026-12-01",o,local=[row],private_preview=preview)
        self.assertEqual(result["privatePreviewStatus"],"ready")
        self.assertEqual(result["proposedMissingCells"],4)
        self.assertEqual(len(o.requests),1)
        self.assertEqual(preview["sourceCredits"],credits)
        self.assertEqual(preview["credit"],"Data: SportStatsAPI")
        self.assertEqual({(x["side"],x["set"],x["points"]) for x in preview["proposedMissingCells"]},{("A",2,20),("A",3,20),("B",2,25),("B",3,25)})
        self.assertEqual(row["periodScores"],[["20"],["25",None]])
        self.assertNotIn("Alpha",json.dumps(result))
        self.assertNotIn("Example League",json.dumps(result))
        for badmeta,label in (({"has_more":False},"source_licences_unverified"),({**meta,"sources":[{}]},"source_licences_unverified"),({**meta,"has_more":True},"incomplete_or_warned_source_page"),({**meta,"warnings":["ignored filter"]},"incomplete_or_warned_source_page")):
            preview={}
            result=M["probe"]("test","2026-12-01",Opener(json.dumps({**p,"meta":badmeta}).encode()),local=[row],private_preview=preview)
            self.assertEqual(result["privatePreviewStatus"],label)
            self.assertEqual(preview,{})
        preview={}
        result=M["probe"]("test","2026-12-01",Opener(json.dumps(p).encode()),local=[{**row,"periodScores":[["19"],["25"]]}],private_preview=preview)
        self.assertEqual(result["proposedMissingCells"],0)
        self.assertEqual(preview["proposedMissingCells"],[])
        result=M["probe"]("test","2026-12-01",Opener(json.dumps(p).encode()),local=[row])
        self.assertNotIn("privatePreviewStatus",result)

    def test_canonical_numeric_identity_and_schema_diagnostics(self):
        A=runpy.run_path(str(Path(__file__).with_name("sportstatsapi-volleyball-audit.py")))
        m={"sport":"volleyball","match_id":"17","league_id":"8","league_name":"Example  League","start_at":"2026-12-01T01:00:00Z","home_team":{"id":"1","name":"Alpha"},"away_team":{"id":"2","name":"Beta"}}
        r={"id":"x","a":"Alpha","b":"Beta","competition":"Example League","start":"2026-12-01T08:00:00+07:00"}
        self.assertEqual(A["compare"]([m],[r],"2026-12-01")["uniqueExactMatches"],1)
        self.assertEqual(A["compare"]([m,dict(m,match_id=17)],[r],"2026-12-01")["ambiguousMatches"],1)
        self.assertEqual(A["compare"]([dict(m,away_team={"id":1,"name":"Beta"})],[r],"2026-12-01")["sourceIdentityValid"],0)
        for v in (True,0,-1,1.0,"01","1.0"," 1","",None,10**18):
            self.assertIsNone(A["identifier"](v))
        diag=A["identity_schema"]([m,dict(m,home_team={"display_name":"private name"},sport=None)])
        self.assertEqual(diag["home_teamIdDecimalString"],1)
        self.assertEqual(diag["home_teamIdMissingOrInvalid"],1)
        self.assertEqual(diag["home_teamDisplayNameOnly"],1)
        self.assertEqual(diag["sportMismatchOrAbsent"],1)
        self.assertNotIn("private name",json.dumps(diag))
        result=M["probe"]("test","2026-12-01",Opener(json.dumps({"success":True,"data":[m],"meta":{"has_more":False}}).encode()),local=[r])
        self.assertEqual(result["identitySchemaDiagnostic"]["match_idDecimalString"],1)
        self.assertNotIn("Alpha",json.dumps(result))


    def test_codes_only_fixture_and_private_set_preview(self):
        A=runpy.run_path(str(Path(__file__).with_name("sportstatsapi-volleyball-audit.py")))
        m={"sport":"volleyball","code":"m4fti","league_code":"l4wq","league_name":"Example League","start_at":"2026-12-01T01:00:00Z","status":"Finished","status_code":"final","home_team":{"code":"t2s","name":"Alpha","score":3},"away_team":{"code":"t9k","name":"Beta","score":0},"set_scores":{f"s{i}":{"home":25,"away":20} for i in range(1,4)}}
        r={"id":"x","a":"Beta","b":"Alpha","competition":"Example League","start":"2026-12-01T08:00:00+07:00","status":"completed","score":["0","3"],"winner":2,"periodScores":[["20"],["25",None]]}
        self.assertEqual(A["fixture_ids"](m),("m4fti","l4wq","t2s","t9k"))
        self.assertEqual(A["fixture_ids"]({**m,"match_code":"m4fti"}),A["fixture_ids"](m))
        self.assertIsNone(A["fixture_ids"]({**m,"match_code":"m907w"}))
        self.assertIsNone(A["fixture_ids"]({**m,"away_team":{"code":"t2s","name":"Beta"}}))
        self.assertIsNone(A["fixture_ids"]({**m,"away_team":{"id":9,"name":"Beta"}}))
        self.assertIsNone(A["fixture_ids"]({**m,"league_code":"../bad"}))
        self.assertEqual(A["compare"]([m,m],[r],"2026-12-01")["ambiguousMatches"],1)
        self.assertEqual(A["compare"]([m,{**m,"code":"m907w"}],[r],"2026-12-01")["ambiguousMatches"],1)
        self.assertEqual(A["compare"]([m],[r],"2026-12-01")["potentialFinalSetRecovery"],1)
        payload={"success":True,"data":[m],"meta":{"offset":0,"total":1,"limit":100,"sources":[{"name":"Example","licence":"Example terms","attribution":"Example credit"}]}}
        preview={}
        report=M["probe"]("test","2026-12-01",Opener(json.dumps(payload).encode()),local=[r],private_preview=preview)
        self.assertEqual(report["withTeamIdentifiers"],1)
        self.assertEqual(report["withCompleteFixtureIdentity"],1)
        self.assertEqual(report["withCodeFixtureIdentity"],1)
        self.assertEqual(report["identitySchemaDiagnostic"]["completeCodeIdentity"],1)
        self.assertTrue(report["coverageDiagnostic"]["sourcePageComplete"])
        self.assertEqual(report["privatePreviewStatus"],"ready")
        self.assertEqual(report["proposedMissingCells"],4)
        self.assertTrue(all(x["providerMatchId"]=="m4fti" for x in preview["proposedMissingCells"]))
        self.assertEqual(r["periodScores"],[["20"],["25",None]])
        self.assertNotIn("m4fti",json.dumps(report))

    def test_offset_pagination_requires_complete_evidence(self):
        p={"data":[{}],"meta":{"offset":0,"total":1,"limit":100}}
        self.assertTrue(M["complete_source_page"](p))
        for change in ({"offset":1},{"total":2},{"limit":0},{"has_more":True},{"next_cursor":"more"},{"warnings":["ignored"]},{"total":True}):
            self.assertFalse(M["complete_source_page"]({**p,"meta":{**p["meta"],**change}}))
        self.assertFalse(M["complete_source_page"]({"data":[{}],"meta":{}}))


    def test_display_name_matching_and_reverse_score_orientation(self):
        A=runpy.run_path(str(Path(__file__).with_name("sportstatsapi-volleyball-audit.py")))
        m={"sport":"volleyball","code":"m4fti","league_code":"l4wq","league_name":"Example League","start_at":"2026-12-01T01:00:00Z","status":"Finished","status_code":"final","home_team":{"code":"t2s","name":"Alpha","display_name":"Alpha Club","score":3},"away_team":{"code":"t9k","name":"Beta","display_name":"Beta Club","score":0},"set_scores":{f"s{i}":{"home":25,"away":20} for i in range(1,4)}}
        r={"id":"x","a":"Beta Club","b":"Alpha Club","competition":"Example League","start":"2026-12-01T08:00:00+07:00","status":"completed","score":["0","3"],"winner":2,"periodScores":[["20"],["25",None]]}
        preview=[]
        result=A["compare"]([m],[r],"2026-12-01",preview)
        self.assertEqual(result["uniqueExactMatches"],1)
        self.assertEqual(result["displayNameMatches"],1)
        self.assertEqual(result["potentialFinalSetRecovery"],1)
        self.assertEqual({(x["side"],x["set"],x["points"]) for x in preview},{("A",2,20),("A",3,20),("B",2,25),("B",3,25)})
        second={**r,"id":"y","a":"Beta","b":"Alpha"}
        self.assertEqual(A["compare"]([m],[r,second],"2026-12-01")["sourceMultiLocalAmbiguity"],2)
        self.assertEqual(A["compare"]([m],[r,second],"2026-12-01")["uniqueExactMatches"],0)
        bad={**m,"code":None}
        preview=[]
        result=A["compare"]([bad],[r],"2026-12-01",preview)
        self.assertEqual(result["nameOnlyReviewMatches"],1)
        self.assertEqual(result["sourceNameOnlyRows"],1)
        self.assertEqual(result["uniqueExactMatches"],0)
        self.assertEqual(preview,[])
        self.assertEqual(A["compare"]([m,bad],[r],"2026-12-01")["ambiguousMatches"],1)
        overlap={**m,"away_team":{**m["away_team"],"display_name":"Alpha Club"}}
        self.assertEqual(A["compare"]([overlap],[r],"2026-12-01")["sourceNameIdentityValid"],0)
        for change in ({"competition":"Other League"},{"start":"2026-12-01T08:01:00+07:00"}):
            self.assertEqual(A["compare"]([m],[{**r,**change}],"2026-12-01")["uniqueExactMatches"],0)


    def test_matching_obstacles_are_diagnostic_only(self):
        A=runpy.run_path(str(Path(__file__).with_name("sportstatsapi-volleyball-audit.py")))
        m={"sport":"volleyball","code":"m4fti","league_code":"l4wq","league_name":"Example League","start_at":"2026-12-01T01:00:00Z","home_team":{"code":"t2s","name":"Alpha","display_name":"Alpha Club"},"away_team":{"code":"t9k","name":"Beta"}}
        r={"id":"x","a":"Alpha Club","b":"Beta","competition":"Example League","start":"2026-12-01T08:00:00+07:00"}
        for change,reason in (({},"exactCandidate"),({"competition":"Other League"},"bothTeamsAndTimeLeagueDiffers"),({"start":"2026-12-01T08:15:00+07:00"},"bothTeamsLeagueKickoffWithinHour"),({"start":"2026-12-01T10:00:00+07:00"},"bothTeamsOtherTimeOrLeague"),({"b":"Gamma"},"oneTeamLeagueAndTime"),({"a":"Gamma","b":"Delta"},"leagueAndTimeOnly"),({"b":"Gamma","competition":"Other League"},"oneTeamAndTimeLeagueDiffers"),({"a":"Gamma","b":"Delta","start":"2026-12-01T10:00:00+07:00"},"leagueOnlyOrDifferentKickoff"),({"a":"Gamma","b":"Delta","competition":"Other League"},"noComparableIdentity"),({"sourceConflicts":["x"]},"ambiguousOrDisputedExactCandidate")):
            local=[{**r,**change}]
            self.assertEqual(A["matching_obstacles"]([m],local,"2026-12-01"),{reason:1})
            if reason!="exactCandidate":
                self.assertEqual(A["compare"]([m],local,"2026-12-01")["uniqueExactMatches"],0)
        self.assertEqual(A["matching_obstacles"]([m,m],[r],"2026-12-01"),{"duplicateSourceIdentity":2})
        self.assertEqual(A["matching_obstacles"]([m],[r],"2026-12-02"),{"outsideUtcDay":1})
        self.assertEqual(A["matching_obstacles"]([{**m,"code":None}],[r],"2026-12-01"),{"invalidSourceIdentity":1})
        p={"success":True,"data":[m],"meta":{}}
        o=Opener(json.dumps(p).encode())
        report=M["probe"]("test","2026-12-01",o,local=[r])
        self.assertIsNone(report["hasMoreExplicit"])
        self.assertFalse(report["pageCompletenessVerified"])
        self.assertEqual(report["matchingObstacleDiagnostic"],{"exactCandidate":1})
        self.assertNotIn("Alpha",json.dumps(report))
        self.assertEqual(len(o.requests),1)


    def test_league_label_review_uses_primary_context_without_binding(self):
        A=runpy.run_path(str(Path(__file__).with_name("sportstatsapi-volleyball-audit.py")))
        m={"sport":"volleyball","code":"m4fti","league_code":"l4wq","league_name":"Example League","start_at":"2026-12-01T01:00:00Z","home_team":{"code":"t2s","name":"Alpha"},"away_team":{"code":"t9k","name":"Beta"}}
        r={"id":"x","a":"Alpha","b":"Beta","competition":"Alternate League","start":"2026-12-01T08:00:00+07:00","provider":"ESPN","source":"https://www.espn.com/game/1","aId":1,"bId":2,"status":"scheduled","sourceContexts":[{"provider":"ESPN","source":"https://www.espn.com/game/1","teamIds":["1","2"],"leagueName":"Example League"}]}
        preview=[]
        result=A["league_label_review"]([m],[r],"2026-12-01",preview)
        self.assertEqual(result["uniqueLeagueReviewCandidates"],1)
        self.assertEqual(result["primaryContextLabelMatches"],1)
        self.assertEqual(preview[0]["providerLeagueId"],"l4wq")
        self.assertEqual(preview[0]["status"],"review_required")
        self.assertEqual(A["compare"]([m],[r],"2026-12-01")["uniqueExactMatches"],0)
        for change in ({"sourceContexts":[]},{"aId":3},{"source":"https://www.espn.com/game/2"},{"sourceContexts":[{**r["sourceContexts"][0],"teamIds":["2","1"]}]},{"sourceContexts":r["sourceContexts"]+[{**r["sourceContexts"][0],"leagueName":"Other"}]}):
            result=A["league_label_review"]([m],[{**r,**change}],"2026-12-01")
            self.assertEqual(result["primaryContextLabelMatches"],0)
            self.assertEqual(result["unresolvedLeagueLabels"],1)
        for local,remote in (([r,{**r,"id":"y"}],[m]),([r],[m,{**m,"code":"m907w"}]),([r],[m,{**m,"code":None}]),([{**r,"sourceConflicts":["x"]}],[m]),([{**r,"status":"cancelled"}],[m])):
            self.assertEqual(A["league_label_review"](remote,local,"2026-12-01")["uniqueLeagueReviewCandidates"],0)
        self.assertNotIn("Alpha",json.dumps(result))

    def test_league_review_private_preview_requires_complete_page_and_credit(self):
        m={"sport":"volleyball","code":"m4fti","league_code":"l4wq","league_name":"Example League","start_at":"2026-12-01T01:00:00Z","home_team":{"code":"t2s","name":"Alpha"},"away_team":{"code":"t9k","name":"Beta"}}
        r={"id":"x","a":"Alpha","b":"Beta","competition":"Alternate League","start":"2026-12-01T08:00:00+07:00","status":"scheduled"}
        meta={"offset":0,"total":1,"limit":100,"sources":[{"name":"Example","licence":"Example terms","attribution":"Example credit"}]}
        p={"success":True,"data":[m],"meta":meta}
        preview={}
        report=M["probe"]("test","2026-12-01",Opener(json.dumps(p).encode()),local=[r],private_preview=preview)
        self.assertEqual(report["leagueLabelReviewDiagnostic"]["uniqueLeagueReviewCandidates"],1)
        self.assertEqual(report["leagueIdentityReviewCount"],1)
        self.assertEqual(preview["schemaVersion"],2)
        self.assertEqual(preview["leagueIdentityReviews"][0]["providerMatchId"],"m4fti")
        self.assertNotIn("m4fti",json.dumps(report))
        self.assertEqual(preview["proposedMissingCells"],[])
        for badmeta in ({**meta,"total":2},{**meta,"sources":[]}):
            preview={}
            report=M["probe"]("test","2026-12-01",Opener(json.dumps({**p,"meta":badmeta}).encode()),local=[r],private_preview=preview)
            self.assertEqual(preview,{})
            self.assertEqual(report["leagueLabelReviewDiagnostic"]["uniqueLeagueReviewCandidates"],1)
            self.assertNotIn("leagueIdentityReviewCount",report)

if __name__=="__main__":
    unittest.main()
