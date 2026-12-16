"""Native volleyball gender evidence. No numeric enums or male defaults."""
import re

TOKENS={"men":"men","mens":"men","male":"men","m":"men","women":"women",
        "womens":"women","female":"women","f":"women","mixed":"mixed","coed":"mixed","co-ed":"mixed"}

def decode(value):
    return TOKENS.get(value.strip().casefold()) if isinstance(value,str) else None

def title_claims(value):
    if not isinstance(value,str):
        return set()
    words=re.findall(r"\b(?:women|womens|men|mens|female|male|mixed|coed|co-ed)\b",value,re.I)
    return {TOKENS[w.casefold()] for w in words}

def resolve(objects, titles, teams):
    if len(teams)!=2 or not all(isinstance(t,dict) for t in teams):
        return "", "native_gender_unreported"
    direct={g for obj in objects if isinstance(obj,dict) if (g:=decode(obj.get("gender")))}
    labels=set().union(*(title_claims(t) for t in titles))
    sides=[decode(t.get("gender")) for t in teams]
    markers=set()
    for team in teams:
        name=team.get("name",team.get("title"))
        if isinstance(name,str):
            marker=re.search(r"\((women|w|men|m)\)\s*$",name,re.I)
            if marker:markers.add("women" if marker[1].casefold() in ("women","w") else "men")
    # Team-name markers and a single team field may veto but never establish gender.
    paired={sides[0]} if sides[0] and sides[0]==sides[1] else set()
    claims=direct|labels|paired
    checks=claims|{s for s in sides if s}|markers
    if len(checks)>1 or "mixed" in checks:
        return "", "conflicting_native_gender"
    if not claims:
        return "", "native_gender_unreported"
    basis=("explicit_native_gender_fields" if direct else
           "both_explicit_native_team_gender_fields" if paired else
           "explicit_native_league_title_gender")
    return next(iter(claims)),basis

def scores_gender(match,league,teams):
    return resolve((match,league),(league.get("name"),match.get("uniqueTournamentName")),teams)

def beta_gender(game,stage,league,teams):
    inner=game.get("stage")
    if not isinstance(stage,dict) or stage.get("title") not in (None,"",league):
        return "", "conflicting_native_stage_gender"
    if isinstance(inner,dict):
        if inner.get("title") and inner["title"]!=league:
            return "", "conflicting_native_stage_gender"
        if inner.get("id") is not None and stage.get("id") is not None and str(inner["id"])!=str(stage["id"]):
            return "", "conflicting_native_stage_gender"
    return resolve((game,stage,inner),(league,),teams)

def summarize(rows):
    counts={"men":0,"women":0,"unknown":0}
    bases={}
    for row in rows:
        g=row.get("gender")
        counts[g if g in ("men","women") else "unknown"]+=1
        basis=row.get("genderBasis") or "unreported"
        bases[basis]=bases.get(basis,0)+1
    return {"categories":counts,"byBasis":bases,"scope":"accepted_provider_rows_only"}
