"""Retain verified final set scores and their provenance across fixture refreshes."""
import re
from datetime import datetime
from copy import deepcopy

def count(v):
    if type(v) is int and v>=0:return v
    if isinstance(v,str) and re.fullmatch(r"[0-9]{1,3}",v):return int(v)
    return None

def pair(row):
    s=row.get("score")
    if not isinstance(s,list) or len(s)!=2:return None
    a,b=map(count,s)
    if a is None or b is None or max(a,b)!=3 or min(a,b)>=3:return None
    if type(row.get("winner")) is not int or row["winner"]!=(1 if a>b else 2):return None
    return a,b

def full_sets(row):
    score=pair(row)
    parts=row.get("periodScores")
    if not score or not isinstance(parts,list) or len(parts)!=2:return False
    if not all(isinstance(p,list) and len(p)==sum(score) for p in parts):return False
    wins=[0,0]
    for i,(x,y) in enumerate(zip(*parts),1):
        x,y=count(x),count(y)
        if x is None or y is None or max(wins)>=3:return False
        target=15 if i==5 else 25
        if max(x,y)<target or abs(x-y)<2 or (max(x,y)>target and abs(x-y)!=2):return False
        wins[int(y>x)]+=1
    return tuple(wins)==score

def instant(v):
    try:
        t=datetime.fromisoformat(v.replace("Z","+00:00"))
        return t if t.tzinfo else None
    except (ValueError,TypeError,AttributeError):return None

def valid_proof(proof,start):
    if not isinstance(proof,dict) or proof.get("provider")!="VolleyballAPI":return False
    source=proof.get("source")
    if not isinstance(source,str) or not re.fullmatch(r"https://api\.volleyballapi\.com/v1/matches/mt_[A-Za-z0-9]+",source):return False
    checked=instant(proof.get("checkedAt"));kickoff=instant(start)
    return checked is not None and kickoff is not None and checked>=kickoff

def retain(row,prior):
    # Same canonical fixture, same ordered teams and kickoff, same final result.
    if any(not row.get(k) or row.get(k)!=prior.get(k) for k in ("id","start","aId","bId","a","b")):return False
    if row.get("status")!="completed" or prior.get("status")!="completed":return False
    if row.get("sourceConflicts") or prior.get("sourceConflicts"):return False
    if not pair(row) or pair(row)!=pair(prior) or not full_sets(prior):return False
    proof=prior.get("volleyballResultRecovery")
    if not valid_proof(proof,row.get("start")):return False
    # Never carry evidence from a future observation or overwrite an existing
    # independent recovery record, including an explicitly disputed one.
    if "checkedAt" in row:
        checked=instant(row.get("checkedAt"))
        if checked is None or instant(proof["checkedAt"])>checked:return False
    current=row.get("volleyballResultRecovery")
    if current is not None and current!=proof:return False
    parts=row.get("periodScores") or [[],[]]
    old=prior["periodScores"]
    if not isinstance(parts,list) or len(parts)!=2:return False
    for i,side in enumerate(parts):
        if not isinstance(side,list) or len(side)>len(old[i]):return False
        for j,v in enumerate(side):
            if v not in (None,"") and count(v)!=count(old[i][j]):return False
    if full_sets(row):
        # Scores already agree numerically. Keep the original corroboration
        # available for later refreshes without rewriting scores or reporting
        # a newly filled set sequence.
        if current is None:row["volleyballResultRecovery"]=deepcopy(proof)
        return False
    row["periodScores"]=deepcopy(old)
    row["volleyballResultRecovery"]=deepcopy(proof)
    # Evidence timestamp belongs to the original observation, not this refresh.
    return True


def retain_native_sets(row,prior):
    """Keep a same-source, complete regulation sequence when a refresh omits it."""
    fields=("id","start","aId","bId","a","b","provider","source","competition")
    if any(not row.get(k) or row.get(k)!=prior.get(k) for k in fields):return False
    if any(r.get("status")!="completed" or r.get("sourceConflicts")
           or r.get("volleyballResultRecovery") or r.get("cevResult") for r in (row,prior)):return False
    start=instant(row["start"]);checked=instant(row.get("checkedAt"));observed=instant(prior.get("checkedAt"))
    if not start or not checked or not observed or not start<=observed<=checked:return False
    def final_score(r):
        score=r.get("score")
        if not isinstance(score,list) or len(score)!=2:return None
        a,b=map(count,score)
        if a is None or b is None or max(a,b) not in (2,3) or a==b:return None
        if type(r.get("winner")) is not int or r["winner"]!=(1 if a>b else 2):return None
        return a,b
    score=final_score(row)
    if not score or score!=final_score(prior):return False
    target=max(score)
    parts=prior.get("periodScores")
    if not isinstance(parts,list) or len(parts)!=2 or not all(isinstance(p,list) and len(p)==sum(score) for p in parts):return False
    wins=[0,0]
    for i,(x,y) in enumerate(zip(*parts),1):
        x,y=count(x),count(y)
        threshold=15 if i==2*target-1 else 25
        if x is None or y is None or max(wins)>=target or max(x,y)<threshold or abs(x-y)<2 or (max(x,y)>threshold and abs(x-y)!=2):return False
        wins[int(y>x)]+=1
    if tuple(wins)!=score:return False
    current=row.get("periodScores")
    if current is None or current==[]:current=[[],[]]
    if not isinstance(current,list) or len(current)!=2:return False
    for side,known in zip(current,parts):
        if not isinstance(side,list) or len(side)>len(known):return False
        if any(v not in (None,"") and count(v)!=count(k) for v,k in zip(side,known)):return False
    complete=all(len(side)==len(known) and all(count(v) is not None for v in side)
                 for side,known in zip(current,parts))
    proof=prior.get("volleyballNativeSetRetention")
    if proof is not None:
        if not isinstance(proof,dict) or proof.get("provider")!=row["provider"] or proof.get("source")!=row["source"]:return False
        original=instant(proof.get("checkedAt"))
        if not original or not start<=original<=observed:return False
    else:
        proof={"provider":prior["provider"],"source":prior["source"],"checkedAt":prior["checkedAt"]}
    if row.get("volleyballNativeSetRetention") not in (None,proof):return False
    if complete:
        # Keep current representation and original observation for a later gap.
        if prior.get("volleyballNativeSetRetention") is not None:
            row["volleyballNativeSetRetention"]=deepcopy(proof)
        return False
    row["periodScores"]=deepcopy(parts)
    row["volleyballNativeSetRetention"]=deepcopy(proof)
    return True


def official_metadata_proof(row,field,value,proof,checked):
    """Revalidate the original public fixture binding; never refresh its timestamp."""
    import json
    from pathlib import Path
    from zoneinfo import ZoneInfo
    provider=proof.get("provider")
    reviewed_routes={
        "exact_reviewed_cev_dec9_provider_fixture":"recover_cev_dec9",
        "exact_reviewed_israel_round10_provider_fixture":"recover_israel_round10",
        "exact_reviewed_cev_dec10_cl_provider_fixture":"recover_cev_dec10_cl",
        "exact_reviewed_cev_dec10_cup_provider_fixture":"recover_cev_dec10_cup",
        "exact_reviewed_cev_dec10_challenge_provider_fixture":"recover_cev_dec10_challenge",
        "exact_reviewed_cvl_dec10_provider_fixture":"recover_national_dec10",
        "exact_reviewed_finland_cup_dec10_provider_fixture":"recover_national_dec10",
        "exact_reviewed_domestic_dec10_provider_fixture":"recover_domestic_dec10",
        "exact_reviewed_brazil_dec10_round_provider_fixture":"recover_brazil_dec10_round",
    }
    route=reviewed_routes.get(proof.get("identityBasis"))
    if route:
        if field not in ("gender","round"):return False
        # Recreate the exact evidence in an isolated copy of the current
        # fixture. Keep other live fields, including conflicting metadata.
        # Never extend a reviewed binding to a different provider or date.
        import runpy
        candidate=deepcopy(row)
        if candidate.get(field) not in (None,"","-","—","unknown","n/a","tbd","none","null","undefined","ไม่ระบุ","ยังไม่ยืนยัน","ไม่มีข้อมูล",value):return False
        candidate[field]=""
        candidate.pop("fieldEvidence",None)
        recover=runpy.run_path(str(Path(__file__).with_name("volleyball-all-column-recovery.py")))[route]
        recover({"sport":"volleyball","date":row.get("date"),"matches":[candidate]},checked)
        return candidate.get(field)==value and candidate.get("fieldEvidence",{}).get(field)==proof
    if proof.get("identityBasis")!="exact_reviewed_provider_fixture":return False
    if provider=="Czech Volleyball Federation" and field in ("gender","round"):
        candidate=deepcopy(row)
        candidate["gender"]="";candidate["round"]=""
        candidate.pop("fieldEvidence",None)
        result=apply_cvf_metadata([candidate],row.get("date"),checked)
        return (result["matchedRows"]==1 and candidate.get(field)==value
                and candidate.get("fieldEvidence",{}).get(field)==proof
                and row.get("gender") in ("men",None,"","unknown","-"))
    if provider=="Turkish Volleyball Federation" and field in ("gender","round"):
        # Reuse the committed exact-binding validator, with only a temporary row.
        import runpy
        try:
            manifest=json.loads((Path(__file__).resolve().parents[1]/"data/volleyball-tvf-official-fixtures-20261205.json").read_text())
        except (OSError,ValueError):return False
        candidate=deepcopy(row)
        candidate["gender"]="";candidate["round"]=""
        candidate.pop("fieldEvidence",None)
        candidate["date"]=row.get("date")
        recover=runpy.run_path(str(Path(__file__).with_name("sync-volleyball-daily-odds.py")))["recover_tvf_metadata"]
        result=recover({"sport":"volleyball","date":candidate["date"],"matches":[candidate]},manifest,checked)
        return (result["matchedRows"]==1 and candidate.get(field)==value
                and candidate.get("fieldEvidence",{}).get(field)==proof
                and row.get("gender") in ("men",None,"","unknown","-"))
    if provider=="CEV" and field=="round":
        filename="volleyball-cev-official-rounds-20261202.json"
    elif provider=="Lega Pallavolo Serie A" and field in ("gender","round"):
        filename="volleyball-superlega-official-round8-20261202.json"
    else:return False
    try:manifest=json.loads((Path(__file__).resolve().parents[1]/"data"/filename).read_text())
    except (OSError,ValueError):return False
    if manifest.get("sport")!="volleyball":return False
    matches=[]
    for fixture in manifest.get("fixtures",[]):
        for binding in fixture.get("rows",[]):
            if binding.get("id")==row.get("id"):matches.append((fixture,binding))
    if len(matches)!=1:return False
    fixture,binding=matches[0]
    fields=("id","provider","a","b","aId","bId","competition","discipline")
    if any(not binding.get(k) or binding[k]!=row.get(k) for k in fields):return False
    start=instant(fixture.get("startUtc"))
    if start is None or start!=instant(row.get("start")):return False
    if provider=="CEV":
        fid=fixture.get("officialMatchId")
        return (manifest.get("season")=="2027" and row.get("gender")=="women"
                and binding.get("gender")=="women" and value==fixture.get("round")
                and isinstance(fid,str) and fid.isdigit()
                and proof.get("officialMatchId")==fid
                and proof.get("officialMatchCode")==fixture.get("officialMatchCode")
                and proof.get("season")=="2027"
                and proof.get("source")==fixture.get("officialSource")=="https://www-old.cev.eu/Competition-Area/MatchStatistics.aspx?ID="+fid
                and proof.get("verifiedDate")==manifest.get("checkedDate")=="2026-12-02"
                and checked.astimezone(ZoneInfo("Asia/Bangkok")).date().isoformat()>=proof["verifiedDate"])
    observed=instant(proof.get("checkedAt"))
    return (manifest.get("season")=="2026/27" and proof.get("season")=="2026/27"
            and binding.get("country")==row.get("country")=="Italy"
            and row.get("gender") in ("men",None,"","unknown","-")
            and value==manifest.get(field)
            and proof.get("officialMatchNumber")==fixture.get("matchNumber")
            and proof.get("source")==manifest.get("source")=="https://ww2.legavolley.it/Calendario.asp"
            and proof.get("corroboratingSource")==manifest.get("corroboratingSource")
            and proof.get("checkedAt")==manifest.get("checkedAt")
            and observed is not None and observed<=checked)


def reviewed_gender_proof(row,prior,proof,checked):
    """Revalidate reviewed league scope before carrying forward its original proof."""
    import runpy
    from pathlib import Path
    if prior.get("gender")!="men" or proof.get("basis") not in (
        "reviewed_exact_italian_superlega_competition_scope",
        "reviewed_exact_polish_mens_league_scope",
        "reviewed_exact_german_mens_league_scope",
        "reviewed_exact_russian_mens_superliga_scope",
        "reviewed_exact_india_prime_mens_league_scope",
        "reviewed_exact_pvl_postponed_gender_only"):return False
    if any(row.get(k)!=prior.get(k) for k in ("provider","source","date","country","countryBasis","discipline")):return False
    postponed=proof.get("basis")=="reviewed_exact_pvl_postponed_gender_only"
    if postponed:
        # A postponed classification is not proof that the match was played
        # or that its scheduled kickoff was ever confirmed.
        if row.get("status")!="postponed" or prior.get("status")!="postponed":return False
    else:
        if row.get("status") not in ("scheduled","live","completed") or prior.get("status") not in ("scheduled","live","completed"):return False
        if row.get("kickoffConfirmed") is False or row.get("timeValid") is False:return False
    if proof.get("provider")!=row.get("provider") or proof.get("source")!=row.get("source") or proof.get("sourceMatchId")!=row.get("id"):return False
    observed=instant(proof.get("checkedAt"));prior_at=instant(prior.get("checkedAt"))
    if not observed or not prior_at or not observed<=prior_at<=checked:return False
    # Run the existing recovery validator on an isolated copy. Only the
    # original timestamp may differ; every other proof field must agree.
    candidate=deepcopy(row);candidate["gender"]="";candidate.pop("fieldEvidence",None)
    recover=runpy.run_path(str(Path(__file__).with_name("volleyball-all-column-recovery.py")))["recover"]
    recover({"date":row.get("date"),"matches":[candidate]},checked)
    expected=candidate.get("fieldEvidence",{}).get("gender")
    if candidate.get("gender")!="men" or not isinstance(expected,dict):return False
    return expected==dict(proof,checkedAt=row.get("checkedAt"))

def retain_metadata(row,prior):
    """Restore missing verified metadata, never overwrite current evidence."""
    if any(not row.get(k) or row.get(k)!=prior.get(k) for k in ("id","start","aId","bId","a","b","competition")):return 0
    if row.get("sourceConflicts") or prior.get("sourceConflicts"):return 0
    if row.get("status")=="cancelled" or prior.get("status")=="cancelled":return 0
    def missing(value):
        return value is None or isinstance(value,str) and value.strip().casefold() in ("","-","—","unknown","n/a","tbd","none","null","undefined","ไม่ระบุ","ยังไม่ยืนยัน","ไม่มีข้อมูล")
    for field in ("gender","discipline","round","pool"):
        if not missing(row.get(field)) and not missing(prior.get(field)) and row[field]!=prior[field]:return 0
    if prior.get("gender") not in ("men","women","mixed") or prior.get("discipline") not in ("teams","indoor"):return 0
    evidence=prior.get("fieldEvidence")
    if not isinstance(evidence,dict):return 0
    current=row.get("fieldEvidence")
    if current is not None and not isinstance(current,dict):return 0
    checked=instant(row.get("checkedAt"))
    if checked is None:return 0
    changed=0
    gender_proof=evidence.get("gender")
    if isinstance(gender_proof,dict) and gender_proof.get("identityBasis")=="exact_reviewed_lebanon_postponed_gender_only":
        # Reconstruct the identical gender-only proof for both observations.
        # A postponed slot is not evidence of a confirmed kickoff or result.
        import runpy
        from pathlib import Path
        prior_at=instant(prior.get("checkedAt"))
        if not prior_at or prior_at>checked or prior.get("gender")!="men":return 0
        if not missing(row.get("gender")) and row["gender"]!="men":return 0
        if current and "gender" in current:return 0
        recover=runpy.run_path(str(Path(__file__).with_name("volleyball-all-column-recovery.py")))["recover_postponed_lebanon_gender"]
        for observed,stamp in ((prior,prior_at),(row,checked)):
            candidate=deepcopy(observed)
            candidate["gender"]=""
            candidate.pop("fieldEvidence",None)
            if not recover(candidate,candidate.get("date"),stamp) or candidate.get("fieldEvidence",{}).get("gender")!=gender_proof:return 0
        changed=int(missing(row.get("gender")))
        if changed:row["gender"]="men"
        if row.get("fieldEvidence") is None:row["fieldEvidence"]={}
        row["fieldEvidence"]["gender"]=deepcopy(gender_proof)
        return changed
    postponed_pvl=isinstance(gender_proof,dict) and gender_proof.get("basis")=="reviewed_exact_pvl_postponed_gender_only"
    # This specific recovery route authorizes gender only, never other
    # metadata from the postponed fixture's previous snapshot.
    fields=("gender",) if postponed_pvl else ("gender","discipline","round","pool")
    for field in fields:
        value=prior.get(field);proof=evidence.get(field)
        if missing(value) or not isinstance(value,str) or len(value)>200 or re.search(r"[\x00-\x1f<>]",value):continue
        if current and field in current:continue
        if not isinstance(proof,dict):continue
        if proof.get("identityBasis") in (
            "exact_reviewed_cev_dec9_provider_fixture","exact_reviewed_israel_round10_provider_fixture",
            "exact_reviewed_cev_dec10_cl_provider_fixture","exact_reviewed_cev_dec10_cup_provider_fixture",
            "exact_reviewed_cev_dec10_challenge_provider_fixture","exact_reviewed_cvl_dec10_provider_fixture",
            "exact_reviewed_finland_cup_dec10_provider_fixture","exact_reviewed_domestic_dec10_provider_fixture",
            "exact_reviewed_brazil_dec10_round_provider_fixture"):
            prior_at=instant(prior.get("checkedAt"))
            if not prior_at or prior_at>checked or not official_metadata_proof(prior,field,value,proof,prior_at):continue
        reviewed=(field=="gender" and reviewed_gender_proof(row,prior,proof,checked))
        if not missing(row.get(field)):
            if reviewed and row[field]==value:
                if row.get("fieldEvidence") is None:row["fieldEvidence"]={}
                row["fieldEvidence"][field]=deepcopy(proof)
                continue
            # Keep provenance for an agreeing current observation, but never
            # count it as a newly filled field or replace existing evidence.
            if (row[field]==value
                    and row.get("status") in ("scheduled","live","completed")
                    and prior.get("status") in ("scheduled","live","completed")
                    and official_metadata_proof(row,field,value,proof,checked)):
                if row.get("fieldEvidence") is None:row["fieldEvidence"]={}
                row["fieldEvidence"][field]=deepcopy(proof)
            continue
        if proof.get("provider")=="VolleyballAPI":
            source=proof.get("source");observed=instant(proof.get("checkedAt"))
            if not isinstance(source,str) or not re.fullmatch(r"https://api\.volleyballapi\.com/v1/matches/mt_[A-Za-z0-9]+",source) or observed is None or observed>checked:continue
        elif not reviewed and (row.get("status") not in ("scheduled","live","completed")
              or prior.get("status") not in ("scheduled","live","completed")
              or not official_metadata_proof(row,field,value,proof,checked)):continue
        row[field]=value
        if row.get("fieldEvidence") is None:row["fieldEvidence"]={}
        row["fieldEvidence"][field]=deepcopy(proof)
        changed+=1
    return changed


def apply_cev_finals(rows, manifest, day, now):
    """Apply published regulation results to their reviewed, ordered fixture IDs."""
    from collections import Counter, defaultdict
    from zoneinfo import ZoneInfo

    result = {"matchedRows": 0, "completedRows": 0, "setsFilled": 0, "conflicts": 0}
    if not isinstance(now,datetime) or now.utcoffset() is None or not isinstance(manifest, dict) or manifest.get("sport") != "volleyball" or not isinstance(manifest.get("fixtures"), list):
        return result
    bindings = defaultdict(list)
    official_ids=Counter(f["officialMatchId"] for f in manifest["fixtures"] if isinstance(f,dict) and isinstance(f.get("officialMatchId"),str))
    for fixture in manifest["fixtures"]:
        if not isinstance(fixture, dict):
            continue
        fid = fixture.get("officialMatchId")
        if not isinstance(fid, str) or not fid.isascii() or not fid.isdigit() or official_ids[fid]!=1:
            continue
        url = "https://www-old.cev.eu/Competition-Area/MatchStatistics.aspx?ID=" + fid
        final = fixture.get("final")
        start = instant(fixture.get("startUtc"))
        if not isinstance(final, dict) or not start or start.astimezone(ZoneInfo("Asia/Bangkok")).date().isoformat() != day:
            continue
        observed = instant(final.get("checkedAt"))
        if fixture.get("officialSource") != url or not observed or not start < observed <= now:
            continue
        digest=final.get("sourceSha256")
        if not isinstance(digest,str) or not re.fullmatch(r"[0-9a-f]{64}",digest):
            continue
        score = final.get("score")
        if not isinstance(score, list) or len(score) != 2 or any(type(n) is not int for n in score):
            continue
        winner = 1 if score[0] > score[1] else 2
        if not full_sets(dict(final, winner=winner)):
            continue
        reviewed=fixture.get("rows")
        if not isinstance(reviewed,list):continue
        for binding in reviewed:
            if isinstance(binding, dict) and isinstance(binding.get("id"), str) and binding["id"].strip():
                bindings[binding["id"]].append((binding, fixture, winner))
    valid_rows=[r for r in rows if isinstance(r,dict) and isinstance(r.get("id"),str) and r["id"].strip()]
    counts = Counter(r["id"] for r in valid_rows)
    for row in valid_rows:
        mid = row["id"]
        if counts[mid] != 1 or len(bindings.get(mid, [])) != 1:
            continue
        binding, fixture, winner = bindings[mid][0]
        fields = ("provider","competition","aId","bId","a","b","gender","discipline")
        if any(not binding.get(k) or row.get(k) != binding[k] for k in fields):
            continue
        if row.get("date") != day or instant(row.get("start")) != instant(fixture["startUtc"]):
            continue
        if row.get("sourceConflicts") or row.get("status") not in ("scheduled","completed"):
            continue
        final = fixture["final"]
        def compatible(prior, verified):
            return (isinstance(prior, list) and len(prior) <= len(verified)
                    and all(v in (None,"") or count(v) == n for v,n in zip(prior, verified)))
        parts = row.get("periodScores")
        parts = [[],[]] if parts is None else parts
        score=row.get("score")
        if score is None:score=[]
        if (not compatible(score, final["score"])
                or row.get("winner") is not None and (type(row["winner"]) is not int or row["winner"] != winner)
                or not isinstance(parts, list) or len(parts) != 2
                or not all(compatible(side, known) for side,known in zip(parts,final["periodScores"]))):
            result["conflicts"] += 1
            continue
        evidence=row.get("cevResult")
        if evidence is not None and (not isinstance(evidence,dict) or any(evidence.get(k)!=v for k,v in {"source":fixture["officialSource"],"officialMatchId":fixture["officialMatchId"],"checkedAt":final["checkedAt"],"sourceSha256":final["sourceSha256"]}.items())):
            result["conflicts"]+=1
            continue
        result["matchedRows"] += 1
        result["setsFilled"] += not full_sets(row)
        if row["status"] == "scheduled":
            result["completedRows"] += 1
        row.update(status="completed",statusDetail="จบการแข่งขัน · CEV",winner=winner,
                   score=list(final["score"]),periodScores=deepcopy(final["periodScores"]))
        row["cevResult"] = {"source":fixture["officialSource"], "officialMatchId":fixture["officialMatchId"],
                            "checkedAt":final["checkedAt"], "sourceSha256":final["sourceSha256"],
                            "venue":final.get("venue")}
        # Two-leg ties may have a Golden Set. It has no bearing on the match winner.
        gs = final.get("goldenSet")
        if (isinstance(gs,list) and len(gs)==2 and all(type(v) is int and v>=0 for v in gs)
                and max(gs)>=15 and abs(gs[0]-gs[1])>=2 and (max(gs)==15 or abs(gs[0]-gs[1])==2)):
            row["cevResult"]["goldenSet"] = list(gs)
    return result


def apply_cvf_metadata(rows,day,now):
    """Fill only reviewed Czech fixture metadata, never infer across a league."""
    import json
    from pathlib import Path
    from collections import Counter
    from zoneinfo import ZoneInfo
    result={"matchedRows":0,"genderFilled":0,"roundFilled":0,"conflicts":0}
    if day!="2026-12-05" or not isinstance(now,datetime) or now.utcoffset() is None or now.astimezone(ZoneInfo("Asia/Bangkok")).date().isoformat()<day:return result
    try:manifest=json.loads((Path(__file__).resolve().parents[1]/"data/volleyball-cvf-official-fixtures-20261205.json").read_text())
    except (OSError,ValueError):return result
    if not isinstance(manifest,dict):return result
    if (manifest.get("sport"),manifest.get("date"),manifest.get("season"),manifest.get("verifiedDate"),manifest.get("provider"),manifest.get("competition"))!=("volleyball",day,"2026/27",day,"Czech Volleyball Federation","1. liga muži"):return result
    fixtures=manifest.get("fixtures",[])
    if not isinstance(fixtures,list):return result
    # A corrupt reviewed manifest must not crash the daily refresh or silently
    # attach one federation event to two distinct provider fixtures.
    if any(not isinstance(f,dict) or not isinstance(f.get("binding"),dict)
           or not isinstance(f["binding"].get("id"),str) or not f["binding"]["id"]
           or type(f.get("officialMatchId")) is not int for f in fixtures):return result
    ids=Counter(f["binding"]["id"] for f in fixtures)
    official_ids=Counter(f["officialMatchId"] for f in fixtures)
    valid_rows=[r for r in rows if isinstance(r,dict) and isinstance(r.get("id"),str) and r["id"]]
    counts=Counter(r["id"] for r in valid_rows)
    index={r["id"]:r for r in valid_rows if counts[r["id"]]==1}
    round_source="https://cvf.cz/souteze/celostatni-souteze?competitionId=18658&filteredGroupId=29149&mode=program"
    for f in fixtures:
        b=f["binding"];fid=f.get("officialMatchId")
        if type(fid) is not int or fid not in (923994,923992,923995,923993,924048,924051,924050):continue
        url="https://cvf.cz/souteze/celostatni-souteze?competitionId=18658&gameId="+str(fid)+"&mode=program"
        if f.get("officialSource")!=url or ids[b["id"]]!=1 or official_ids[fid]!=1:continue
        row=index.get(b["id"])
        if row is None or row.get("date")!=day or row.get("status") not in ("scheduled","live","completed") or row.get("sourceConflicts"):continue
        fields=("id","provider","country","competition","discipline","a","b","aId","bId")
        if any(not b.get(k) or b[k]!=row.get(k) for k in fields):continue
        start=instant(f.get("start"))
        if start is None or start!=instant(row.get("start")) or start.astimezone(ZoneInfo("Asia/Bangkok")).date().isoformat()!=day:continue
        values={"gender":"men"}
        if fid in (923994,923992,923995,923993) and f.get("group")=="A" and f.get("round")=="First Phase - Group A - Round 12" and manifest.get("roundSource")==round_source:values["round"]=f["round"]
        evidence=row.get("fieldEvidence")
        if evidence is not None and not isinstance(evidence,dict):continue
        if any(row.get(k) not in (None,"","unknown","-",v) for k,v in values.items()):
            result["conflicts"]+=1;continue
        proof={"provider":"Czech Volleyball Federation","source":url,"officialMatchId":fid,"season":"2026/27","verifiedDate":day,"officialCompetition":"1. liga muži","officialStart":f["start"],"identityBasis":"exact_reviewed_provider_fixture"}
        if "round" in values:proof.update(roundSource=round_source,officialRound=12,officialGroup="A")
        # Do not fill a missing field underneath an unrelated existing proof.
        if any(row.get(k)!=v and k in (evidence or {}) and evidence[k]!=proof for k,v in values.items()):
            result["conflicts"]+=1;continue
        result["matchedRows"]+=1
        for k,v in values.items():
            if row.get(k)!=v:
                row[k]=v;result[k+"Filled"]+=1
            if row.get("fieldEvidence") is None:row["fieldEvidence"]={}
            row["fieldEvidence"].setdefault(k,deepcopy(proof))
    return result
