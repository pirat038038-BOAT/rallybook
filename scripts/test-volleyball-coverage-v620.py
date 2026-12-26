"""Synthetic evidence and coverage regression tests; no network."""
import unittest
import runpy
from pathlib import Path
from datetime import datetime, timezone
from volleyball_daily_recovery_v411 import historical_gender_index,fill_gender,retain_fixture_metadata,retained_native_rank_pair,recover_rank_pair,native_previous_scores24,previous_table,recover_points_pair,recover_win_loss_pair,valid_win_loss
from volleyball_coverage_target_v412 import build

NOW=datetime(2026,12,14,5,tzinfo=timezone.utc)
def row(mid,start,day,a,aid,b,bid,gender=None):
    return {"id":mid,"provider":"Example","country":"Italy","competition":"Example League",
        "discipline":"teams","a":a,"aId":aid,"b":b,"bId":bid,"gender":gender,
        "start":start,"date":day,"source":"https://example.invalid/fixtures",
        "checkedAt":"2026-12-14T04:00:00+00:00","status":"scheduled"}
def history(mid,a,aid,b,bid,gender="men"):
    r=row(mid,"2026-12-10T10:00:00+00:00","2026-12-10",a,aid,b,bid,gender)
    r.update(status="completed",score=[3,1],winner=1,checkedAt="2026-12-10T12:00:00+00:00")
    return r

class CoverageTest(unittest.TestCase):
    def test_history_two_teams_and_conflicts(self):
        target=row("target","2026-12-14T10:00:00+00:00","2026-12-14","A","1","B","2")
        a=history("a","A","1","C","3")
        b=history("b","D","4","B","2")
        index=historical_gender_index([target],[a,b],NOW)
        result=dict(target)
        self.assertTrue(fill_gender(result,index,NOW))
        self.assertEqual(result["gender"],"men")
        self.assertEqual(result["fieldEvidence"]["gender"]["basis"],"retained_exact_two_native_team_identities")
        for invalid in ({**b,"gender":"women"},{**b,"score":[2,0]},{**b,"fieldEvidence":{"gender":{ "basis":"derived"}}},{**b,"checkedAt":"2026-12-15T00:00:00+00:00"}):
            self.assertFalse(fill_gender(dict(target),historical_gender_index([target],[a,invalid],NOW),NOW))

    def test_retained_round_and_metadata(self):
        target=row("target","2026-12-14T10:00:00+00:00","2026-12-14","A","1","B","2","men")
        target["fieldEvidence"]=None
        prior={**target,"round":"Round 8","season":"2026/27","pool":"A","venue":"Hall 1",
               "checkedAt":"2026-12-13T10:00:00+00:00"}
        actual=dict(target)
        self.assertEqual(set(retain_fixture_metadata(actual,[prior],NOW)),{"round","season","pool","venue"})
        self.assertEqual(actual["round"],"Round 8")
        self.assertEqual(actual["fieldEvidence"]["round"]["basis"],"retained_exact_native_fixture_metadata")
        self.assertEqual(retain_fixture_metadata(actual,[prior],NOW),[])
        for invalid in ({**prior,"id":"other"},{**prior,"aId":"9"},{**prior,"gender":"women"},
            {**prior,"start":"2026-12-14T11:00:00+00:00"},{**prior,"source":"https://other.invalid/fixtures"},
            {**prior,"checkedAt":"2026-12-15T00:00:00+00:00"},{**prior,"sourceConflicts":["x"]}):
            self.assertEqual(retain_fixture_metadata(dict(target),[invalid],NOW),[])
        self.assertEqual(retain_fixture_metadata(dict(target),[prior,{**prior,"round":"Round 9"}],NOW),[])
        self.assertEqual(retain_fixture_metadata({**target,"season":"2025/26"},[prior],NOW),[])
        derived={**prior,"fieldEvidence":{"round":{"basis":"derived"}}}
        recovered=dict(target)
        self.assertNotIn("round",retain_fixture_metadata(recovered,[derived],NOW))
        self.assertNotIn("round",recovered)
        existing={**target,"round":"Round 8"}
        self.assertNotIn("round",retain_fixture_metadata(existing,[prior],NOW))

    def test_rank_recovery_exact_pair_and_snapshot(self):
        target=row("target","2026-12-14T10:00:00+00:00","2026-12-14","A","1","B","2","men")
        target.update(provider="Scores24",source="https://scores24.live/en/volleyball/m-example",season="2026/27")
        target["sourceContexts"]=[dict(provider="Scores24",leagueSlug="example",leagueName="Example League",
            teamIds=["1","2"],tableKey="Scores24|volleyball|example")]
        def standing(tid,rank):
            return dict(teamId=tid,rank=rank,provider="Scores24",source="https://scores24.live/en/volleyball/l-example/standings",
                scope="Regular Season",season="2026/27",gender="men",basis="latest_verified_table",
                checkedAt="2026-12-14T03:00:00+00:00",volleyballStanding=True)
        a,b=standing("1",2),standing("2",4)
        prior={**target,"standings":[a,b]}
        pair=retained_native_rank_pair(target,[prior],NOW)
        self.assertIsNotNone(pair)
        actual=dict(target)
        self.assertEqual(recover_rank_pair(actual,pair,NOW),2)
        self.assertEqual([x["rank"] for x in actual["standings"]],[2,4])
        self.assertEqual(recover_rank_pair(actual,pair,NOW),0)
        self.assertNotIn("points",actual["standings"][0])
        partial={**target,"standings":[{**a,"rank":None,"points":10},None]}
        self.assertEqual(recover_rank_pair(partial,pair,NOW),2)
        self.assertEqual(partial["standings"][0]["points"],10)
        for conflict in ({**a,"rank":3},{**a,"season":"2025/26"},{**a,"checkedAt":"2026-12-14T02:00:00+00:00"}):
            existing={**target,"standings":[conflict,None]}
            self.assertEqual(recover_rank_pair(existing,pair,NOW),0)
            self.assertIsNone(existing["standings"][1])
        for invalid in ({**prior,"aId":"9"},{**prior,"gender":"women"},
            {**prior,"start":"2026-12-14T11:00:00+00:00"},
            {**prior,"standings":[{**a,"checkedAt":"2026-12-14T11:00:00+00:00"},{**b,"checkedAt":"2026-12-14T11:00:00+00:00"}]},
            {**prior,"standings":[a,{**b,"scope":"Other group"}]},
            {**prior,"standings":[{**a,"rank":0},b]}):
            self.assertIsNone(retained_native_rank_pair(target,[invalid],NOW))
        self.assertIsNone(retained_native_rank_pair(target,[prior,{**prior,"standings":[{**a,"rank":3},b]}],NOW))

    def test_native_league_points_and_snapshot_conflicts(self):
        target=row("scores24-volleyball-123","2026-12-14T10:00:00+00:00","2026-12-14","A","1","B","2","men")
        target.update(provider="Scores24",season="2026/27",source="https://scores24.live/en/volleyball/m-example")
        target["sourceContexts"]=[dict(provider="Scores24",leagueSlug="example",leagueName="Example League",
            teamIds=["1","2"],tableKey="Scores24|volleyball|example")]
        def standing(tid,points):
            return dict(teamId=tid,points=points,unit="points",provider="Scores24",
                source="https://scores24.live/en/volleyball/l-example/standings",scope="Regular Season",season="2026/27",
                gender="men",basis="latest_verified_table",checkedAt="2026-12-14T03:00:00+00:00",
                volleyballStanding=True,views={"overall":{"points":points}})
        a,b=standing("1",0),standing("2",18)
        prior={**target,"standings":[a,b]}
        pair=retained_native_rank_pair(target,[prior],NOW,metric="points")
        self.assertIsNotNone(pair)
        actual=dict(target)
        self.assertEqual(recover_points_pair(actual,pair,NOW),2)
        self.assertEqual([v["points"] for v in actual["standings"]],[0,18])
        self.assertNotIn("rank",actual["standings"][0])
        self.assertEqual(recover_points_pair(actual,pair,NOW),0)
        partial={**target,"standings":[{**a,"points":None,"rank":2,"views":{"overall":{"points":None}}},None]}
        self.assertEqual(recover_points_pair(partial,pair,NOW),2)
        self.assertEqual(partial["standings"][0]["rank"],2)
        self.assertEqual(partial["standings"][0]["views"]["overall"]["points"],0)
        for conflict in ({**a,"points":1},{**a,"unit":"sets"},{**a,"checkedAt":"2026-12-14T02:00:00+00:00"},
                         {**a,"views":{"overall":{"points":2}}}):
            existing={**target,"standings":[conflict,None]}
            self.assertEqual(recover_points_pair(existing,pair,NOW),0)
            self.assertIsNone(existing["standings"][1])
        for invalid in ({**a,"points":True},{**a,"points":-1},{**a,"points":0.5},
                        {**a,"unit":"season_record"},{**a,"views":{"overall":{"points":2}}},
                        {**a,"scope":"Pool B"},{**a,"checkedAt":"2026-12-14T11:00:00+00:00"}):
            self.assertIsNone(retained_native_rank_pair(target,[{**prior,"standings":[invalid,b]}],NOW,metric="points"))
        self.assertIsNone(retained_native_rank_pair(target,[prior,{**prior,"standings":[a,{**b,"points":19,
            "views":{"overall":{"points":19}}}]}],NOW,metric="points"))

    def test_native_win_loss_recovery_and_invalid_counts(self):
        target=row("scores24-volleyball-123","2026-12-14T10:00:00+00:00","2026-12-14","A","1","B","2","men")
        target.update(provider="Scores24",season="2026/27",source="https://scores24.live/en/volleyball/m-example")
        target["sourceContexts"]=[dict(provider="Scores24",leagueSlug="example",leagueName="Example League",
            teamIds=["1","2"],tableKey="Scores24|volleyball|example")]
        def standing(tid,w,l):
            return dict(teamId=tid,wins=w,losses=l,provider="Scores24",
                source="https://scores24.live/en/volleyball/l-example/standings",scope="Regular Season",season="2026/27",
                gender="men",basis="latest_verified_table",checkedAt="2026-12-14T03:00:00+00:00",
                volleyballStanding=True,views={"overall":{"wins":w,"losses":l,"played":w+l,"draws":0}})
        a,b=standing("1",0,4),standing("2",6,0)
        prior={**target,"standings":[a,b]}
        pair=retained_native_rank_pair(target,[prior],NOW,metric="record")
        self.assertIsNotNone(pair)
        actual=dict(target)
        self.assertEqual(recover_win_loss_pair(actual,pair,NOW),4)
        self.assertEqual([(s["wins"],s["losses"]) for s in actual["standings"]],[(0,4),(6,0)])
        self.assertEqual(recover_win_loss_pair(actual,pair,NOW),0)
        self.assertNotIn("points",actual["standings"][0])
        partial={**target,"standings":[{**a,"losses":None,"rank":2,"views":{"overall":{"wins":0,"played":4}}},None]}
        self.assertEqual(recover_win_loss_pair(partial,pair,NOW),3)
        self.assertEqual(partial["standings"][0]["rank"],2)
        self.assertEqual(partial["standings"][0]["views"]["overall"]["losses"],4)
        for invalid in ({**a,"wins":True},{**a,"losses":-1},{**a,"wins":0.5},
                        {**a,"played":3},{**a,"draws":1},{**a,"views":{"overall":{"wins":1}}},
                        {**a,"views":{"overall":{"played":5}}}):
            self.assertFalse(valid_win_loss(invalid))
            self.assertIsNone(retained_native_rank_pair(target,[{**prior,"standings":[invalid,b]}],NOW,metric="record"))
        for conflict in ({**a,"losses":3},{**a,"checkedAt":"2026-12-14T02:00:00+00:00"},
                         {**a,"scope":"Other group"},{**a,"views":{"overall":{"played":5}}}):
            existing={**target,"standings":[conflict,None]}
            self.assertEqual(recover_win_loss_pair(existing,pair,NOW),0)
            self.assertIsNone(existing["standings"][1])
        self.assertIsNone(retained_native_rank_pair(target,[prior,{**prior,"standings":[a,standing("2",7,0)]}],NOW,metric="record"))

    def test_espn_native_win_loss(self):
        feed="volleyball/mens-college-volleyball";key="ESPN|"+feed+"|2026"
        target=row("espn-volleyball-123","2026-12-14T10:00:00+00:00","2026-12-14","A","1","B","2","men")
        target.update(provider="ESPN",competition="NCAA Men's Volleyball",sourceContexts=[dict(provider="ESPN",
            feed=feed,seasonYear=2026,teamIds=["1","2"],leagueName="NCAA Men's Volleyball",tableKey=key)])
        pair=[dict(provider="ESPN",teamId=tid,gender="men",league=target["competition"],season="2026",seasonYear=2026,
            source="https://site.api.espn.com/apis/v2/sports/"+feed+"/standings?season=2026",scope="League",
            checkedAt="2026-12-14T03:00:00+00:00",wins=w,losses=l,basis="retained_pre_kickoff_native_table")
            for tid,w,l in (("1",3,1),("2",1,3))]
        self.assertEqual(recover_win_loss_pair(target,pair,NOW),4)
        self.assertEqual(target["standings"][1]["losses"],3)

    def test_native_previous_season_exact_cache(self):
        target=row("scores24-volleyball-123","2026-12-14T10:00:00+00:00","2026-12-14","A","1","B","2","men")
        target.update(provider="Scores24",season="2026/27",source="https://scores24.live/en/volleyball/m-example")
        key="Scores24|volleyball|example"
        source="https://scores24.live/en/volleyball/l-example/standings"
        target["sourceContexts"]=[dict(provider="Scores24",leagueSlug="example",leagueName="Example League",teamIds=["1","2"],tableKey=key)]
        target["standings"]=[dict(provider="Scores24",teamId=tid,source=source,season="2026/27",scope="Regular Season",
            gender="men",rank=rank,basis="latest_verified_table",checkedAt="2026-12-14T03:00:00+00:00") for tid,rank in (("1",2),("2",4))]
        table=dict(source=source+"?season=2025%2F26",season="2025/26",currentSeason="2026/27",fixtureYears=["2026","2027"],
            checkedAt="2026-12-13T03:00:00+00:00",teams={"1":[[3,"Regular Season"]],"2":[[8,"Regular Season"]]})
        result=native_previous_scores24(target,{key:table},NOW)
        self.assertEqual([v["rank"] for v in result],[3,8])
        self.assertEqual(target["standings"][0]["rank"],2)
        self.assertEqual(result[0]["basis"],"verified_native_previous_season")
        form=runpy.run_path(str(Path(__file__).with_name("team-match-form.py")))
        self.assertEqual([v["rank"] for v in form["previous_ranks"](target,{key:table})],[3,8])
        for invalid in ({**table,"season":"2024/25"},{**table,"currentSeason":"2025/26"},
                        {**table,"source":source+"?season=2026%2F27"},
                        {**table,"checkedAt":"2026-12-14T11:00:00+00:00"},
                        {**table,"fixtureYears":["2025","2026"]}):
            self.assertEqual(native_previous_scores24(target,{key:invalid},NOW),[None,None])
        ambiguous={**table,"teams":{"1":[[3,"Regular Season"],[4,"Pool A"]],"2":[[8,"Other Pool"]]}}
        self.assertEqual(native_previous_scores24(target,{key:ambiguous},NOW),[None,None])
        self.assertEqual(native_previous_scores24({**target,"provider":"Betapilive"},{key:table},NOW),[None,None])

    def test_espn_previous_date_only_end(self):
        feed="volleyball/mens-college-volleyball";key="ESPN|"+feed+"|2026"
        target=row("espn-volleyball-123","2026-12-14T10:00:00+00:00","2026-12-14","A","1","B","2","men")
        target.update(provider="ESPN",competition="NCAA Men's Volleyball",sourceContexts=[dict(provider="ESPN",feed=feed,
            seasonYear=2026,teamIds=["1","2"],leagueName="NCAA Men's Volleyball",tableKey=key)])
        current=[dict(tableKey=key,scope="League"),dict(tableKey=key,scope="League")]
        table=dict(season="2025",end="2025-12-31",checkedAt="2026-12-13T03:00:00+00:00",currentSeason=False,
            source="https://site.api.espn.com/apis/v2/sports/"+feed+"/standings?season=2025",teams={"1":[[3,"League"]],"2":[[5,"League"]]})
        self.assertEqual([r["rank"] for r in previous_table(target,current,{key:table},NOW)],[3,5])
        self.assertIsNone(previous_table(target,current,{key:{**table,"end":"2026-12-13"}},NOW))

    def test_target_worklist_and_freshness(self):
        source={"generatedAt":"2026-12-14T04:30:00+00:00","dates":{"2026-12-14":{
            "matches":10,"columns":{"round":{"applicable":10,"available":2,"sourceRoutes":["example"]},"score":{"applicable":0,"available":0}},
            "byPrimaryProvider":{"Example":{"columns":{"round":{"applicable":10,"available":2}}}},
            "byCompetition":[{"provider":"Example","country":"Italy","competition":"League","gender":"men","matches":10,"missingByColumn":{"round":8}}]}}}
        day=build(source,NOW)["days"]["2026-12-14"]
        self.assertEqual(day["additionalFieldsTo90"],7)
        self.assertEqual(day["worklist"]["providers"][0]["additionalFieldsTo90"],7)
        self.assertEqual(day["worklist"]["competitions"][0]["missingPriorityFields"],8)
        self.assertTrue(day["reportFresh"])
        source["generatedAt"]="2026-12-13T00:00:00+00:00"
        stale=build(source,NOW)["days"]["2026-12-14"]
        self.assertEqual(stale["state"],"stale_report")
        self.assertFalse(stale["reportFresh"])

    def test_priority_daily_candidate_only_and_denominators(self):
        from volleyball_priority_daily_v628 import build_priority,load_registry
        registry=load_registry()
        self.assertEqual(len(registry["targets"]),33)
        group=dict(provider="Scores24",country="Italy",competition="SuperLega",gender="men",matches=10,
            columns={"rankA":{"available":2,"missing":8,"notApplicable":0},
                     "score":{"available":0,"missing":0,"notApplicable":10}})
        wrong={**group,"gender":"unknown"}
        lower={**group,"competition":"Serie A2"}
        second={**group,"provider":"Other"}
        source={"byCompetition":[group,wrong,lower,second]}
        r=build_priority(source,registry)
        self.assertEqual(r["countries"],16)
        self.assertEqual(r["candidateLeaguesObserved"],1)
        self.assertEqual(r["candidateStoredProviderRows"],20)
        self.assertEqual(r["unresolvedStoredProviderRows"],20)
        italy=next(t for t in r["leagues"] if t["key"]=="VB_ITA_M_01")
        self.assertEqual(italy["additionalFieldsTo90"],14)
        self.assertIsNone(italy["verifiedLeagueCoveragePct"])
        self.assertIsNone(italy["providerScopes"][0]["columns"]["score"]["coveragePct"])
        self.assertEqual(italy["providerScopes"][0]["columns"]["rankA"]["coveragePct"],20)
        legacy={k:v for k,v in group.items() if k!="columns"}
        old=build_priority({"byCompetition":[legacy]},registry)
        self.assertIsNone(next(t for t in old["leagues"] if t["key"]=="VB_ITA_M_01")["additionalFieldsTo90"])
        self.assertEqual(build_priority({},registry)["candidateLeaguesObserved"],0)
        with self.assertRaises(ValueError):
            build_priority({"byCompetition":[{**group,"matches":9}]},registry)
        duplicate={**registry,"targets":registry["targets"]+[{**registry["targets"][18],"key":"ambiguous"}]}
        ambiguous=build_priority({"byCompetition":[group]},duplicate)
        self.assertEqual(ambiguous["candidateLeaguesObserved"],0)

    def test_all_competition_scopes_cannot_hide_behind_global_average(self):
        from volleyball_coverage_target_v412 import competition_scope_targets
        def group(name, a, m, na=0):
            return dict(provider="Example", country="Italy", competition=name, gender="men",
                        matches=a+m+na, columns={"rankA":dict(available=a,missing=m,notApplicable=na)})
        big, small = group("Big", 90, 0), group("Small", 0, 10)
        source = {"matches":100,"byCompetition":[big,small]}
        columns = {"rankA":{"available":90,"applicable":100,"sourceRoutes":["official table"]}}
        r = competition_scope_targets(source,columns)
        self.assertEqual(r["state"],"below_target")
        self.assertEqual(r["scopeCount"],2)
        self.assertEqual(r["belowTargetScopes"],1)
        self.assertEqual(r["additionalFieldsTo90"],9)
        self.assertEqual(r["scopes"][0]["competition"],"Small")
        self.assertEqual(r["scopes"][0]["columns"][0]["sourceRoutes"],["official table"])
        self.assertEqual(r["scopes"][1]["state"],"target_met")

    def test_competition_scope_na_and_reconciliation(self):
        from volleyball_coverage_target_v412 import competition_scope_targets
        g = dict(provider="Example",country="Italy",competition="League",gender="women",matches=3,
                 columns={"score":{"available":0,"missing":0,"notApplicable":3},
                          "rankA":{"available":2,"missing":1,"notApplicable":0}})
        cols = {"score":{"available":0,"applicable":0},"rankA":{"available":2,"applicable":3}}
        source = {"matches":3,"byCompetition":[g]}
        r = competition_scope_targets(source,cols)
        self.assertEqual(r["additionalFieldsTo90"],1)
        score = next(c for c in r["scopes"][0]["columns"] if c["column"]=="score")
        self.assertIsNone(score["coveragePct"])
        self.assertEqual(score["state"],"not_applicable")
        for bad in ({**source,"matches":4},{**source,"byCompetition":[g,g]},
                    {**source,"byCompetition":[{**g,"columns":{}}]},
                    {**source,"byCompetition":[{**g,"columns":{**g["columns"],"rankA":{"available":True,"missing":1,"notApplicable":1}}}]}):
            self.assertEqual(competition_scope_targets(bad,cols)["state"],"unmeasured")
        self.assertEqual(competition_scope_targets(source,{**cols,"rankA":{"available":1,"applicable":3}})["reason"],"scope_totals_do_not_reconcile")

if __name__=="__main__":unittest.main()
