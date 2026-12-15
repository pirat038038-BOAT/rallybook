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
        checked="2026-11-30T11:00:00Z"
        payload=dict(competition=COMP,tables=[table()])
        # A retained side must belong to the identical native pre-match snapshot.
        original=M["record"](table()["rows"][0],COMP,"League / A",checked,M["BASE"]+"/competitions/cp_a/standings")
        r=row(standings=[original,None]);doc={"matches":[r]}
        self.assertEqual(M["fill"](doc,M["bind"]([r],[match()]),payload,checked),1)
        self.assertIs(r["standings"][0],original)
        self.assertEqual(r["standings"][0]["rank"],1)
        self.assertEqual(r["standings"][1]["points"],0)
        self.assertEqual(M["fill"](doc,M["bind"]([r],[match()]),payload,checked),0)

    def test_standings_reject_unverified_or_incompatible_existing_side(self):
        from copy import deepcopy
        checked="2026-11-30T11:00:00Z"
        payload=dict(competition=COMP,tables=[table()])
        original=M["record"](table()["rows"][0],COMP,"League / A",checked,M["BASE"]+"/competitions/cp_a/standings")
        for existing in ({"rank":3},dict(original,provider="Other"),dict(original,scope="League / B"),
                         dict(original,season="2025"),dict(original,rank=3),
                         dict(original,checkedAt="2026-11-30T10:00:00Z")):
            with self.subTest(existing=existing):
                r=row(standings=[existing,None])
                before=deepcopy(r)
                self.assertEqual(M["fill"]({"matches":[r]},M["bind"]([r],[match()]),payload,checked),0)
                self.assertEqual(r,before)

    def test_standings_require_verified_pre_match_time(self):
        from copy import deepcopy
        payload=dict(competition=COMP,tables=[table()])
        for change,checked in (({},"2026-11-30T12:00:00Z"),({},"2026-11-30T12:01:00Z"),
                               ({},"invalid"),({"status":"live"},"2026-11-30T11:00:00Z"),
                               ({"kickoffConfirmed":False},"2026-11-30T11:00:00Z"),
                               ({"timeValid":False},"2026-11-30T11:00:00Z")):
            with self.subTest(change=change,checked=checked):
                r=row(**change)
                before=deepcopy(r)
                self.assertEqual(M["fill"]({"matches":[r]},M["bind"]([r],[match()]),payload,checked),0)
                self.assertEqual(r,before)
    def test_ambiguous_pool(self):
        r=row()
        self.assertEqual(M["fill"]({"matches":[r]},M["bind"]([r],[match()]),dict(competition=COMP,tables=[table(),table()]),"2026-11-30T11:00:00Z"),0)
    def test_invalid_counts(self):
        t=table();t["rows"][0]["won"]=3;r=row()
        self.assertEqual(M["fill"]({"matches":[r]},M["bind"]([r],[match()]),dict(competition=COMP,tables=[t]),"2026-11-30T11:00:00Z"),0)

    def test_completed_result_recovery(self):
        r=row(status="unconfirmed")
        m=match(status="finished",sets_complete=True,score={"a":3,"b":0},winner="a",sets=[{"set":i,"a":25,"b":20} for i in range(1,4)])
        self.assertEqual(M["fill_results"]({"matches":[r]},[m],"2026-11-30T14:00:00Z"),1)
        self.assertEqual((r["score"],r["winner"],r["periodScores"]),(["3","0"],1,[["25"]*3,["20"]*3]))
    def test_reverse_result(self):
        r=row(a="Beta",b="Alpha",status="completed")
        m=match(status="finished",sets_complete=True,score={"a":3,"b":0},winner="a",sets=[{"set":i,"a":25,"b":20} for i in range(1,4)])
        self.assertEqual(M["fill_results"]({"matches":[r]},[m],"2026-11-30T14:00:00Z"),1)
        self.assertEqual((r["score"],r["winner"]),(["0","3"],2))
    def test_result_conflict(self):
        r=row(status="completed",score=["0","3"])
        m=match(status="finished",sets_complete=True,score={"a":3,"b":0},winner="a",sets=[{"set":i,"a":25,"b":20} for i in range(1,4)])
        self.assertEqual(M["fill_results"]({"matches":[r]},[m],"2026-11-30T14:00:00Z"),0)
    def test_incomplete_sets(self):
        m=match(status="finished",sets_complete=False,score={"a":3,"b":0},winner="a",sets=[])
        self.assertIsNone(M["final_result"](m))

    def test_result_gap_detection(self):
        from datetime import datetime,timezone
        now=datetime(2026,11,30,14,tzinfo=timezone.utc)
        self.assertTrue(M["needs_result"](row(status="unconfirmed"),now))
        self.assertFalse(M["needs_result"](row(start="2026-11-30T15:00:00Z"),now))
        final=row(status="completed",score=["3","1"],winner=1,periodScores=[["25","20","25","25"],["20","25","20","20"]])
        self.assertFalse(M["needs_result"](final,now))
        final["periodScores"]=[["25"],["20"]]
        self.assertTrue(M["needs_result"](final,now))
    def test_free_plan_date_rotation(self):
        from datetime import datetime,timezone
        now=datetime(2026,11,30,18,tzinfo=timezone.utc)
        self.assertEqual(M["query_day"](now,True),"2026-11-29")
        self.assertEqual(M["query_day"](now,False),"2026-11-30")
        self.assertEqual(M["query_day"](now.replace(hour=19),True),"2026-11-30")

    def test_complete_partial_set_scores(self):
        m=match(status="finished",sets_complete=True,score={"a":3,"b":0},winner="a",sets=[{"set":i,"a":25,"b":20} for i in range(1,4)])
        r=row(status="completed",score=["3","0"],winner=1,periodScores=[["25",None],["20","20"]])
        self.assertEqual(M["fill_results"]({"matches":[r]},[m],"2026-11-30T14:00:00Z"),1)
        self.assertEqual(r["periodScores"],[["25"]*3,["20"]*3])
        r=row(status="completed",score=["3","0"],winner=1,periodScores=[["25"],["19"]])
        self.assertEqual(M["fill_results"]({"matches":[r]},[m],"2026-11-30T14:00:00Z"),0)

    def test_pagination_progress(self):
        self.assertEqual(M["next_page"]({"next_page":2},1),2)
        self.assertEqual(M["next_page"]({"next_page":3},2),3)
        for meta in ({"next_page":None},{"next_page":1},{"next_page":5},{"next_page":"2"},None):
            self.assertEqual(M["next_page"](meta,1),1)
        self.assertEqual(M["next_page"]({"next_page":101},100),1)
    def test_standing_priority_rotates_unresolved_leagues(self):
        from datetime import datetime,timezone,timedelta
        now=datetime(2026,12,1,12,tzinfo=timezone.utc)
        counts={"cp_a":9,"cp_b":3,"cp_c":1}
        choose=M["choose_competition"]
        self.assertEqual(choose(counts,{},now),"cp_a")
        self.assertEqual(choose(counts,{"cp_a":now.isoformat()},now),"cp_b")
        self.assertEqual(choose(counts,{"cp_a":now.isoformat(),"cp_b":now.isoformat()},now),"cp_c")
        self.assertEqual(choose(counts,{"cp_a":now.isoformat(),"cp_b":(now-timedelta(hours=2)).isoformat(),"cp_c":(now-timedelta(hours=1)).isoformat()},now),"cp_b")
        self.assertIsNone(choose({"bad/id":10},{},now))
        self.assertEqual(choose(counts,{"cp_a":"invalid"},now),"cp_a")

    def test_provider_retry_after(self):
        from datetime import datetime,timezone,timedelta
        now=datetime(2026,11,30,12,tzinfo=timezone.utc)
        self.assertEqual(M["retry_deadline"]("7200",now),now+timedelta(hours=2))
        self.assertEqual(M["retry_deadline"]("Mon, 30 Nov 2026 15:00:00 GMT",now),now+timedelta(hours=3))
        for value in (None,"0","bad","-10","Sun, 29 Nov 2026 12:00:00 GMT"):
            self.assertEqual(M["retry_deadline"](value,now),now+timedelta(hours=1))

    def test_connection_permission(self):
        permission=M["recovery_permission"]
        self.assertEqual(permission({"status":"free_key_verified","remaining":50},False),"publication_not_approved")
        for report in ({"status":"missing_secret"},{"status":"unauthorized"},{"status":"rate_limited"},{"status":"not_verified_free_plan"}):
            self.assertEqual(permission(report,True),"free_plan_not_verified")
        for remaining in (0,5,None,True,"50"):
            self.assertEqual(permission({"status":"free_key_verified","remaining":remaining},True),"reserve_quota")
        self.assertEqual(permission({"status":"free_key_verified","remaining":6},True),"allowed")

    def test_complete_standings_validates_numbers_and_nested_fallback(self):
        complete=M["complete"]
        valid=dict(rank=1,points=0,wins=0,losses=0)
        self.assertTrue(complete(valid))
        self.assertTrue(complete(dict(valid,views={"overall":{"wins":None,"losses":0}})))
        for k,v in (("rank",0),("wins",-1),("losses",True),("points","0"),("points",float("inf")),("rank",1.5)):
            with self.subTest(field=k,value=v):
                self.assertFalse(complete(dict(valid,**{k:v})))

    def test_standing_gap_requires_two_sides_and_excludes_disputes(self):
        valid=dict(rank=1,points=0,wins=0,losses=0)
        fixtures=[row(id="full",standings=[valid,valid]),row(id="one",standings=[valid]),
                  row(id="empty",standings=[]),row(id="bad",standings={"a":valid}),
                  row(id="disputed",sourceConflicts=["conflict"]),row(id="finished",status="completed"),
                  row(id="live",status="live",standings=[valid,None])]
        self.assertEqual([r["id"] for r in M["standing_gaps"](fixtures)],["one","empty","bad","live"])

    def test_duplicate_ids_and_malformed_provider_identity(self):
        self.assertEqual(M["bind"]([row(),row(a="Gamma",b="Delta")],[match()]),{})
        self.assertEqual(M["bind"]([row()],[match(),match(team_a={"id":"tm_c","name":"Gamma"})]),{})
        self.assertEqual(set(M["bind"]([row()],[match(id="mt_bad",team_a=True),match()])),{"m"})

    def test_recover_one_missing_standings_side(self):
        checked="2026-11-30T11:00:00Z"
        original=M["record"](table()["rows"][0],COMP,"League / A",checked,M["BASE"]+"/competitions/cp_a/standings")
        r=row(standings=[original])
        self.assertEqual(M["fill"]({"matches":[r]},M["bind"]([r],[match()]),dict(competition=COMP,tables=[table()]),checked),1)
        self.assertIs(r["standings"][0],original)
        self.assertEqual(r["standings"][1]["points"],0)

    def test_bad_table_rows_do_not_block_valid_table(self):
        r=row()
        t=table()
        t["rows"].extend([True,{"team":True}])
        self.assertEqual(M["fill"]({"matches":[r]},M["bind"]([r],[match()]),dict(competition=COMP,tables=[True,t]),"2026-11-30T11:00:00Z"),2)
        self.assertIsNone(M["final_result"](match(status="finished",sets_complete=True,score=True)))

    def test_gap_detection_consistency_and_disputes(self):
        from datetime import datetime,timezone
        now=datetime(2026,11,30,14,tzinfo=timezone.utc)
        r=row(status="completed",score=[3,0],winner=1,periodScores=[[25,20,25],[20,25,20]])
        self.assertTrue(M["needs_result"](r,now))
        self.assertTrue(M["needs_result"](dict(r,periodScores=True),now))
        self.assertTrue(M["needs_result"](dict(r,winner=True),now))
        self.assertFalse(M["needs_result"](dict(r,sourceConflicts=["disputed"]),now))
        self.assertFalse(M["needs_result"](dict(r,periodScores=[[25,25,25],[20,20,20]]),now))

    def test_collection_window_crosses_bangkok_midnight(self):
        from datetime import datetime,timezone
        now=datetime(2026,12,1,16,tzinfo=timezone.utc)
        self.assertEqual(M["snapshot_days"](now),["2026-11-29","2026-11-30","2026-12-01","2026-12-02"])
        rows=[row(id="past",start="2026-11-30T20:00:00Z"),row(id="nextLocal",start="2026-12-01T20:00:00Z"),row(id="outside",start="2026-12-02T20:00:00Z"),row(id="disputed",start="2026-12-01T21:00:00Z",sourceConflicts=["x"])]
        counts=M["collection_gaps"](rows,now)
        self.assertEqual(counts,{"2026-12-01":1,"2026-11-30":1})
        self.assertEqual(M["collection_day"](now,counts),"2026-12-01")
        self.assertEqual(M["collection_day"](now,{"2026-12-01":0,"2026-11-30":1}),"2026-11-30")
        self.assertEqual(M["snapshot_days"](now.replace(hour=18)),["2026-11-30","2026-12-01","2026-12-02","2026-12-03"])

    def test_standing_request_reused_for_two_local_dates(self):
        a=row(id="today")
        b=row(id="tomorrow",start="2026-11-30T18:00:00Z")
        external=[match(),match(id="mt_b",start_utc=b["start"])]
        links,counts=M["standing_targets"]([a,b],external)
        self.assertEqual(counts,{"cp_a":2})
        self.assertEqual(set(links),{"today","tomorrow"})
        payload=dict(competition=COMP,tables=[table()])
        self.assertEqual(sum(M["fill"]({"matches":[r]},links,payload,"2026-11-30T11:00:00Z") for r in [a,b]),4)
        self.assertEqual(b["standings"][0]["rank"],1)

    def test_standing_target_rejects_ambiguous_cross_snapshot_identity(self):
        links,counts=M["standing_targets"]([row(id="one"),row(id="two")],[match()])
        self.assertEqual(links,{})
        self.assertEqual(counts,{})

    def test_free_quota_validates_both_responses(self):
        valid=M["valid_quota"]
        for value in (0,5,49,50):self.assertTrue(valid(value,50))
        for value in (None,True,-1,51,"50",3.5):self.assertFalse(valid(value,50))
        for limit in (None,100,"50",50.0,True):self.assertFalse(valid(10,limit))

    def test_collection_diagnostics_counts_requested_day_only(self):
        from datetime import datetime,timezone
        now=datetime(2026,11,30,13,tzinfo=timezone.utc)
        rows=[row(),row(id="unmatched",a="Gamma",b="Delta"),row(id="tomorrow",start="2026-12-01T12:00:00Z")]
        result=M["collection_diagnostics"](rows,[match()],"2026-11-30",now)
        self.assertEqual(result,dict(localFixtures=2,providerFixtures=1,exactBoundFixtures=1,resultOrMetadataGapFixtures=2,exactBoundResultOrMetadataGaps=1,standingGapFixtures=2,exactBoundStandingGaps=1))

    def test_collection_diagnostics_rejects_ambiguous_identity(self):
        from datetime import datetime,timezone
        now=datetime(2026,11,30,13,tzinfo=timezone.utc)
        result=M["collection_diagnostics"]([row(),row(id="duplicate")],[match()],"2026-11-30",now)
        self.assertEqual(result["exactBoundFixtures"],0)
        self.assertEqual(result["exactBoundStandingGaps"],0)

    def test_live_to_verified_final(self):
        m=match(status="finished",sets_complete=True,score={"a":3,"b":0},winner="a",sets=[{"set":i,"a":25,"b":20} for i in range(1,4)])
        r=row(status="live",score=[1,0],periodScores=[[25],[20]])
        self.assertEqual(M["fill_results"]({"matches":[r]},[m],"2026-11-30T16:00:00Z"),1)
        self.assertEqual((r["status"],r["score"],r["winner"]),("completed",["3","0"],1))
        for conflict in (dict(score=[1,1]),dict(periodScores=[[25],[19]]),dict(winner=True),dict(sourceConflicts=["disputed"])):
            r=row(**(dict(status="live",score=[1,0],periodScores=[[25],[20]])|conflict))
            self.assertEqual(M["fill_results"]({"matches":[r]},[m],"2026-11-30T16:00:00Z"),0)
        r=row(status="live")
        self.assertEqual(M["fill_results"]({"matches":[r]},[dict(m,sets_complete=False)],"2026-11-30T16:00:00Z"),0)

    def test_stale_live_gap_requires_elapsed_time(self):
        from datetime import datetime,timezone
        r=row(status="live")
        self.assertFalse(M["needs_result"](r,datetime(2026,11,30,14,tzinfo=timezone.utc)))
        self.assertTrue(M["needs_result"](r,datetime(2026,11,30,15,tzinfo=timezone.utc)))

    def test_global_result_binding_rejects_ambiguous_cross_snapshot_match(self):
        a=row(id="one")
        b=row(id="two")
        m=match(status="finished",sets_complete=True,score={"a":3,"b":0},winner="a",sets=[{"set":i,"a":25,"b":20} for i in range(1,4)])
        links=M["bind"]([a,b],[m],M["RESULT_STATUSES"])
        self.assertEqual(links,{})
        self.assertEqual(M["fill_results"]({"matches":[a]},[m],"2026-11-30T16:00:00Z",links),0)
        self.assertEqual(M["bind"]([a],[dict(m,id="../other")]),{})

    def test_identity_gap_analysis_separates_obstacles(self):
        from copy import deepcopy
        local=row()
        candidates=[
            match(),
            dict(match(),start_utc="2026-11-30T12:30:00Z"),
            dict(match(),start_utc="2026-11-30T14:00:00Z"),
            dict(match(),competition={"id":"cp_x","name":"Other League"}),
            dict(match(),gender="men"),
            dict(match(),team_a={"id":"tm_z","name":"Other"}),
            dict(match(),id="invalid"),
            dict(match(),discipline="beach"),
            None,
        ]
        before=deepcopy(local)
        result=M["identity_gap_analysis"]([local],candidates,"2026-11-30")
        self.assertEqual(result,{"competitionNotEqual":1,"genderOrDisciplineNotEqual":1,"invalidProviderIdentity":1,"invalidProviderRow":1,"kickoffNotEqual":1,"nearKickoffOnly":1,"nonIndoorProviderRow":1,"possibleExactIdentity":1,"teamNamesNotFound":1})
        self.assertEqual(local,before)
        self.assertEqual(M["bind"]([local],[candidates[1]]),{})
    
    def test_identity_gap_analysis_ambiguous_and_disputed(self):
        self.assertEqual(M["identity_gap_analysis"]([row(id="one"),row(id="two")],[match()],"2026-11-30"),{"ambiguousLocalIdentity":1})
        self.assertEqual(M["identity_gap_analysis"]([row(sourceConflicts=["disputed"])],[match()],"2026-11-30"),{"disputedOrUnsupportedStatus":1})

    def test_unmatched_page_uses_spare_request(self):
        choose=M["unmatched_next_page"]
        rows=[row()]
        external=[match(team_a={"id":"tm_x","name":"Other"})]
        self.assertEqual(choose(rows,external,{"next_page":2},1,49),2)
        self.assertEqual(choose(rows,external,{"next_page":3},2,6),3)
        for remaining in (None,True,0,5,51):
            self.assertIsNone(choose(rows,external,{"next_page":2},1,remaining))
        for meta in (None,{},{"next_page":1},{"next_page":3}):
            self.assertIsNone(choose(rows,external,meta,1,49))
        self.assertIsNone(choose(rows,[match()],{"next_page":2},1,49))

    def test_unmatched_page_keeps_completed_result_recovery_priority(self):
        self.assertIsNone(M["unmatched_next_page"]([row(status="completed")],[match()],{"next_page":2},1,49))

    def test_complete_match_page_evidence(self):
        complete=M["complete_match_pages"]
        first={"page":1,"total_pages":2,"total":2,"next_page":2}
        second={"page":2,"total_pages":2,"total":2,"next_page":None}
        a=match()
        b=match(id="mt_b",start_utc="2026-11-30T13:00:00Z")
        self.assertTrue(complete([(first,[a]),(second,[b])]))
        self.assertFalse(complete([(first,[a])]))
        self.assertFalse(complete([(second,[b])]))
        self.assertFalse(complete([(first,[a]),(second,[a])]))
        self.assertFalse(complete([(first,[a]),(dict(second,total=3),[b])]))
        self.assertFalse(complete([(first,[a]),(dict(second,next_page=3),[b])]))
        self.assertFalse(complete([(dict(first,next_cursor="more"),[a]),(second,[b])]))
        self.assertFalse(complete([(first,[a]),(second,[])]))
        self.assertTrue(complete([({"page":1,"total_pages":1,"total":1},[a])]))
        self.assertFalse(complete([({"page":True,"total_pages":1,"total":1},[a])]))

    def test_complete_pages_enable_only_unambiguous_missing_gender(self):
        a=match()
        b=match(id="mt_b",start_utc="2026-11-30T13:00:00Z")
        pages=[({"page":1,"total_pages":2,"total":2,"next_page":2},[a]),({"page":2,"total_pages":2,"total":2},[b])]
        r=row(gender=None)
        self.assertEqual(M["META"]["recover"]([r],[a,b],"2026-11-30T14:00:00Z",M["complete_match_pages"](pages)),1)
        self.assertEqual(r["gender"],"women")
        r=row(gender=None)
        self.assertEqual(M["META"]["recover"]([r],[a],"2026-11-30T14:00:00Z",False),0)


    def test_identity_whitespace_normalization(self):
        r=row(a="Alpha\u00a0 Club",competition="Example   League")
        m=match(team_a={"id":"tm_a","name":"Alpha Club"})
        self.assertEqual(M["bind"]([r],[m])["m"][3],("tm_a","tm_b"))

    def test_identity_normalization_does_not_guess(self):
        m=match(team_a={"id":"tm_a","name":"Alpha Club"})
        for r in (row(a="AlphaClub"),row(a="Alpha Club U21"),row(a={"name":"Alpha Club"})):
            self.assertEqual(M["bind"]([r],[m]),{})
        self.assertEqual(M["bind"]([row(a="Alpha Club"),row(id="other",a="Alpha  Club")],[m]),{})


    def test_rolling_request_history(self):
        from datetime import datetime,timezone,timedelta
        now=datetime(2026,12,1,14,tzinfo=timezone.utc)
        recent=(now-timedelta(hours=1)).isoformat()
        expired=(now-timedelta(hours=24)).isoformat()
        self.assertEqual(M["rolling_requests"]({"lastAttempt":recent},now),[recent,recent])
        self.assertEqual(M["rolling_requests"]({"requestAttempts":[expired,recent]},now),[recent])
        for invalid in ("bad",{},[None],["bad"],[(now+timedelta(seconds=1)).isoformat()]):
            self.assertIsNone(M["rolling_requests"]({"requestAttempts":invalid},now))

    def test_rolling_request_reserve_caps_at_45(self):
        from datetime import datetime,timezone,timedelta
        from unittest.mock import patch
        now=datetime(2026,12,1,14,tzinfo=timezone.utc)
        recent=(now-timedelta(hours=1)).isoformat()
        state={"requestAttempts":[recent]*44}
        with patch.dict(M["reserve_request"].__globals__,{"save_state":lambda s:None}):
            self.assertTrue(M["reserve_request"](state,now))
            self.assertEqual(len(state["requestAttempts"]),45)
            self.assertFalse(M["reserve_request"](state,now))
            self.assertTrue(M["reserve_request"](state,now+timedelta(hours=24)))
            self.assertEqual(len(state["requestAttempts"]),1)


    def test_collection_date_rotates_by_attempt_not_queue_hour(self):
        from datetime import datetime,timezone,timedelta
        now=datetime(2026,12,1,14,tzinfo=timezone.utc)
        counts={"2026-12-01":59,"2026-11-30":12}
        self.assertEqual(M["collection_day"](now,counts,{}),"2026-12-01")
        state={"lastAttempt":(now-timedelta(hours=1)).isoformat(),"queryDate":"2026-12-01"}
        attempts=M["collection_attempts"](state,now)
        self.assertEqual(M["collection_day"](now,counts,attempts),"2026-11-30")
        attempts["2026-11-30"]=now.isoformat()
        self.assertEqual(M["collection_day"](now+timedelta(hours=1),counts,attempts),"2026-12-01")
        self.assertEqual(M["collection_day"](now,{"2026-12-01":0,"2026-11-30":2},attempts),"2026-11-30")

    def test_collection_date_attempts_prune_expired_and_invalid(self):
        from datetime import datetime,timezone,timedelta
        now=datetime(2026,12,1,14,tzinfo=timezone.utc)
        recent=(now-timedelta(hours=1)).isoformat()
        state={"dateAttempts":{"2026-11-29":recent,"2026-11-30":"invalid","2026-12-01":(now+timedelta(hours=1)).isoformat()},"lastAttempt":recent,"queryDate":"2026-11-30"}
        self.assertEqual(M["collection_attempts"](state,now),{"2026-11-30":recent})


    def test_fixture_inventory_classifies_unmatched_candidates(self):
        from datetime import datetime,timezone
        now=datetime(2026,11,30,11,tzinfo=timezone.utc)
        local=row()
        external=[match(),match(id="mt_b",start_utc="2026-11-30T14:00:00Z"),match(id="mt_c",team_b={"id":"tm_c","name":"Gamma"}),match(id="mt_d",team_a={"id":"tm_c","name":"Gamma"},team_b={"id":"tm_d","name":"Delta"}),match(id="mt_e",discipline="beach")]
        from copy import deepcopy
        before=deepcopy(external)
        self.assertEqual(M["fixture_inventory"]([local],external,"2026-11-30",now),{"existingExactNamesTimeLeague":1,"possibleRescheduleOrLeagueAlias":1,"possibleTeamAlias":1,"unmatchedReviewCandidates":1,"unmatchedFutureReviewCandidates":1,"invalidOrUnsupported":1})
        self.assertEqual(external,before)

    def test_fixture_inventory_rejects_duplicate_id_or_identity(self):
        from datetime import datetime,timezone
        now=datetime(2026,11,30,11,tzinfo=timezone.utc)
        m=match()
        self.assertEqual(M["fixture_inventory"]([],[m,m],"2026-11-30",now),{"duplicateProviderId":2})
        self.assertEqual(M["fixture_inventory"]([],[m,match(id="mt_b")],"2026-11-30",now),{"duplicateProviderIdentity":2})
        self.assertEqual(M["fixture_inventory"]([],[m],"2026-11-29",now),{"outsideRequestedUtcDay":1,"unmatchedReviewCandidates":1,"unmatchedFutureReviewCandidates":1})


    def test_league_alias_review_does_not_bind_or_modify(self):
        from copy import deepcopy
        r=row()
        m=match(competition={**COMP,"name":"Alternate League"})
        before=deepcopy(r)
        checked="2026-11-30T14:00:00Z"
        reviews=M["league_alias_candidates"]([r],[m],"2026-11-30",checked)
        self.assertEqual(len(reviews),1)
        self.assertEqual(reviews[0]["localCompetition"],"Example League")
        self.assertEqual(reviews[0]["providerCompetitionId"],"cp_a")
        self.assertEqual(reviews[0]["status"],"review_required")
        self.assertEqual(M["bind"]([r],[m]),{})
        self.assertEqual(r,before)
        for bad in (dict(gender="men"),dict(sourceConflicts=["disputed"]),dict(status="cancelled"),dict(start="2026-11-30T12:01:00Z")):
            self.assertEqual(M["league_alias_candidates"]([row(**bad)],[m],"2026-11-30",checked),[])
        self.assertEqual(M["league_alias_candidates"]([r,row(id="other")],[m],"2026-11-30",checked),[])
        self.assertEqual(M["league_alias_candidates"]([r],[m,match(id="mt_b")],"2026-11-30",checked),[])
        self.assertEqual(M["league_alias_candidates"]([r],[dict(m,id={})],"2026-11-30",checked),[])

    def test_league_alias_review_retention(self):
        from datetime import datetime,timezone,timedelta
        now=datetime(2026,12,1,14,tzinfo=timezone.utc)
        m=match(competition={**COMP,"name":"Alternate League"})
        recent=M["league_alias_candidates"]([row()],[m],"2026-11-30",(now-timedelta(days=1)).isoformat())
        old=dict(recent[0],checkedAt=(now-timedelta(days=8)).isoformat())
        current=dict(recent[0],checkedAt=now.isoformat())
        self.assertEqual(M["retain_alias_reviews"]([old],recent,now),recent)
        self.assertEqual(M["retain_alias_reviews"](recent,[current],now),[current])
        self.assertEqual(M["retain_alias_reviews"]([old],[],now),[])


    def test_corroborated_fixture_metadata_different_league(self):
        m=match(competition={**COMP,"name":"Alternate League"},status="finished",sets_complete=True,score={"a":3,"b":0},winner="a",sets=[{"set":i,"a":25,"b":20} for i in range(1,4)],round="Final",pool="A")
        r=row(provider="Scores24",status="completed",gender=None,discipline=None,score=["3","0"],winner=1,periodScores=[["25"]*3,["20"]*3])
        checked="2026-11-30T14:00:00Z"
        self.assertEqual(M["corroborated_metadata"]([r],[m],"2026-11-30",checked,True),{"matchedFixtures":1,"recoveredFields":4})
        self.assertEqual((r["gender"],r["discipline"],r["round"],r["pool"]),("women","teams","Final","A"))
        self.assertEqual(r["competition"],"Example League")
        self.assertEqual(r["score"],["3","0"])
        self.assertEqual(r["fieldEvidence"]["round"]["source"],"https://api.volleyballapi.com/v1/matches/mt_a")
        self.assertEqual(M["bind"]([r],[m],M["RESULT_STATUSES"]),{})
        rev=row(provider="ESPN",status="completed",a="Beta",b="Alpha",score=["0","3"],winner=2,periodScores=[["20"]*3,["25"]*3])
        self.assertEqual(M["corroborated_metadata"]([rev],[m],"2026-11-30",checked,True),{"matchedFixtures":1,"recoveredFields":2})

    def test_corroborated_metadata_rejects_unverified_or_ambiguous_result(self):
        m=match(competition={**COMP,"name":"Alternate League"},status="finished",sets_complete=True,score={"a":3,"b":0},winner="a",sets=[{"set":i,"a":25,"b":20} for i in range(1,4)],round="Final")
        base=dict(provider="Scores24",status="completed",score=["3","0"],winner=1,periodScores=[["25"]*3,["20"]*3])
        checked="2026-11-30T14:00:00Z"
        for change in (dict(provider="VolleyballAPI"),dict(volleyballResultRecovery={"provider":"VolleyballAPI"}),dict(winner=True),dict(gender="men"),dict(discipline="beach"),dict(sourceConflicts=["disputed"]),dict(periodScores=[["25"]*3,["20","20","19"]]),dict(periodScores=[[],[]]),dict(status="scheduled"),dict(start="2026-11-30T12:01:00Z")):
            r=row(**(base|change))
            self.assertEqual(M["corroborated_metadata"]([r],[m],"2026-11-30",checked,True),{"matchedFixtures":0,"recoveredFields":0})
            self.assertNotIn("round",r)
        for local,remote,complete in (([row(**base)],[m],False),([row(**base),row(**(base|{"id":"m2"}))],[m],True),([row(**base)],[m,dict(m,id="mt_b")],True),([row(**base)],[dict(m,sets_complete=False)],True)):
            self.assertEqual(M["corroborated_metadata"](local,remote,"2026-11-30",checked,complete),{"matchedFixtures":0,"recoveredFields":0})


    def test_corroborated_team_spelling_with_exact_opponent(self):
        m=match(team_a={"id":"tm_a","name":"Álpha-Club"},status="finished",sets_complete=True,score={"a":3,"b":0},winner="a",sets=[{"set":i,"a":25,"b":20} for i in range(1,4)],round="Final",pool="A")
        base=dict(provider="Scores24",status="completed",a="Alpha Club",score=["3","0"],winner=1,periodScores=[["25"]*3,["20"]*3])
        checked="2026-11-30T14:00:00Z"
        r=row(**base)
        self.assertEqual(M["corroborated_metadata"]([r],[m],"2026-11-30",checked,True),{"matchedFixtures":1,"recoveredFields":2})
        self.assertEqual(r["a"],"Alpha Club")
        self.assertEqual(r["round"],"Final")
        self.assertEqual(r["score"],["3","0"])
        self.assertEqual(M["bind"]([r],[m],M["RESULT_STATUSES"]),{})
        rev=row(**(base|dict(a="Beta",b="Alpha Club",winner=2,score=["0","3"],periodScores=[["20"]*3,["25"]*3])))
        self.assertEqual(M["corroborated_metadata"]([rev],[m],"2026-11-30",checked,True),{"matchedFixtures":1,"recoveredFields":2})
        for change in (dict(competition="Other"),dict(gender=None),dict(discipline=None),dict(a="Alpha Club U21"),dict(b="Béta"),dict(periodScores=[["25"]*3,["20","20","19"]])):
            self.assertEqual(M["corroborated_metadata"]([row(**(base|change))],[m],"2026-11-30",checked,True),{"matchedFixtures":0,"recoveredFields":0})
        self.assertEqual(M["corroborated_metadata"]([row(**base),row(**(base|dict(id="m2",a="Álpha-Club")) )],[m],"2026-11-30",checked,True),{"matchedFixtures":0,"recoveredFields":0})
        self.assertNotEqual(M["team_spelling_key"]("Alpha U21"),M["team_spelling_key"]("Alpha"))
        self.assertNotEqual(M["team_spelling_key"]("ทีม ก"),M["team_spelling_key"]("ทีม ก้"))


    def test_source_identity_reviews_cover_missing_scope_and_team_alias(self):
        from copy import deepcopy
        r=row(gender=None,discipline=None)
        m=match(competition={**COMP,"name":"Alternate League"})
        checked="2026-11-30T14:00:00Z"
        before=deepcopy(r)
        reviews=M["source_review_candidates"]([r],[m],"2026-11-30",checked)
        self.assertEqual(len(reviews),1)
        self.assertEqual(reviews[0]["reasons"],["league_name_difference","local_gender_missing","local_discipline_missing"])
        self.assertEqual(reviews[0]["providerMatchId"],"mt_a")
        self.assertEqual(reviews[0]["status"],"review_required")
        self.assertEqual(r,before)
        self.assertEqual(M["bind"]([r],[m],M["RESULT_STATUSES"]),{})
        one=match(team_b={"id":"tm_b","name":"Beta Club"})
        reviews=M["source_review_candidates"]([row()],[one],"2026-11-30",checked)
        self.assertEqual(len(reviews),1)
        self.assertEqual(reviews[0]["reasons"],["team_name_difference"])
        self.assertEqual(reviews[0]["providerTeamIds"],["tm_a","tm_b"])
        self.assertEqual(M["source_review_candidates"]([row()],[match()],"2026-11-30",checked),[])

    def test_source_identity_reviews_require_unique_bidirectional_anchor(self):
        checked="2026-11-30T14:00:00Z"
        m=match(team_b={"id":"tm_b","name":"Beta Club"})
        for local,remote in (([row(),row(id="other",b="Gamma")],[m]),([row()],[m,match(id="mt_c",team_b={"id":"tm_c","name":"Gamma"})]),([row()],[m,dict(m,id={})]),([row(gender="men")],[m]),([row(discipline="beach")],[m]),([row(sourceConflicts=["x"])],[m]),([row(status="cancelled")],[m]),([row(competition="Other")],[m]),([row(start="2026-11-30T12:01:00Z")],[m]),([row()],[dict(m,gender="men")]),([row()],[dict(m,discipline="beach")])):
            self.assertEqual(M["source_review_candidates"](local,remote,"2026-11-30",checked),[])


    def test_unmatched_fixture_reviews_keep_only_individual_unresolved_identities(self):
        from copy import deepcopy
        m=match(id="mt_c",team_a={"id":"tm_c","name":"Gamma"},team_b={"id":"tm_d","name":"Delta"},status="scheduled")
        checked="2026-11-30T11:00:00Z"
        before=deepcopy(m)
        reviews=M["unmatched_fixture_reviews"]([row()],[m],"2026-11-30",checked)
        self.assertEqual(len(reviews),1)
        self.assertEqual(reviews[0]["providerMatchId"],"mt_c")
        self.assertEqual(reviews[0]["status"],"unmatched_review_required")
        self.assertEqual(reviews[0]["source"],"https://api.volleyballapi.com/v1/matches/mt_c")
        self.assertNotIn("score",reviews[0])
        self.assertNotIn("prices",reviews[0])
        self.assertEqual(m,before)
        for local,remote in (([row(a="Gamma",b="Delta")],[m]),([row(a="Gámma",b="Delta",competition="Other")],[m]),([row(a="Gamma")],[m]),([row()],[m,m]),([row()],[m,dict(m,id="mt_d")]),([row()],[dict(m,discipline="beach")]),([row()],[dict(m,status="unknown")]),([row()],[dict(m,competition={**COMP,"gender":"men"})]),([row()],[dict(m,team_a={"id":"tm_c","name":"<bad>"})])):
            self.assertEqual(M["unmatched_fixture_reviews"](local,remote,"2026-11-30",checked),[])

    def test_unmatched_fixture_reviews_retention_across_pages(self):
        from datetime import datetime,timezone,timedelta
        now=datetime(2026,11,30,14,tzinfo=timezone.utc)
        m=match(id="mt_c",team_a={"id":"tm_c","name":"Gamma"},team_b={"id":"tm_d","name":"Delta"},status="scheduled")
        n=match(id="mt_e",team_a={"id":"tm_e","name":"Epsilon"},team_b={"id":"tm_f","name":"Zeta"},status="scheduled")
        old=M["unmatched_fixture_reviews"]([],[m],"2026-11-30",(now-timedelta(hours=1)).isoformat())
        new=M["unmatched_fixture_reviews"]([],[n],"2026-11-30",now.isoformat())
        self.assertEqual(M["retain_unmatched_fixture_reviews"](old,new,[n],now),new+old)
        self.assertEqual(M["retain_unmatched_fixture_reviews"](old,[],[m],now),[])
        self.assertEqual(M["retain_unmatched_fixture_reviews"](old,[],[],now+timedelta(hours=48)),[])
        updated=M["unmatched_fixture_reviews"]([],[dict(m,status="finished")],"2026-11-30",now.isoformat())
        self.assertEqual(M["retain_unmatched_fixture_reviews"](old,updated,[m],now),updated)
        many=[dict(old[0],providerMatchId=f"mt_{i}") for i in range(350)]
        self.assertEqual(len(M["retain_unmatched_fixture_reviews"](many,[],[],now)),300)


    def test_official_fixture_metadata_requires_exact_review_and_preserves_identity(self):
        checked="2026-11-30T11:00:00Z"
        r=row(gender=None,discipline=None)
        m=match(competition={**COMP,"name":"Alternate League"})
        reviews=M["source_review_candidates"]([r],[m],"2026-11-30",checked)
        self.assertEqual(len(reviews),1)
        c={**reviews[0],"scope":"fixture_only","discipline":"indoor","officialSource":"https://www.portailfvwb.be/games/123","verifiedDate":"2026-11-30"}
        result=M["official_fixture_metadata"]([r],reviews,[c],checked)
        self.assertEqual(result,{"confirmedFixtures":1,"recoveredFields":2})
        self.assertEqual(r["gender"],"women")
        self.assertEqual(r["discipline"],"teams")
        self.assertEqual(r["competition"],"Example League")
        self.assertEqual(r["fieldEvidence"]["gender"]["officialCorroboration"],c["officialSource"])
        self.assertEqual(M["official_fixture_metadata"]([r],reviews,[c],checked)["recoveredFields"],0)
        self.assertEqual(M["bind"]([r],[m],M["RESULT_STATUSES"]),{})

    def test_official_fixture_metadata_rejects_changed_or_ambiguous_scope(self):
        checked="2026-11-30T11:00:00Z"
        r=row(gender=None,discipline=None)
        m=match(competition={**COMP,"name":"Alternate League"})
        reviews=M["source_review_candidates"]([r],[m],"2026-11-30",checked)
        c={**reviews[0],"scope":"fixture_only","discipline":"indoor","officialSource":"https://www.portailfvwb.be/games/123","verifiedDate":"2026-11-30"}
        for changes in (dict(start="2026-11-30T12:01:00Z"),dict(gender="men"),dict(discipline="beach"),dict(status="cancelled"),dict(sourceConflicts=["x"]),dict(competition="Other"),dict(a="Other")):
            self.assertEqual(M["official_fixture_metadata"]([row(**(dict(gender=None,discipline=None)|changes))],reviews,[c],checked)["confirmedFixtures"],0)
        for altered in (dict(officialSource="https://example.org/fixture"),dict(providerMatchId="mt_other"),dict(verifiedDate="2026-11-20"),dict(scope="league_alias")):
            self.assertEqual(M["official_fixture_metadata"]([r],reviews,[{**c,**altered}],checked)["confirmedFixtures"],0)
        self.assertEqual(M["official_fixture_metadata"]([r],reviews,[c,c],checked)["confirmedFixtures"],0)
        self.assertEqual(M["official_fixture_metadata"]([r],[],[c],checked)["confirmedFixtures"],0)
        self.assertEqual(M["official_fixture_metadata"]([r,row(id="other")],reviews,[c],checked)["confirmedFixtures"],0)
        self.assertEqual(M["official_fixture_metadata"]([r],reviews,[c],"2026-12-03T11:00:00Z")["confirmedFixtures"],0)


    def test_official_fixture_live_links_revalidate_exact_source_observation(self):
        checked="2026-11-30T11:00:00Z"
        r=row(gender=None,discipline=None)
        m=match(competition={**COMP,"name":"Alternate League"},status="scheduled")
        reviews=M["source_review_candidates"]([r],[m],"2026-11-30",checked)
        c={**reviews[0],"scope":"fixture_only","discipline":"indoor","officialSource":"https://www.portailfvwb.be/games/123","verifiedDate":"2026-11-30"}
        approved=[]
        M["official_fixture_metadata"]([r],reviews,[c],checked,approved=approved)
        expected={"m":("cp_a",COMP["season"],"women",("tm_a","tm_b"),"mt_a")}
        links=M["official_fixture_links"]([r],[m],approved)
        self.assertEqual(links,{r["id"]:next(iter(expected.values()))})
        self.assertEqual(M["bind"]([r],[m],M["RESULT_STATUSES"]),{})
        for changed in (dict(m,id="mt_b"),dict(m,start_utc="2026-11-30T12:01:00Z"),dict(m,gender="men"),dict(m,status="cancelled"),dict(m,team_b={"id":"tm_other","name":"Beta"}),dict(m,competition={**m["competition"],"id":"cp_b"}),dict(m,competition={**m["competition"],"name":"Changed League"})):
            self.assertEqual(M["official_fixture_links"]([r],[changed],approved),{})
        self.assertEqual(M["official_fixture_links"]([r],[m,dict(m,id="mt_b")],approved),{})
        self.assertEqual(M["official_fixture_links"]([r],[m],[]),{})
        self.assertEqual(M["merge_fixture_links"]({},links),links)
        self.assertEqual(M["merge_fixture_links"](links,links),links)
        self.assertEqual(M["merge_fixture_links"]({"other":links[r["id"]]},links),{})
        self.assertEqual(M["merge_fixture_links"]({r["id"]:("cp_b",COMP["season"],"women",("tm_a","tm_b"),"mt_b")},links),{})

    def test_official_fixture_live_links_recover_final_sets_with_reversed_sides(self):
        checked="2026-11-30T14:00:00Z"
        r=row(a="Beta",b="Alpha",gender=None,discipline=None,status="scheduled",score=[None,None],winner=None,periodScores=[[],[]])
        m=match(competition={**COMP,"name":"Alternate League"},status="finished",sets_complete=True,score={"a":3,"b":0},winner="a",sets=[{"set":i,"a":25,"b":20} for i in range(1,4)])
        reviews=M["source_review_candidates"]([r],[m],"2026-11-30",checked)
        c={**reviews[0],"scope":"fixture_only","discipline":"indoor","officialSource":"https://www.portailfvwb.be/games/123","verifiedDate":"2026-11-30"}
        approved=[]
        M["official_fixture_metadata"]([r],reviews,[c],checked,approved=approved)
        links=M["official_fixture_links"]([r],[m],approved)
        self.assertEqual(links[r["id"]][3],("tm_b","tm_a"))
        self.assertEqual(M["fill_results"]({"matches":[r]},[m],checked,links),1)
        self.assertEqual(r["score"],["0","3"])
        self.assertEqual(r["winner"],2)
        self.assertEqual(r["periodScores"],[["20"]*3,["25"]*3])
        self.assertEqual(r["competition"],"Example League")

    def test_confirmed_standing_page_target_preserves_snapshot_and_quota_choice(self):
        from copy import deepcopy
        checked="2026-11-30T11:00:00Z"
        day="2026-11-30"
        r=row(gender=None,discipline=None)
        m=match(competition={**COMP,"name":"Alternate League"},status="scheduled")
        review=M["source_review_candidates"]([r],[m],day,checked)[0]
        c={**review,"scope":"fixture_only","discipline":"indoor","officialSource":"https://www.portailfvwb.be/games/123","verifiedDate":day}
        before=deepcopy(r)
        choose=M["official_standing_page_targets"]
        self.assertEqual(M["unmatched_next_page"]([r],[m],{"next_page":2},1,49),2)
        self.assertEqual(choose([r],[m],day,checked,[],[c]),{"m":("cp_a",2026,"women",("tm_a","tm_b"),"mt_a")})
        self.assertEqual(r,before)
        full={"rank":1,"points":6,"wins":2,"losses":0}
        self.assertEqual(choose([dict(r,standings=[full,full])],[m],day,checked,[],[c]),{})
        self.assertEqual(choose([dict(r,status="completed")],[m],day,checked,[],[c]),{})
        self.assertEqual(choose([r],[m,dict(m,id="mt_b")],day,checked,[],[c]),{})
        self.assertEqual(choose([r],[dict(m,competition={**m["competition"],"season":None})],day,checked,[],[c]),{})
        self.assertEqual(choose([r],[m],day,checked,[],[]),{})
        self.assertEqual(choose([r],[m],day,checked,[],[dict(c,verifiedDate="2026-11-20")]),{})

    def test_new_official_fixture_sources_are_exact_hosts(self):
        checked="2026-11-30T11:00:00Z"
        m=match(competition={**COMP,"name":"Alternate League"},status="scheduled")
        urls=("https://www.cvf.cz/extraliga/extraliga-muzi/vysledky?gameId=923823",
              "https://primevolleyballleague.com/schedule",
              "https://cvf.cz.evil.example/game",
              "https://primevolleyballleague.com.evil.example/schedule",
              "http://www.cvf.cz/game")
        for index,url in enumerate(urls):
            r=row(gender=None,discipline=None)
            reviews=M["source_review_candidates"]([r],[m],"2026-11-30",checked)
            c={**reviews[0],"scope":"fixture_only","discipline":"indoor","officialSource":url,"verifiedDate":"2026-11-30"}
            result=M["official_fixture_metadata"]([r],reviews,[c],checked)
            self.assertEqual(result["confirmedFixtures"],int(index<2))
            self.assertEqual(result["recoveredFields"],2 if index<2 else 0)
            self.assertEqual(r["competition"],"Example League")

    def test_cev_review_diagnostics_do_not_bind_or_mutate(self):
        from copy import deepcopy
        checked="2026-11-30T11:00:00Z"
        r=row(a="Alpha Club",b="Beta Club",provider="Betapilive")
        m=match(status="scheduled")
        candidate={"id":"m","teams":[r["a"],r["b"]],"competition":r["competition"],
                   "provider":"Betapilive","startUtc":r["start"],"gender":"women"}
        c={"providerMatchId":"mt_a","officialMatchId":"123","providerTeams":["Alpha","Beta"],
           "providerTeamIds":["tm_a","tm_b"],"providerCompetitionId":"cp_a",
           "providerCompetition":"Example League","officialTeams":["Official Alpha","Official Beta"],
           "officialSource":"https://www-old.cev.eu/Competition-Area/MatchStatistics.aspx?ID=123",
           "gender":"women","discipline":"indoor","status":"existing_fixture_mapping_review",
           "startUtc":r["start"],"startBangkok":"2026-11-30T19:00:00+07:00",
           "venueLocalStart":"2026-11-30T13:00:00+01:00","providerCheckedAt":checked,
           "verifiedDate":"2026-11-30","localCandidates":[candidate]}
        doc={"schemaVersion":1,"records":[c]}
        before=deepcopy((r,m,doc))
        check=M["cev_review_diagnostics"]
        self.assertEqual(check([r],[m],doc,checked)["currentUniqueReview"],1)
        self.assertEqual((r,m,doc),before)
        self.assertEqual(M["bind"]([r],[m]),{})
        self.assertEqual(check([r],[],doc,checked)["notObserved"],1)
        self.assertEqual(check([r],[m,m],doc,checked)["providerChangedOrAmbiguous"],1)
        self.assertEqual(check([r],[dict(m,status="cancelled")],doc,checked)["providerChangedOrAmbiguous"],1)
        self.assertEqual(check([r],[dict(m,team_a={"id":"tm_other","name":"Alpha"})],doc,checked)["providerChangedOrAmbiguous"],1)
        self.assertEqual(check([dict(r,a="Changed")],[m],doc,checked)["localChangedOrMissing"],1)
        self.assertEqual(check([r],[m],doc,"2026-12-03T11:00:00Z")["expiredReview"],1)
        self.assertEqual(check([r],[m],dict(doc,records=[dict(c,officialSource="https://example.org/123")]),checked)["invalidReview"],1)
        self.assertEqual(check([r],[m],dict(doc,records=[c,c]),checked)["invalidReview"],2)
        duplicate=dict(r,id="other")
        self.assertEqual(check([r,duplicate],[m],doc,checked)["localDuplicateReview"],1)
        other=dict(candidate,id="other")
        conflict=dict(c,status="multiple_local_rows_duplicate_review_required",localCandidates=[candidate,other])
        self.assertEqual(check([r,duplicate],[m],dict(doc,records=[conflict]),checked)["localDuplicateReview"],1)
        self.assertEqual(check([r],[m],dict(doc,records=[conflict]),checked)["localChangedOrMissing"],1)

if __name__=="__main__":unittest.main()
