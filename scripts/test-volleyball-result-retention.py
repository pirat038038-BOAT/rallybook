import runpy
import unittest
from pathlib import Path

M=runpy.run_path(str(Path(__file__).with_name("volleyball-result-retention.py")))

def row(**kw):
    return dict(dict(id="v1",start="2026-11-30T12:00:00Z",aId="a",bId="b",a="Alpha",b="Beta",status="completed",score=["3","0"],winner=1,periodScores=[[],[]]),**kw)

def prior():
    return row(periodScores=[["25"]*3,["20"]*3],volleyballResultRecovery={"provider":"VolleyballAPI","source":"https://api.volleyballapi.com/v1/matches/mt_a","checkedAt":"2026-11-30T14:00:00Z"})

class RetentionTests(unittest.TestCase):
    def test_fill_partial(self):
        r=row(periodScores=[["25"],["20",None]])
        self.assertTrue(M["retain"](r,prior()))
        self.assertEqual(r["periodScores"],prior()["periodScores"])
        self.assertEqual(r["volleyballResultRecovery"],prior()["volleyballResultRecovery"])
    def test_reject_conflicting_score(self):
        for r in (row(periodScores=[["25"],["19"]]),row(score=["3","1"]),row(sourceConflicts=["disputed"])):
            self.assertFalse(M["retain"](r,prior()))
    def test_reject_changed_identity(self):
        for change in (dict(aId="c"),dict(start="2026-11-30T13:00:00Z"),dict(id="v2"),dict(status="live")):
            self.assertFalse(M["retain"](row(**change),prior()))
    def test_reject_invalid_prior(self):
        for parts in ([["25"],["20"]],[["25"]*3,["24"]*3],[["25","25","30"],["20","20","25"]]):
            p=prior();p["periodScores"]=parts
            self.assertFalse(M["retain"](row(),p))
    def test_keep_complete_new_result_and_original_proof(self):
        p=prior()
        r=row(periodScores=[[25]*3,[20]*3],checkedAt="2026-11-30T15:00:00Z")
        self.assertFalse(M["retain"](r,p))
        self.assertEqual(r["periodScores"],[[25]*3,[20]*3])
        self.assertEqual(r["volleyballResultRecovery"],p["volleyballResultRecovery"])
        self.assertIsNot(r["volleyballResultRecovery"],p["volleyballResultRecovery"])
        later=row(checkedAt="2026-11-30T16:00:00Z")
        self.assertTrue(M["retain"](later,r))
        self.assertEqual(later["periodScores"],r["periodScores"])
        self.assertEqual(later["volleyballResultRecovery"]["checkedAt"],"2026-11-30T14:00:00Z")

    def test_future_or_conflicting_recovery_proof_is_not_carried(self):
        from copy import deepcopy
        p=prior()
        for r in (row(checkedAt="2026-11-30T13:59:00Z"),
                  row(checkedAt="invalid"),
                  row(volleyballResultRecovery={"provider":"Other"}),
                  row(periodScores=[[25]*3,[21]*3]),
                  row(periodScores=[[25]*3,[20]*3],volleyballResultRecovery={"provider":"Other"})):
            before=deepcopy(r)
            self.assertFalse(M["retain"](r,p))
            self.assertEqual(r,before)
    def test_native_set_fallback_requires_valid_sequence_and_source(self):
        from copy import deepcopy
        base=dict(provider="Scores24",source="https://example.invalid/match/v1",competition="League")
        p=row(**base,checkedAt="2026-11-30T14:00:00Z",periodScores=[[25]*3,[20]*3])
        r=row(**base,checkedAt="2026-11-30T15:00:00Z")
        self.assertTrue(M["retain_native_sets"](r,p))
        self.assertEqual(r["periodScores"],p["periodScores"])
        self.assertIsNot(r["periodScores"],p["periodScores"])
        self.assertEqual(r["volleyballNativeSetRetention"]["checkedAt"],p["checkedAt"])
        next_row=row(**base,checkedAt="2026-11-30T16:00:00Z")
        self.assertTrue(M["retain_native_sets"](next_row,r))
        self.assertEqual(next_row["volleyballNativeSetRetention"],r["volleyballNativeSetRetention"])
        for change in (dict(provider="Other"),dict(source="https://example.invalid/other"),
                       dict(competition="Other"),dict(sourceConflicts=["disputed"]),
                       dict(checkedAt="2026-11-30T13:00:00Z"),dict(winner=2),
                       dict(periodScores=[[24],[]])):
            bad=row(**(base|dict(checkedAt="2026-11-30T15:00:00Z")|change))
            snapshot=deepcopy(bad)
            self.assertFalse(M["retain_native_sets"](bad,p))
            self.assertEqual(bad,snapshot)
        for change in (dict(periodScores=[[25]*3,[24]*3]),
                       dict(periodScores=[[10]*3,[2]*3]),
                       dict(sourceConflicts=["disputed"]),
                       dict(volleyballResultRecovery={"provider":"VolleyballAPI"}),
                       dict(volleyballNativeSetRetention={"provider":"Other"})):
            bad=dict(p,**change)
            fresh=row(**base,checkedAt="2026-11-30T15:00:00Z")
            self.assertFalse(M["retain_native_sets"](fresh,bad))
            self.assertEqual(fresh["periodScores"],[[],[]])

    def test_native_partial_recovery_preserves_agreeing_values_and_proof(self):
        from copy import deepcopy
        base=dict(provider="Scores24",source="https://example.invalid/match/v1",competition="League")
        p=row(**base,checkedAt="2026-11-30T14:00:00Z",periodScores=[[25]*3,[20]*3])
        for partial in ([[25],[]], [["25",None,25],[20,"",20]], [[],[20,20]]):
            r=row(**base,checkedAt="2026-11-30T15:00:00Z",periodScores=partial)
            self.assertTrue(M["retain_native_sets"](r,p))
            self.assertEqual(r["periodScores"],p["periodScores"])
        for invalid in ([[25,24],[20]], [[25]*4,[20]], [True,[]], False, [[True],[20]]):
            r=row(**base,checkedAt="2026-11-30T15:00:00Z",periodScores=invalid)
            before=deepcopy(r)
            self.assertFalse(M["retain_native_sets"](r,p))
            self.assertEqual(r,before)
        recovered=row(**base,checkedAt="2026-11-30T15:00:00Z")
        self.assertTrue(M["retain_native_sets"](recovered,p))
        complete=row(**base,checkedAt="2026-11-30T16:00:00Z",periodScores=[["25"]*3,["20"]*3])
        self.assertFalse(M["retain_native_sets"](complete,recovered))
        self.assertEqual(complete["periodScores"],[["25"]*3,["20"]*3])
        self.assertEqual(complete["volleyballNativeSetRetention"]["checkedAt"],p["checkedAt"])
        later=row(**base,checkedAt="2026-11-30T17:00:00Z",periodScores=[[25,None],[20]])
        self.assertTrue(M["retain_native_sets"](later,complete))
        self.assertEqual(later["volleyballNativeSetRetention"],complete["volleyballNativeSetRetention"])

    def test_native_set_fallback_alternate_format_and_deciding_set(self):
        base=dict(provider="Scores24",source="https://example.invalid/match/v1",competition="League",score=[2,1])
        p=row(**base,checkedAt="2026-11-30T14:00:00Z",periodScores=[[25,20,15],[20,25,13]])
        r=row(**base,checkedAt="2026-11-30T15:00:00Z")
        self.assertTrue(M["retain_native_sets"](r,p))
        for parts in ([[25,25,13],[20,20,15]],[[25,20,25],[20,25,20]]):
            fresh=row(**base,checkedAt="2026-11-30T15:00:00Z")
            self.assertFalse(M["retain_native_sets"](fresh,dict(p,periodScores=parts)))

    def test_missing_provenance(self):
        p=prior();del p["volleyballResultRecovery"]
        self.assertFalse(M["retain"](row(),p))

    def test_invalid_evidence_time_and_source(self):
        for patch in (dict(checkedAt="bad"),dict(checkedAt="2026-11-30T14:00:00"),dict(checkedAt="2026-11-30T11:00:00Z"),dict(source="https://api.volleyballapi.com/v1/matches/"),dict(source="https://api.volleyballapi.com/v1/matches/mt_a?key=bad")):
            p=prior();p["volleyballResultRecovery"].update(patch)
            self.assertFalse(M["retain"](row(),p))
        self.assertFalse(M["retain"](row(winner=True),prior()))


    def test_retain_verified_metadata(self):
        proof={"provider":"VolleyballAPI","source":"https://api.volleyballapi.com/v1/matches/mt_a","checkedAt":"2026-11-30T10:00:00Z"}
        p=row(competition="League",gender="women",discipline="teams",round="Final",pool="A",fieldEvidence={k:dict(proof) for k in ("gender","discipline","round","pool")})
        r=row(competition="League",gender="unknown",discipline=None,round="-",pool="",checkedAt="2026-11-30T14:00:00Z")
        self.assertEqual(M["retain_metadata"](r,p),4)
        self.assertEqual((r["gender"],r["discipline"],r["round"],r["pool"]),("women","teams","Final","A"))
        self.assertEqual(r["fieldEvidence"],p["fieldEvidence"])
        self.assertIsNot(r["fieldEvidence"]["round"],p["fieldEvidence"]["round"])
        self.assertEqual(M["retain_metadata"](r,p),0)

    def test_metadata_retention_rejects_conflicts_and_bad_proofs(self):
        proof={"provider":"VolleyballAPI","source":"https://api.volleyballapi.com/v1/matches/mt_a","checkedAt":"2026-11-30T10:00:00Z"}
        p=row(competition="League",gender="women",discipline="teams",round="Final",fieldEvidence={"round":proof})
        base=dict(competition="League",gender="women",discipline="teams",checkedAt="2026-11-30T14:00:00Z")
        for bad in (dict(gender="men"),dict(competition="Other"),dict(sourceConflicts=["disputed"]),dict(status="cancelled"),dict(round="Semifinal"),dict(fieldEvidence={"round":{"provider":"current"}})):
            self.assertEqual(M["retain_metadata"](row(**(base|bad)),p),0)
        for bad in (dict(checkedAt="2026-11-30T15:00:00Z"),dict(source="https://api.volleyballapi.com/v1/matches/mt_a?key=bad"),dict(checkedAt="invalid")):
            invalid={**p,"fieldEvidence":{"round":proof|bad}}
            self.assertEqual(M["retain_metadata"](row(**base),invalid),0)


class CevFinalTests(unittest.TestCase):
    def test_official_regulation_scores_and_identity(self):
        import json
        from copy import deepcopy
        manifest=json.loads((Path(__file__).resolve().parents[1]/'data/volleyball-cev-official-rounds-20261202.json').read_text())
        fixture=manifest['fixtures'][0]
        b=fixture['rows'][0]
        day='2026-12-03'
        now=M['instant'](fixture['final']['checkedAt'])
        original={**b,'date':day,'start':fixture['startUtc'],'status':'scheduled','score':[None,None],'periodScores':[[],[]]}
        apply=M['apply_cev_finals']
        r=deepcopy(original)
        self.assertEqual(apply([r],manifest,day,now)['completedRows'],1)
        self.assertEqual((r['score'],r['winner'],len(r['periodScores'][0]),r['cevResult']['goldenSet']),([2,3],2,5,[15,11]))
        self.assertEqual(apply([r],manifest,day,now)['setsFilled'],0)
        for change in ({'aId':'other'},{'periodScores':[[22],[]]},{'score':[3,1]},{'winner':1},{'status':'postponed'},{'sourceConflicts':['score']},{'date':'2026-12-02'}):
            bad=deepcopy({**original,**change});snapshot=deepcopy(bad)
            self.assertEqual(apply([bad],manifest,day,now)['matchedRows'],0)
            self.assertEqual(bad,snapshot)
        self.assertEqual(apply([original,deepcopy(original)],manifest,day,now)['matchedRows'],0)
        self.assertEqual(apply([original],manifest,day,M['instant'](original['start']))['matchedRows'],0)
        invalid=deepcopy(manifest)
        invalid['fixtures'][0]['final']['periodScores'][0].append(15)
        self.assertEqual(apply([original],invalid,day,now)['matchedRows'],0)

    def test_malformed_and_duplicate_official_final_evidence(self):
        import json
        from copy import deepcopy
        manifest=json.loads((Path(__file__).resolve().parents[1]/'data/volleyball-cev-official-rounds-20261202.json').read_text())
        fixture=manifest['fixtures'][0]
        day='2026-12-03'
        now=M['instant'](fixture['final']['checkedAt'])
        row=dict(fixture['rows'][0],date=day,start=fixture['startUtc'],status='scheduled',score=[None,None],periodScores=[[],[]])
        apply=M['apply_cev_finals']
        for change in (dict(rows=42),dict(final=dict(fixture['final'],sourceSha256=42))):
            bad=deepcopy(manifest)
            bad['fixtures'][0].update(change)
            sample=deepcopy(row)
            self.assertEqual(apply([sample],bad,day,now)['matchedRows'],0)
            self.assertEqual(sample,row)
        duplicate=deepcopy(manifest)
        duplicate['fixtures'].append(dict(fixture,rows=[dict(fixture['rows'][0],id='other')]))
        sample=deepcopy(row)
        self.assertEqual(apply([sample],duplicate,day,now)['matchedRows'],0)
        self.assertEqual(sample,row)
        for change in (dict(cevResult={'officialMatchId':'other'}),dict(score=False),dict(score=0)):
            sample=dict(row,**change)
            original=deepcopy(sample)
            self.assertEqual(apply([sample],manifest,day,now)['conflicts'],1)
            self.assertEqual(sample,original)
        sample=deepcopy(row)
        self.assertEqual(apply([None,{'id':[]},sample],manifest,day,now)['matchedRows'],1)
        self.assertEqual(apply([deepcopy(row)],manifest,day,now.replace(tzinfo=None))['matchedRows'],0)

class OfficialMetadataRetentionTests(unittest.TestCase):
    def test_retain_after_review_window_and_reject_mismatch(self):
        import json
        from copy import deepcopy
        root=Path(__file__).resolve().parents[1]
        for name in ("volleyball-cev-official-rounds-20261202.json","volleyball-superlega-official-round8-20261202.json"):
            manifest=json.loads((root/"data"/name).read_text())
            fixture=manifest["fixtures"][0]
            b=fixture["rows"][0]
            cev="cev" in name
            value=fixture["round"] if cev else manifest["round"]
            proof=dict(provider="CEV" if cev else "Lega Pallavolo Serie A",identityBasis="exact_reviewed_provider_fixture",season=manifest["season"])
            if cev:
                proof.update(source=fixture["officialSource"],verifiedDate=manifest["checkedDate"],officialMatchId=fixture["officialMatchId"],officialMatchCode=fixture["officialMatchCode"])
            else:
                proof.update(source=manifest["source"],checkedAt=manifest["checkedAt"],corroboratingSource=manifest["corroboratingSource"],officialMatchNumber=fixture["matchNumber"])
            base=dict(b,start=fixture["startUtc"],status="completed",gender=manifest["gender"],checkedAt="2026-12-06T00:00:00Z")
            prior=dict(base,round=value,fieldEvidence={"round":proof})
            r=deepcopy(base)
            self.assertEqual(M["retain_metadata"](r,prior),1)
            self.assertEqual(r["round"],value)
            self.assertEqual(r["fieldEvidence"]["round"],proof)
            agreeing=dict(base,round=value)
            self.assertEqual(M["retain_metadata"](agreeing,prior),0)
            self.assertEqual(agreeing["fieldEvidence"]["round"],proof)
            for change in (dict(aId="wrong"),dict(competition="Other"),dict(start="2026-12-03T19:00:00Z"),dict(gender="mixed"),dict(sourceConflicts=["disputed"]),dict(round="Final"),dict(status="postponed"),dict(checkedAt="2026-12-01T00:00:00Z")):
                sample=dict(base,**change)
                before=deepcopy(sample)
                self.assertEqual(M["retain_metadata"](sample,prior),0)
                self.assertEqual(sample,before)
            for change in (dict(source="https://example.com"),dict(identityBasis="guessed"),dict(season="2028")):
                bad=dict(prior,fieldEvidence={"round":dict(proof,**change)})
                self.assertEqual(M["retain_metadata"](deepcopy(base),bad),0)
            if not cev:
                p=dict(prior,fieldEvidence={"gender":proof,"round":proof})
                r=dict(base,gender="")
                self.assertEqual(M["retain_metadata"](r,p),2)
                self.assertEqual(r["gender"],"men")

class TvfRetentionTests(unittest.TestCase):
    def test_original_proof_retention(self):
        import json
        from copy import deepcopy
        root=Path(__file__).resolve().parents[1]
        manifest=json.loads((root/"data/volleyball-tvf-official-fixtures-20261205.json").read_text())
        recover=runpy.run_path(str(root/"scripts/sync-volleyball-daily-odds.py"))["recover_tvf_metadata"]
        for fixture in manifest["fixtures"]:
            base=dict(fixture["binding"],date="2026-12-05",status="scheduled",checkedAt="2026-12-05T04:00:00Z",gender="",round="")
            p=deepcopy(base)
            self.assertEqual(recover(dict(sport="volleyball",date=base["date"],matches=[p]),manifest,M["instant"](base["checkedAt"]))["matchedRows"],1)
            r=dict(base,status="completed",checkedAt="2026-12-06T04:00:00Z")
            self.assertEqual(M["retain_metadata"](r,p),2)
            self.assertEqual(r["fieldEvidence"],p["fieldEvidence"])
            self.assertEqual(r["round"],"Regular Season - Round 9")
            agreeing=dict(base,gender="men",round=p["round"])
            self.assertEqual(M["retain_metadata"](agreeing,p),0)
            self.assertEqual(agreeing["fieldEvidence"],p["fieldEvidence"])
            for change in (dict(date="2026-12-06"),dict(country="Other"),dict(aId="wrong"),dict(gender="women"),dict(round="Final"),dict(status="postponed"),dict(checkedAt="2026-12-04T04:00:00Z"),dict(sourceConflicts=["disputed"])):
                bad=dict(base,**change);before=deepcopy(bad)
                self.assertEqual(M["retain_metadata"](bad,p),0)
                self.assertEqual(bad,before)
            for change in (dict(officialRound=10),dict(roundSource="https://example.com"),dict(officialStart="2026-12-05T13:00:00+03:00"),dict(verifiedDate="2026-12-06")):
                bad=deepcopy(p)
                for proof in bad["fieldEvidence"].values():proof.update(change)
                self.assertEqual(M["retain_metadata"](deepcopy(base),bad),0)

class CvfMetadataTests(unittest.TestCase):
    def test_reviewed_exact_bindings_and_retention(self):
        import json
        from copy import deepcopy
        root=Path(__file__).resolve().parents[1]
        manifest=json.loads((root/"data/volleyball-cvf-official-fixtures-20261205.json").read_text())
        now=M["instant"]("2026-12-05T06:00:00Z")
        rows=[dict(f["binding"],start=f["start"],date=manifest["date"],status="completed",checkedAt=now.isoformat(),gender="",round="") for f in manifest["fixtures"]]
        recovered=deepcopy(rows)
        self.assertEqual(M["apply_cvf_metadata"](recovered,manifest["date"],now),dict(matchedRows=7,genderFilled=7,roundFilled=4,conflicts=0))
        self.assertEqual(M["apply_cvf_metadata"](recovered,manifest["date"],now),dict(matchedRows=7,genderFilled=0,roundFilled=0,conflicts=0))
        for base,prior in zip(rows,recovered):
            self.assertEqual(M["retain_metadata"](deepcopy(base),prior),1+bool(prior["round"]))
            for change in (dict(aId="wrong"),dict(country="Other"),dict(competition="Other"),dict(status="postponed"),dict(sourceConflicts=["disputed"]),dict(start="2026-12-05T03:00:00+07:00"),dict(date="2026-12-06"),dict(gender="women")):
                sample=dict(base,**change);before=deepcopy(sample)
                self.assertEqual(M["apply_cvf_metadata"]([sample],manifest["date"],now)["matchedRows"],0)
                self.assertEqual(sample,before)
            forged=deepcopy(prior)
            for proof in forged["fieldEvidence"].values():proof["officialMatchId"]=999
            self.assertEqual(M["retain_metadata"](deepcopy(base),forged),0)
        self.assertEqual(M["apply_cvf_metadata"]([rows[0],deepcopy(rows[0])],manifest["date"],now)["matchedRows"],0)
        self.assertEqual(M["apply_cvf_metadata"](rows,"2026-12-06",now)["matchedRows"],0)
        self.assertEqual(M["apply_cvf_metadata"](rows,manifest["date"],M["instant"]("2026-12-04T10:00:00Z"))["matchedRows"],0)


    def test_corrupt_manifest_duplicate_official_id_and_evidence_conflict(self):
        import json
        from copy import deepcopy
        from unittest.mock import patch
        root=Path(__file__).resolve().parents[1]
        manifest=json.loads((root/"data/volleyball-cvf-official-fixtures-20261205.json").read_text())
        day=manifest["date"]
        now=M["instant"]("2026-12-05T06:00:00Z")
        apply=M["apply_cvf_metadata"]
        rows=[dict(f["binding"],start=f["start"],date=day,status="completed",checkedAt=now.isoformat(),gender="",round="") for f in manifest["fixtures"]]
        for broken in (None,[],dict(manifest,fixtures=[None]),dict(manifest,fixtures=[{"binding":None}]),dict(manifest,fixtures=[{"binding":{"id":[]}}])):
            sample=deepcopy(rows)
            with patch("pathlib.Path.read_text",return_value=json.dumps(broken)):
                self.assertEqual(apply(sample,day,now)["matchedRows"],0)
            self.assertEqual(sample,rows)
        duplicate=deepcopy(manifest)
        duplicate["fixtures"][1]["officialMatchId"]=duplicate["fixtures"][0]["officialMatchId"]
        duplicate["fixtures"][1]["officialSource"]=duplicate["fixtures"][0]["officialSource"]
        sample=deepcopy(rows)
        with patch("pathlib.Path.read_text",return_value=json.dumps(duplicate)):
            self.assertEqual(apply(sample,day,now)["matchedRows"],5)
        self.assertEqual(sample[:2],rows[:2])
        for field in ("gender","round"):
            sample=dict(rows[0],fieldEvidence={field:{"provider":"unrelated"}})
            before=deepcopy(sample)
            self.assertEqual(apply([sample],day,now)["conflicts"],1)
            self.assertEqual(sample,before)
        sample=deepcopy(rows[0])
        self.assertEqual(apply([None,{"id":[]},sample],day,now)["matchedRows"],1)
        self.assertEqual(apply(rows,day,now.replace(tzinfo=None))["matchedRows"],0)

    def test_reviewed_league_gender_retention(self):
        from copy import deepcopy
        recovery=runpy.run_path(str(Path(__file__).with_name("volleyball-all-column-recovery.py")))
        url="https://scores24.live/en/volleyball/m-example"
        ctx={"provider":"Scores24","providerMatchId":"123","leagueSlug":"poland-liga-siatkowki","leagueName":"Liga Siatkowki","tableKey":"Scores24|volleyball|poland-liga-siatkowki","sourceTeamIds":["1","2"],"teamIds":["1","2"],"source":url}
        base=row(id="scores24-volleyball-123",provider="Scores24",source=url,aId="1",bId="2",competition="Liga Siatkowki",country="Poland",countryBasis="league",discipline="teams",gender="",date="2026-12-08",start="2026-12-08T10:00:00Z",checkedAt="2026-12-08T12:00:00Z",sourceContexts=[ctx],time="17:00")
        prior=deepcopy(base)
        self.assertEqual(recovery["recover"]({"date":base["date"],"matches":[prior]},M["instant"](base["checkedAt"])),{"gender":1})
        newer=dict(base,checkedAt="2026-12-08T13:00:00Z")
        r=deepcopy(newer)
        self.assertEqual(M["retain_metadata"](r,prior),1)
        self.assertEqual(r["gender"],"men")
        self.assertEqual(r["fieldEvidence"],prior["fieldEvidence"])
        self.assertEqual(r["fieldEvidence"]["gender"]["checkedAt"],base["checkedAt"])
        self.assertEqual(M["retain_metadata"](r,prior),0)
        agreeing=dict(newer,gender="men")
        self.assertEqual(M["retain_metadata"](agreeing,prior),0)
        self.assertEqual(agreeing["fieldEvidence"],prior["fieldEvidence"])
        for patch in (dict(country="Other"),dict(source="https://example.org"),dict(gender="women"),dict(status="postponed"),dict(sourceContexts=[]),dict(checkedAt="2026-12-08T11:00:00Z"),dict(kickoffConfirmed=False),dict(fieldEvidence={"gender":{"provider":"other"}})):
            sample=dict(newer,**patch);before=deepcopy(sample)
            self.assertEqual(M["retain_metadata"](sample,prior),0,patch)
            self.assertEqual(sample,before)
        forged=deepcopy(prior);forged["fieldEvidence"]["gender"]["reviewedCompetitionSource"]="https://example.org"
        self.assertEqual(M["retain_metadata"](deepcopy(newer),forged),0)

    def test_postponed_pvl_gender_retains_original_evidence_only(self):
        from copy import deepcopy
        recovery=runpy.run_path(str(Path(__file__).with_name("volleyball-all-column-recovery.py")))
        base=row(id="betapilive-volleyball-pvl-test",provider="Betapilive",source="https://stats.betapilive.com/volleyball/match/pvl-test",a="Goa Guardians",b="Telugu Black Hawks",aId="1",bId="2",competition="Indian Championship. Prime league",country="India",countryBasis="league",discipline="teams",gender="",date="2026-12-08",start="2026-12-08T10:00:00Z",checkedAt="2026-12-08T12:00:00Z",status="postponed",timeValid=False,kickoffConfirmed=False,time=None,score=None,winner=None)
        prior=deepcopy(base)
        self.assertEqual(recovery["recover"]({"date":base["date"],"matches":[prior]},M["instant"](base["checkedAt"])),{"gender":1})
        newer=dict(base,checkedAt="2026-12-08T13:00:00Z")
        r=deepcopy(newer)
        self.assertEqual(M["retain_metadata"](r,prior),1)
        self.assertEqual(r["gender"],"men")
        self.assertEqual(r["fieldEvidence"],prior["fieldEvidence"])
        self.assertEqual({k:v for k,v in r.items() if k not in ("gender","fieldEvidence")},{k:v for k,v in newer.items() if k!="gender"})
        self.assertEqual(M["retain_metadata"](r,prior),0)
        agreeing=dict(newer,gender="men")
        self.assertEqual(M["retain_metadata"](agreeing,prior),0)
        self.assertEqual(agreeing["fieldEvidence"],prior["fieldEvidence"])
        for patch in (dict(status="scheduled"),dict(status="cancelled"),dict(aId="3"),dict(b="Mumbai Meteors"),dict(start="2026-12-08T11:00:00Z"),dict(sourceConflicts=["conflict"]),dict(gender="women"),dict(checkedAt="2026-12-08T11:00:00Z"),dict(fieldEvidence={"gender":{"provider":"other"}})):
            sample=dict(newer,**patch);before=deepcopy(sample)
            self.assertEqual(M["retain_metadata"](sample,prior),0,patch)
            self.assertEqual(sample,before)
        forged=deepcopy(prior)
        forged["fieldEvidence"]["gender"]["identityBasis"]="confirmed_kickoff"
        self.assertEqual(M["retain_metadata"](deepcopy(newer),forged),0)

    def test_cev_dec9_gender_round_retention(self):
        import json
        from copy import deepcopy
        recovery=runpy.run_path(str(Path(__file__).with_name("volleyball-all-column-recovery.py")))
        manifest=json.loads((Path(__file__).resolve().parents[1]/"data/volleyball-cev-men-20261209-review.json").read_text())
        for f in manifest["fixtures"]:
            if not f.get("reviewedBinding"):continue
            base={**f["reviewedBinding"],"date":"2026-12-09","start":f["startUtc"],"status":"completed","checkedAt":"2026-12-09T03:00:00Z","gender":"","round":None}
            prior=deepcopy(base)
            doc={"sport":"volleyball","date":base["date"],"matches":[prior]}
            self.assertEqual(recovery["recover_cev_dec9"](doc,M["instant"](base["checkedAt"])),{"gender":1,"round":1})
            fresh=dict(base,checkedAt="2026-12-09T04:00:00Z")
            r=deepcopy(fresh)
            self.assertEqual(M["retain_metadata"](r,prior),2)
            self.assertEqual(r["gender"],"men")
            self.assertEqual(r["round"],f["round"])
            self.assertEqual(r["fieldEvidence"],prior["fieldEvidence"])
            self.assertEqual({k:v for k,v in r.items() if k not in ("gender","round","fieldEvidence")},{k:v for k,v in fresh.items() if k not in ("gender","round")})
            self.assertEqual(M["retain_metadata"](r,prior),0)
            agreeing=dict(fresh,gender="men",round=f["round"])
            self.assertEqual(M["retain_metadata"](agreeing,prior),0)
            self.assertEqual(agreeing["fieldEvidence"],prior["fieldEvidence"])
            for patch in (dict(aId="wrong"),dict(source="https://example.org"),dict(status="postponed"),dict(gender="women"),dict(round="Other"),dict(sourceConflicts=["conflict"]),dict(timeValid=False),dict(checkedAt="2026-12-08T12:00:00Z")):
                sample=dict(fresh,**patch);before=deepcopy(sample)
                self.assertEqual(M["retain_metadata"](sample,prior),0,patch)
                self.assertEqual(sample,before)
            forged=deepcopy(prior)
            for proof in forged["fieldEvidence"].values():proof["officialMatchId"]="999"
            self.assertEqual(M["retain_metadata"](deepcopy(fresh),forged),0)

class Dec10ReviewedRetentionTests(unittest.TestCase):
    def test_national_and_domestic_metadata_survives_refresh(self):
        from copy import deepcopy
        from datetime import datetime
        from zoneinfo import ZoneInfo
        recovery=runpy.run_path(str(Path(__file__).with_name("volleyball-all-column-recovery.py")))
        cases=[]
        for native,(a,b,aid,bid,slug,country,competition,zone,clock,round_name,code) in recovery["NATIONAL_DEC10"].items():
            cases.append((native,a,b,aid,bid,slug,country,competition,zone,"2026-12-10T"+clock+":00",round_name,"recover_national_dec10"))
        for native,(a,b,aid,bid,slug,country,competition,zone,start,round_name,provider,source,corroboration,code) in recovery["DOMESTIC_DEC10"].items():
            cases.append((native,a,b,aid,bid,slug,country,competition,zone,start,round_name,"recover_domestic_dec10"))
        for native,a,b,aid,bid,slug,country,competition,zone,start,round_name,route in cases:
            with self.subTest(native=native):
                base=dict(id="betapilive-volleyball-"+native,a=a,b=b,aId=aid,bId=bid,source="https://stats.betapilive.com/volleyball/match/"+slug+"-"+native,provider="Betapilive",competition=competition,country=country,date="2026-12-10",discipline="teams",start=datetime.fromisoformat(start).replace(tzinfo=ZoneInfo(zone)).isoformat(),checkedAt="2026-12-10T06:21:00Z",status="scheduled",gender="",round="")
                prior=deepcopy(base)
                expected={"gender":1}
                if round_name:expected["round"]=1
                self.assertEqual(recovery[route]({"sport":"volleyball","date":base["date"],"matches":[prior]},M["instant"](base["checkedAt"])),expected)
                fresh=dict(base,checkedAt="2026-12-10T08:00:00Z")
                actual=deepcopy(fresh)
                self.assertEqual(M["retain_metadata"](actual,prior),sum(expected.values()))
                self.assertEqual(actual["fieldEvidence"],prior["fieldEvidence"])
                self.assertEqual(M["retain_metadata"](actual,prior),0)
                agreeing=dict(fresh,gender="men",round=round_name or "")
                self.assertEqual(M["retain_metadata"](agreeing,prior),0)
                self.assertEqual(agreeing["fieldEvidence"],prior["fieldEvidence"])
                for patch in (dict(aId="wrong"),dict(source="https://example.org"),dict(status="postponed"),dict(gender="women"),dict(sourceConflicts=["conflict"]),dict(timeValid=False),dict(checkedAt="2026-12-10T05:00:00Z")):
                    sample=dict(fresh,**patch);before=deepcopy(sample)
                    self.assertEqual(M["retain_metadata"](sample,prior),0,patch)
                    self.assertEqual(sample,before)
                forged=deepcopy(prior)
                for proof in forged["fieldEvidence"].values():proof["source"]="https://example.org"
                self.assertEqual(M["retain_metadata"](deepcopy(fresh),forged),0)

class BrazilRoundRetentionTests(unittest.TestCase):
    def test_cbv_round_recovery_and_retention(self):
        from copy import deepcopy
        recovery=runpy.run_path(str(Path(__file__).with_name("volleyball-all-column-recovery.py")))
        base=dict(id="betapilive-volleyball-6afe1774cdd963bcfc2b1281",a="Paulistano Barueri (Women)",b="Fluminense (Women)",aId="5bace831b3cf6d8f7f939cf0",bId="5bace831b3cf6d8f7f939cee",source="https://stats.betapilive.com/volleyball/match/paulistano-barueri-women-fluminense-women-6afe1774cdd963bcfc2b1281",provider="Betapilive",competition="Brazil. SuperLiga. Women",country="Brazil",date="2026-12-10",discipline="teams",gender="women",round="",start="2026-12-10T07:00:00+07:00",checkedAt="2026-12-10T06:30:00Z",status="completed",score=[0,3],winner=2,periodScores=[[],[]])
        now=M["instant"]("2026-12-10T08:00:00Z")
        prior=deepcopy(base)
        doc=dict(sport="volleyball",date=base["date"],matches=[prior])
        self.assertEqual(recovery["recover_brazil_dec10_round"](doc,now),{"round":1})
        self.assertEqual(prior["round"],"Round 9")
        self.assertEqual(prior["periodScores"],[[],[]])
        self.assertEqual(prior["score"],[0,3])
        self.assertEqual(recovery["recover_brazil_dec10_round"](doc,now),{})
        fresh=dict(base,checkedAt="2026-12-10T07:00:00Z")
        r=deepcopy(fresh)
        self.assertEqual(M["retain_metadata"](r,prior),1)
        self.assertEqual(r["fieldEvidence"],prior["fieldEvidence"])
        self.assertEqual(r["round"],"Round 9")
        self.assertEqual(M["retain_metadata"](r,prior),0)
        for patch in (dict(aId="wrong"),dict(gender="men"),dict(start="2026-12-10T07:30:00+07:00"),dict(sourceConflicts=["disputed"]),dict(round="Round 10"),dict(status="postponed"),dict(fieldEvidence={"round":{"provider":"other"}})):
            r=dict(fresh,**patch);before=deepcopy(r)
            self.assertEqual(recovery["recover_brazil_dec10_round"](dict(doc,matches=[r]),now),{})
            self.assertEqual(r,before)
            self.assertEqual(M["retain_metadata"](r,prior),0)
            self.assertEqual(r,before)
        forged=deepcopy(prior)
        forged["fieldEvidence"]["round"]["officialMatchCode"]="54"
        self.assertEqual(M["retain_metadata"](deepcopy(fresh),forged),0)

class LebanonPostponedRetentionTests(unittest.TestCase):
    def test_gender_only_survives_refresh(self):
        from copy import deepcopy
        recovery=runpy.run_path(str(Path(__file__).with_name("volleyball-all-column-recovery.py")))
        for native,(a,b,aid,bid,slug,clock,fixture_slug) in recovery["LEBANON_DEC10_POSTPONED"].items():
            with self.subTest(native=native):
                base=dict(id="betapilive-volleyball-"+native,a=a,b=b,aId=aid,bId=bid,source="https://stats.betapilive.com/volleyball/match/"+slug+"-"+native,provider="Betapilive",country="Lebanon",competition="Lebanon. 1st Division",discipline="teams",date="2026-12-10",status="postponed",start="2026-12-09T"+clock+":00Z",checkedAt="2026-12-09T09:56:00Z",timeValid=False,kickoffConfirmed=False,gender="",round="",score=[None,None])
                prior=deepcopy(base)
                self.assertTrue(recovery["recover_postponed_lebanon_gender"](prior,base["date"],M["instant"](base["checkedAt"])))
                fresh=dict(base,checkedAt="2026-12-10T08:00:00Z")
                row=deepcopy(fresh)
                self.assertEqual(M["retain_metadata"](row,prior),1)
                self.assertEqual(row["gender"],"men")
                self.assertEqual(row["fieldEvidence"],prior["fieldEvidence"])
                self.assertEqual({k:v for k,v in row.items() if k not in ("gender","fieldEvidence")},{k:v for k,v in fresh.items() if k!="gender"})
                self.assertEqual(M["retain_metadata"](row,prior),0)
                agreeing=dict(fresh,gender="men")
                self.assertEqual(M["retain_metadata"](agreeing,prior),0)
                self.assertEqual(agreeing["fieldEvidence"],prior["fieldEvidence"])
                for patch in (dict(aId="wrong"),dict(status="scheduled"),dict(status="completed"),dict(country="Other"),dict(source="https://example.org"),dict(gender="women"),dict(sourceConflicts=["conflict"]),dict(checkedAt="2026-12-08T00:00:00Z"),dict(fieldEvidence={"gender":{"provider":"Other"}})):
                    r=dict(fresh,**patch);before=deepcopy(r)
                    self.assertEqual(M["retain_metadata"](r,prior),0,patch)
                    self.assertEqual(r,before)
                forged=deepcopy(prior)
                forged["fieldEvidence"]["gender"]["fixtureSource"]="https://example.org"
                self.assertEqual(M["retain_metadata"](deepcopy(fresh),forged),0)
                # No unrelated previous round may be copied even when a
                # second proof looks like one of the accepted providers.
                extra=deepcopy(prior)
                extra["round"]="Final"
                extra["fieldEvidence"]["round"]={"provider":"VolleyballAPI","source":"https://api.volleyballapi.com/v1/matches/mt_test","checkedAt":prior["checkedAt"]}
                r=deepcopy(fresh)
                self.assertEqual(M["retain_metadata"](r,extra),1)
                self.assertEqual(r["round"],"")
                self.assertNotIn("round",r["fieldEvidence"])

if __name__=="__main__":
    unittest.main()
