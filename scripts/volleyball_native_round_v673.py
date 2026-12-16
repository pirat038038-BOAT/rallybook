"""Explicit volleyball round labels; never infer from a league or numeric ID."""
import re

ALIASES = {
    "regular season": "Regular Season", "group stage": "Group Stage",
    "pool stage": "Pool Stage", "league stage": "League Stage",
    "playoff": "Playoffs", "playoffs": "Playoffs", "play-off": "Playoffs", "play-offs": "Playoffs",
    "qualification": "Qualification", "qualifying": "Qualification",
    "quarterfinal": "Quarterfinal", "quarterfinals": "Quarterfinal",
    "quarter-final": "Quarterfinal", "quarter-finals": "Quarterfinal",
    "semifinal": "Semifinal", "semifinals": "Semifinal",
    "semi-final": "Semifinal", "semi-finals": "Semifinal",
    "final": "Final", "third place": "Third Place", "third-place match": "Third Place",
    "bronze medal match": "Third Place",
}

def round_label(value):
    if isinstance(value, dict):
        value = value.get("name")
    if not isinstance(value, str) or len(value) > 100:
        return None
    v = " ".join(value.casefold().split())
    if v in ALIASES:
        return ALIASES[v]
    m = re.fullmatch(r"round of (8|16|32|64|128)", v)
    if m:
        return "Quarterfinal" if m[1] == "8" else "Round of "+m[1]
    m = re.fullmatch(r"(round|matchday|qualification round|qualifying round) ([1-9][0-9]{0,2})", v)
    if m:
        return {"round":"Round","matchday":"Matchday","qualification round":"Qualification round",
                "qualifying round":"Qualification round"}[m[1]]+" "+m[2]
    m = re.fullmatch(r"pool ([a-z])", v)
    if m:
        return "Pool "+m[1].upper()
    m = re.fullmatch(r"(regular season|group stage|playoffs)\s*[-–—:]\s*round ([1-9][0-9]{0,2})", v)
    if m:
        return ALIASES[m[1]]+" - Round "+m[2]
    return None

def explicit_round(*objects, suffix=None):
    claims = set()
    unsupported = False
    for obj in objects:
        if not isinstance(obj, dict):
            continue
        for field in ("round", "roundName"):
            value = obj.get(field)
            if value is None or value == "":
                continue
            label = round_label(value)
            if label is None:
                unsupported = True
            else:
                claims.add(label)
    if suffix:
        claims.add(suffix)
    if len(claims) > 1:
        return None, "conflicting_native_round_fields"
    if unsupported:
        return None, "unsupported_native_round_fields"
    if not claims:
        return None, None
    return next(iter(claims)), "explicit_native_round_fields"

def beta_round(game, stage, league, suffix=None):
    inner = game.get("stage")
    if not isinstance(stage, dict) or stage.get("title") != league:
        return None, "conflicting_native_stage_identity"
    if isinstance(inner, dict):
        if inner.get("title") and inner["title"] != league:
            return None, "conflicting_native_stage_identity"
        if inner.get("id") is not None and stage.get("id") is not None and str(inner["id"]) != str(stage["id"]):
            return None, "conflicting_native_stage_identity"
    label, basis = explicit_round(game, stage, inner, suffix=suffix)
    if label and suffix and not any(isinstance(o,dict) and any(o.get(k) not in (None,"") for k in ("round","roundName")) for o in (game,stage,inner)):
        basis = "explicit_numbered_native_stage_title"
    return label, basis
