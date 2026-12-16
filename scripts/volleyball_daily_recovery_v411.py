"""Verified field recovery from public ESPN events and retained volleyball boards."""
from collections import Counter, defaultdict
from copy import deepcopy
from datetime import datetime, timedelta
import re
from urllib.parse import parse_qs, urlsplit
from zoneinfo import ZoneInfo

from volleyball_archive_import_v3 import verified_sets

TH = ZoneInfo("Asia/Bangkok")
ESPN = "https://site.api.espn.com"
CBV_SUPERLIGA = "https://cbv.com.br/volei-de-quadra/superliga-a-masculina"
NCAA = {
    "volleyball/womens-college-volleyball": ("women", "NCAA Women's Volleyball"),
    "volleyball/mens-college-volleyball": ("men", "NCAA Men's Volleyball"),
}
ROUNDS = {"first round", "second round", "regional semifinal", "regional final", "national semifinal", "national final"}
EMPTY = {"", "-", "—", "n/a", "none", "unknown", "tbd", "ไม่ระบุ", "ยังไม่ยืนยัน"}


def time(value):
    try:
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return value if value.utcoffset() is not None else None
    except (TypeError, ValueError, AttributeError, OverflowError):
        return None


def present(value):
    return isinstance(value, str) and value.strip().casefold() not in EMPTY


def team_id(value):
    return (type(value) is int and value > 0) or (
        isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", value)
        and value.casefold() not in EMPTY | {"0", "undefined", "null"}
    )


def ids(row):
    return row.get("aId"), row.get("bId")


def valid_pair(row):
    a, b = ids(row)
    return all(map(team_id, (a, b))) and str(a) != str(b)


def source_url(url, host=None):
    try:
        parsed = urlsplit(url if isinstance(url, str) else "")
    except ValueError:
        return False
    return (parsed.scheme == "https" and parsed.hostname and (host is None or parsed.hostname == host)
            and not parsed.username and not parsed.password)


def scoped_context(row):
    if row.get("provider") != "ESPN" or row.get("sourceConflicts"):
        return None
    candidates = set()
    for c in row.get("sourceContexts") or []:
        if not isinstance(c, dict) or c.get("provider") != "ESPN" or c.get("tableEligible") is False:
            continue
        feed, season = c.get("feed"), c.get("seasonYear")
        if feed not in NCAA or type(season) is not int or not 1900 <= season <= 2100:
            continue
        gender, league = NCAA[feed]
        if (c.get("teamIds") != list(map(str, ids(row))) or c.get("leagueName") != league or
            row.get("competition") != league or row.get("gender") != gender or row.get("discipline") != "teams" or
            c.get("tableKey") != f"ESPN|{feed}|{season}"):
            continue
        candidates.add((feed, season))
    return next(iter(candidates)) if len(candidates) == 1 else None


def scoreboard_url(feed, query_day):
    return f"{ESPN}/apis/site/v2/sports/{feed}/scoreboard?dates={query_day}&limit=1000"


def espn_fields(row, event, source, observed):
    """Project only explicit venue, season or round fields on a native ESPN match."""
    context = scoped_context(row)
    if not context or not valid_pair(row) or not isinstance(event, dict) or not time(observed):
        return None
    feed, season = context
    native = event.get("id")
    if not isinstance(native, str) or not re.fullmatch(r"[1-9][0-9]+", native) or row.get("id") != "espn-volleyball-" + native:
        return None
    parsed = urlsplit(source)
    if not source_url(source, "site.api.espn.com") or parsed.path != f"/apis/site/v2/sports/{feed}/scoreboard":
        return None
    date_query = parse_qs(parsed.query).get("dates", [])
    if len(date_query) != 1 or not re.fullmatch(r"20[0-9]{6}", date_query[0]):
        return None
    competitions = event.get("competitions")
    if not isinstance(competitions, list) or len(competitions) != 1 or not isinstance(competitions[0], dict):
        return None
    comp = competitions[0]
    start = time(row.get("start"))
    if not start or time(event.get("date")) != start or time(comp.get("date")) != start or comp.get("id") != native:
        return None
    if start.astimezone(TH).date().isoformat() != row.get("date") or comp.get("timeValid") is False:
        return None
    competitors = comp.get("competitors")
    if not isinstance(competitors, list) or len(competitors) != 2 or not all(isinstance(c, dict) for c in competitors):
        return None
    ordered = {c.get("homeAway"): c for c in competitors}
    if set(ordered) != {"home", "away"}:
        return None
    aligned = tuple(ordered[side] for side in ("home", "away"))
    if tuple(c.get("id") for c in aligned) != tuple(map(str, ids(row))) or any(
        not isinstance(c.get("team"), dict) or c["team"].get("id") != c.get("id") for c in aligned
    ):
        return None
    edition = event.get("season")
    if not isinstance(edition, dict) or edition.get("year") != season:
        return None
    values = {"season": str(season)}
    venue = comp.get("venue")
    if isinstance(venue, dict) and team_id(venue.get("id")) and present(venue.get("fullName")):
        values["venue"] = venue["fullName"].strip()[:180]
    notes = comp.get("notes")
    rounds = set()
    if isinstance(notes, list):
        for note in notes:
            headline = note.get("headline") if isinstance(note, dict) else None
            if present(headline) and note.get("type") == "event" and " - " in headline:
                suffix = headline.rsplit(" - ", 1)[1].strip()
                if suffix.casefold() in ROUNDS:
                    rounds.add(suffix)
    if len(rounds) == 1:
        values["round"] = next(iter(rounds))
    return {"provider": "ESPN", "id": row["id"], "start": row["start"], "date": row["date"],
            "teamIds": list(ids(row)), "feed": feed, "seasonYear": season,
            "source": source, "checkedAt": observed, "values": values}


def fill_missing(row, field, value, proof):
    if field=="gender" and gender_blocked(row):
        return False
    if value is None or present(row.get(field)) or row.get(field) not in (None, "", [], [[], []], "—", "-", "unknown"):
        return False
    evidence = row.get("fieldEvidence")
    if evidence is not None and not isinstance(evidence, dict):
        return False
    if evidence is not None and field in evidence:
        return False
    row[field] = deepcopy(value)
    if evidence is None:
        row["fieldEvidence"] = {}
    row["fieldEvidence"][field] = deepcopy(proof)
    return True


def fill_espn(row, observation, now):
    if not observation or not isinstance(observation, dict) or not valid_pair(row):
        return []
    context = scoped_context(row)
    observed = time(observation.get("checkedAt"))
    start = time(row.get("start"))
    if (not context or context != (observation.get("feed"), observation.get("seasonYear")) or not observed or observed > now
        or observation.get("provider") != "ESPN" or not source_url(observation.get("source"), "site.api.espn.com")
        or not start or time(observation.get("start")) != start or observation.get("date") != row.get("date")
        or observation.get("id") != row.get("id") or observation.get("teamIds") != list(ids(row))):
        return []
    values = observation.get("values")
    if not isinstance(values, dict) or values.get("season") != str(context[1]):
        return []
    recovered = []
    for k, v in values.items():
        if k not in ("season", "round", "venue") or not present(v) or len(v) > 180:
            continue
        if k == "round" and v.casefold() not in ROUNDS:
            continue
        proof = {"provider": "ESPN", "source": observation["source"], "checkedAt": observation["checkedAt"],
                 "sourceMatchId": row["id"], "teamIds": list(ids(row)), "season": str(context[1]),
                 "basis": "exact_espn_native_scoreboard_event"}
        if fill_missing(row, k, v, proof):
            recovered.append(k)
    return recovered


def retain_espn_fields(row, prior, now):
    context = scoped_context(row)
    if not context or context != scoped_context(prior) or any(
        row.get(k) != prior.get(k) for k in ("id", "date", "aId", "bId", "a", "b", "start")
    ):
        return
    for field in ("season", "venue", "round"):
        proof = (prior.get("fieldEvidence") or {}).get(field)
        if not isinstance(proof, dict) or proof.get("basis") != "exact_espn_native_scoreboard_event":
            continue
        observed = time(proof.get("checkedAt"))
        if (proof.get("provider") == "ESPN" and source_url(proof.get("source"), "site.api.espn.com") and
            proof.get("sourceMatchId") == row["id"] and proof.get("teamIds") == list(ids(row)) and
            proof.get("season") == str(context[1]) and observed and observed <= now and present(prior.get(field))):
            fill_missing(row, field, prior[field], proof)


def fixture_scope(row):
    if not all(present(row.get(k)) for k in ("provider", "competition", "country", "discipline")):
        return None
    return tuple(row[k] for k in ("provider", "country", "competition", "discipline"))


def known_identity(row):
    return (valid_pair(row) and fixture_scope(row) is not None and not row.get("sourceConflicts")
            and present(row.get("id")) and all(present(row.get(side)) for side in ("a", "b")))


def native_gender_proof(row, now):
    """Accept original parser evidence, not a label derived from other matches."""
    provider=row.get("provider")
    hosts={"Scores24":"scores24.live","Betapilive":"stats.betapilive.com"}
    prefixes={"Scores24":"scores24-volleyball-","Betapilive":"betapilive-volleyball-"}
    if provider not in hosts or not source_url(row.get("source"),hosts[provider]):
        return None
    if not str(row.get("id","")).startswith(prefixes[provider]):
        return None
    path=urlsplit(row["source"]).path
    if not path.startswith("/en/volleyball/m-" if provider=="Scores24" else "/volleyball/match/"):
        return None
    evidence=row.get("fieldEvidence")
    proof=evidence.get("gender") if isinstance(evidence,dict) else None
    if not isinstance(proof,dict):
        return None
    basis=proof.get("basis")
    observed,seen=time(proof.get("checkedAt")),time(row.get("checkedAt"))
    if (basis not in ("explicit_native_gender_fields","both_explicit_native_team_gender_fields",
                      "explicit_native_league_title_gender")
        or basis!=row.get("genderBasis") or proof.get("provider")!=provider
        or proof.get("source")!=row.get("source") or proof.get("sourceMatchId")!=row.get("id")
        or proof.get("sourceTeamIds")!=list(map(str,ids(row)))
        or not observed or not seen or not observed<=seen<=now
        or row.get("gender") not in ("men","women") or proof.get("gender")!=row.get("gender")):
        return None
    return proof


def gender_blocked(row):
    from volleyball_native_gender_v674 import title_claims
    claims=title_claims(row.get("competition"))
    return (str(row.get("genderBasis","")).startswith("conflicting_")
            or "mixed" in claims or len(claims)>1
            or (row.get("gender") in ("men","women") and bool(claims) and claims!={row["gender"]}))


def retain_native_gender(row, candidates, now):
    if (not known_identity(row) or gender_blocked(row) or present(row.get("gender"))
        or row.get("discipline")!="teams" or row.get("status") not in ("scheduled","live","completed")
        or row.get("kickoffConfirmed") is False or row.get("timeValid") is False):
        return False
    start,seen=time(row.get("start")),time(row.get("checkedAt"))
    if not start or not seen or seen>now or start.astimezone(TH).date().isoformat()!=row.get("date"):
        return False
    keys=("id","provider","country","competition","discipline","date","a","b","aId","bId","source")
    matches=[]
    for prior in candidates:
        if (not isinstance(prior,dict) or not known_identity(prior) or gender_blocked(prior)
            or any(prior.get(k)!=row.get(k) for k in keys) or time(prior.get("start"))!=start
            or prior.get("kickoffConfirmed") is False or prior.get("timeValid") is False
            or prior.get("status") not in ("scheduled","live","completed")
            or (prior.get("status")=="completed" and not safe_final(prior))):
            continue
        proof=native_gender_proof(prior,now)
        if proof:matches.append((prior,proof))
    if len({p["gender"] for p,_ in matches})!=1:
        return False
    prior,proof=max(matches,key=lambda pair:time(pair[1]["checkedAt"]))
    from volleyball_native_gender_v674 import title_claims
    claims=title_claims(row.get("competition"))
    if claims and claims!={prior["gender"]}:
        return False
    if fill_missing(row,"gender",prior["gender"],proof):
        row["genderBasis"]=proof["basis"]
        return True
    return False


def gender_index(rows, now):
    candidates = defaultdict(list)
    for row in rows:
        scope = fixture_scope(row)
        observed = time(row.get("checkedAt"))
        if (not known_identity(row) or gender_blocked(row) or not observed or observed > now or row.get("status") != "completed" or
            row.get("gender") not in ("men", "women") or not source_url(row.get("source"))):
            continue
        # Only retain native observations here. Derived labels cannot reinforce themselves.
        proof=row.get("fieldEvidence")
        if proof is not None and not isinstance(proof,dict):
            continue
        if (proof or {}).get("gender") and not native_gender_proof(row,now):
            continue
        for side in ("a", "b"):
            candidates[(*scope, str(row[side + "Id"]), row[side])].append(row)
    return candidates


def historical_gender_index(rows, history, now):
    """Add only native, completed regulation archive observations, not derived labels."""
    retained=[]
    for r in history:
        if not isinstance(r,dict) or not safe_final(r):
            continue
        proof=r.get("fieldEvidence",{})
        if not isinstance(proof,dict) or (proof.get("gender") and not native_gender_proof(r,now)) or proof.get("score"):
            continue
        if r.get("gender") not in ("men","women"):
            continue
        if r.get("kickoffConfirmed") is False or r.get("timeValid") is False:
            continue
        retained.append(r)
    return gender_index(list(rows)+retained,now)


def fill_explicit_league_gender(row, index, now):
    """Use explicit gender in the native competition label, never a guess."""
    if (not known_identity(row) or gender_blocked(row) or not source_url(row.get("source")) or
        row.get("status") not in ("scheduled", "live", "completed", "postponed")):
        return False
    observed, kickoff = time(row.get("checkedAt")), time(row.get("start"))
    if not observed or observed > now or not kickoff or row.get("date") != kickoff.astimezone(TH).date().isoformat():
        return False
    label = row["competition"].casefold()
    # Explicit English category tokens only. Reject mixed or ambiguous labels.
    women = bool(re.search(r"\b(?:women(?:['’]s)?|female)\b", label))
    men = bool(re.search(r"\b(?:men(?:['’]s)?|male)\b", label))
    if women == men or re.search(r"\b(?:mixed|coed|co-ed)\b", label):
        return False
    gender = "women" if women else "men"
    scope = fixture_scope(row)
    for side in ("a", "b"):
        for prior in index.get((*scope, str(row[side + "Id"]), row[side]), []):
            seen = time(prior.get("checkedAt"))
            if seen and seen <= now and prior.get("gender") in ("men", "women") and prior["gender"] != gender:
                return False
    return fill_missing(row, "gender", gender,
        {"provider": row["provider"], "source": row["source"], "checkedAt": row["checkedAt"],
         "basis": "explicit_native_competition_gender_label",
         "competition": row["competition"], "teamIds": list(ids(row))})


def fill_gender(row, index, now):
    if gender_blocked(row):
        return False
    if fill_explicit_league_gender(row, index, now):
        return True
    cutoff = time(row.get("start"))
    if (present(row.get("gender")) or not known_identity(row) or not cutoff or
        row.get("status") not in ("scheduled", "live", "completed")):
        return False
    limit = min(cutoff, now)
    scope = fixture_scope(row)
    evidence = []
    for side in ("a", "b"):
        matches = [prior for prior in index.get((*scope, str(row[side + "Id"]), row[side]), [])
                   if limit - timedelta(days=35) <= time(prior["checkedAt"]) <= limit and
                   prior["id"] != row["id"] and time(prior.get("start")) and time(prior["start"]) <= time(prior["checkedAt"])]
        genders = {m["gender"] for m in matches}
        if len(genders) != 1:
            return False
        evidence.append(max(matches, key=lambda m: time(m["checkedAt"])))
    if evidence[0]["gender"] != evidence[1]["gender"]:
        return False
    latest = max(evidence, key=lambda m: time(m["checkedAt"]))
    from volleyball_native_gender_v674 import title_claims
    claims=title_claims(row.get("competition"))
    if claims and claims!={latest["gender"]}:
        return False
    return fill_missing(row, "gender", latest["gender"],
        {"provider": latest["provider"], "source": latest["source"], "checkedAt": latest["checkedAt"],
         "sourceMatchId": latest["id"], "basis": "retained_exact_two_native_team_identities",
         "teamIds": list(ids(row)), "competition": row["competition"],
         "observations": [{k: r[k] for k in ("id", "source", "checkedAt")} for r in evidence]})


def safe_final(row):
    if (not known_identity(row) or row.get("status") != "completed" or row.get("discipline") not in ("teams", "beach")
        or any(token in str(row.get("statusDetail", "")).casefold()
               for token in ("walkover", "walk-over", "awarded", "abandon", "forfeit", "retired"))):
        return None
    score = row.get("score")
    if not isinstance(score, list) or len(score) != 2 or any(str(s) not in ("0", "1", "2", "3") for s in score):
        return None
    a, b = map(int, score)
    target = 2 if row["discipline"] == "beach" else 3
    winner = 1 if a > b else 2
    if max(a, b) != target or min(a, b) >= target or type(row.get("winner")) is not int or row["winner"] != winner:
        return None
    start, checked = time(row.get("start")), time(row.get("checkedAt"))
    if not start or not checked or checked < start or row.get("date") != start.astimezone(TH).date().isoformat():
        return None
    return a, b


def fill_cbv_final(row, reviewed, now):
    """Apply a reviewed official men's Superliga final to one ordered fixture."""
    binding = reviewed.get("binding") or {}
    keys = ("provider", "country", "competition", "discipline", "a", "b", "aId", "bId")
    start, effective, checked = (time(reviewed.get(k)) for k in ("start", "effectiveAt", "checkedAt"))
    native = time(row.get("checkedAt"))
    retained_proofs = row.get("fieldEvidence", {})
    if (reviewed.get("provider") != "CBV" or reviewed.get("source") != CBV_SUPERLIGA or
        reviewed.get("officialCompetitionId") != 6979 or reviewed.get("season") != "2026/27" or
        reviewed.get("gender") != "men" or row.get("gender") not in (None, "", "men") or
        not re.fullmatch(r"[0-9a-f]{64}", str(reviewed.get("sourceSha256"))) or
        not all((start, effective, checked, native)) or not start < effective <= checked <= now or
        native > now or time(row.get("start")) != start or row.get("kickoffConfirmed") is False or
        start.astimezone(TH).date().isoformat() != row.get("date") or row.get("date") != reviewed.get("date") or
        row.get("id") != reviewed.get("id") or set(binding) != set(keys) or not known_identity(row) or
        any(binding[k] != row.get(k) for k in keys) or row.get("status") != "completed" or
        row.get("periodScoreConflict") or not isinstance(retained_proofs, dict)):
        return []
    score = reviewed.get("score")
    parts = reviewed.get("periodScores")
    if not isinstance(score, list) or len(score) != 2 or any(type(n) is not int or not 0 <= n <= 3 for n in score):
        return []
    try:
        if not verified_sets(parts, *score, "indoor") or max(score) != 3 or min(score) == 3:
            return []
    except ValueError:
        return []
    official_ids = reviewed.get("officialTeamIds")
    if (not isinstance(official_ids, list) or len(official_ids) != 2 or not all(map(team_id, official_ids)) or
        official_ids[0] == official_ids[1] or not team_id(reviewed.get("officialMatchId"))):
        return []
    winner = 1 if score[0] > score[1] else 2
    previous_score = row.get("score")
    previous_sets = row.get("periodScores")
    if not isinstance(previous_score, list) or len(previous_score) != 2 or any(str(v) not in ("0", "1", "2", "3") for v in previous_score):
        return []
    previous = list(map(int, previous_score))
    # A non-regulation 2–0 cannot be a completed men's Superliga match.
    # A repeat poll of the stale provider cannot turn the 2–0 into a valid final.
    supersedes = (previous != score and previous[winner-1] == 2 and score[winner-1] == 3 and
                  previous[2-winner] == score[2-winner] == 0 and "score" not in retained_proofs)
    if row.get("winner") != winner or (previous != score and not supersedes):
        return []
    if previous_sets not in (None, [], [[], []]) and (
        not isinstance(previous_sets, list) or len(previous_sets) != 2 or
        any(not isinstance(side,list) or len(side)>len(accepted) or any(v not in (None, "") and str(v)!=str(n) for v,n in zip(side, accepted))
            for side, accepted in zip(previous_sets,parts))):
        return []
    proof = {k: deepcopy(reviewed[k]) for k in ("provider", "source", "checkedAt", "effectiveAt", "sourceSha256", "officialMatchId", "officialCompetitionId", "officialTeamIds")}
    proof["basis"] = "reviewed_official_cbv_regulation_final"
    result = []
    if supersedes:
        row.setdefault("supersededResult", {k: deepcopy(row.get(k)) for k in ("score", "winner", "periodScores", "status", "source", "provider", "checkedAt")})
        row["score"] = score.copy()
        row.setdefault("fieldEvidence", {})["score"] = deepcopy(proof)
        result.append("score")
    if "periodScores" not in retained_proofs and previous_sets != parts and not (isinstance(previous_sets,list) and len(previous_sets)==2 and
        all(isinstance(a,list) and list(map(str,a))==list(map(str,b)) for a,b in zip(previous_sets,parts))):
        row["periodScores"] = deepcopy(parts)
        row.setdefault("fieldEvidence", {})["periodScores"] = deepcopy(proof)
        result.append("periodScores")
    for key in ("season", "round", "venue", "gender"):
        if fill_missing(row, key, reviewed.get(key), proof):
            result.append(key)
    if result and not any(s.get("source") == CBV_SUPERLIGA for s in row.get("alsoReportedBy", [])):
        row.setdefault("alsoReportedBy", []).append({k: proof[k] for k in ("provider", "source", "checkedAt")})
    return result


METADATA_FIELDS=("season","round","pool","venue")

def metadata_value(value):
    return (present(value) and len(value.strip())<=180 and not re.search(r"[\x00-\x1f<>]",value)
            and value.strip().casefold() not in ("null","undefined","ไม่มีข้อมูล"))

def retain_fixture_metadata(row, candidates, now):
    """Recover native fixture metadata only from the same ordered source fixture.

    Never infer rounds from calendar dates, adjacent matches or team names.
    Reject inconsistent retained observations; do not propagate derived fields.
    """
    if not known_identity(row) or row.get("gender") not in ("men","women") or row.get("discipline")!="teams":
        return []
    start,seen=time(row.get("start")),time(row.get("checkedAt"))
    if (not start or not seen or seen>now or start.astimezone(TH).date().isoformat()!=row.get("date")
        or row.get("kickoffConfirmed") is False or row.get("timeValid") is False
        or row.get("status") not in ("scheduled","live","completed")
        or not source_url(row.get("source"))):
        return []
    if row.get("fieldEvidence") is not None and not isinstance(row["fieldEvidence"],dict):
        return []
    host=urlsplit(row["source"]).hostname
    keys=("id","provider","country","competition","gender","discipline","date","a","b","aId","bId")
    eligible=[]
    for candidate in candidates:
        if not isinstance(candidate,dict) or not known_identity(candidate) or any(candidate.get(k)!=row.get(k) for k in keys):
            continue
        t=time(candidate.get("checkedAt"))
        if (not t or t>now or time(candidate.get("start"))!=start
            or candidate.get("kickoffConfirmed") is False or candidate.get("timeValid") is False
            or candidate.get("status") not in ("scheduled","live","completed")
            or not source_url(candidate.get("source"),host)):
            continue
        # A future venue/round observation cannot be used on a past as-of clock.
        if candidate["status"]=="completed" and not safe_final(candidate):
            continue
        proof=candidate.get("fieldEvidence")
        if proof is not None and not isinstance(proof,dict):
            continue
        eligible.append((candidate,t,proof or {}))
    def native_round_proof(r, proof):
        from volleyball_native_round_v673 import round_label
        p=proof.get("round")
        if not isinstance(p,dict) or r.get("provider") not in ("Scores24","Betapilive"):
            return None
        if p.get("basis") not in ("explicit_native_round_fields","explicit_numbered_native_stage_title"):
            return None
        if (p.get("basis")!=r.get("roundBasis") or p.get("provider")!=r["provider"]
            or p.get("source")!=r["source"] or r["source"]!=row["source"]
            or p.get("sourceMatchId")!=r["id"] or p.get("sourceTeamIds")!=list(map(str,ids(r)))
            or not time(p.get("checkedAt")) or time(p["checkedAt"])>time(r["checkedAt"])
            or round_label(r.get("round"))!=r.get("round")):
            return None
        return p

    def usable(key,r,proof):
        if key=="round" and str(r.get("roundBasis","")).startswith(("conflicting_","unsupported_")):
            return False
        return metadata_value(r.get(key)) and (key not in proof or (key=="round" and native_round_proof(r,proof)))

    # Check scope and metadata disagreement as a whole before filling anything.
    for key in METADATA_FIELDS:
        values={r[key].strip() for r,_,proof in eligible if usable(key,r,proof)}
        if metadata_value(row.get(key)):values.add(row[key].strip())
        if len(values)>1:return []
    recovered=[]
    for key in METADATA_FIELDS:
        if key=="round" and str(row.get("roundBasis","")).startswith(("conflicting_","unsupported_")):
            continue
        observations=[(r,t,proof) for r,t,proof in eligible if usable(key,r,proof)]
        if not observations:continue
        chosen,_,original= max(observations,key=lambda item:item[1])
        proof={"provider":chosen["provider"],"source":chosen["source"],"checkedAt":chosen["checkedAt"],
            "sourceMatchId":chosen["id"],"teamIds":list(ids(chosen)),
            "competition":chosen["competition"],"basis":"retained_exact_native_fixture_metadata"}
        native=native_round_proof(chosen,original) if key=="round" else None
        if native:
            proof=deepcopy(native)
        if fill_missing(row,key,chosen[key].strip(),proof):
            if native:row["roundBasis"]=native["basis"]
            recovered.append(key)
    return recovered


def retain_result_sets(row, candidates, now):
    prior_result = safe_final(row)
    if not prior_result or row.get("periodScoreConflict"):
        return False
    existing = row.get("periodScores")
    if existing in (None, []):
        existing = [[], []]
    if not isinstance(existing, list) or len(existing) != 2 or not all(isinstance(side, list) for side in existing):
        return False
    if any(len(side) > sum(prior_result) for side in existing):
        return False
    matches = []
    keys = ("id", "provider", "date", "aId", "bId", "a", "b", "competition", "country", "gender", "discipline")
    for candidate in candidates:
        if (any(row.get(k) != candidate.get(k) for k in keys) or safe_final(candidate) != prior_result or
            candidate.get("periodScoreConflict") or time(candidate.get("start")) != time(row.get("start")) or
            time(candidate["checkedAt"]) > now or not source_url(candidate.get("source"))):
            continue
        try:
            parts = verified_sets(candidate.get("periodScores"), *prior_result, "beach" if row["discipline"] == "beach" else "indoor")
        except ValueError:
            continue
        if parts:
            matches.append((tuple(parts), candidate))
    if len({seq for seq, _ in matches}) != 1:
        return False
    sequence, chosen = min(matches, key=lambda pair: time(pair[1]["checkedAt"]))
    sets = [side.copy() for side in existing]
    filled = []
    for i, side in enumerate(sets):
        for j, result in enumerate(sequence):
            n = result[i + 1]
            if j == len(side):
                side.append(str(n))
                filled.append([i, j + 1])
            elif side[j] in (None, ""):
                side[j] = str(n)
                filled.append([i, j + 1])
            elif str(side[j]) != str(n):
                return False
    evidence = row.get("fieldEvidence", {})
    if not filled or not isinstance(evidence, dict) or "periodScores" in evidence:
        return False
    row["periodScores"] = sets
    row.setdefault("fieldEvidence", {})["periodScores"] = {
        "provider": chosen["provider"], "source": chosen["source"], "checkedAt": chosen["checkedAt"],
        "sourceMatchId": chosen["id"], "teamIds": list(ids(row)), "basis": "retained_exact_ordered_regulation_sets",
        "filledSlots": filled,
    }
    return True


def reconcile_placeholders(docs, now):
    """Retire only unresolved ESPN slots superseded by an unambiguous confirmed slot."""
    by_id = defaultdict(list)
    for day, doc in docs.items():
        for row in doc["matches"]:
            if isinstance(row.get("id"), str) and row["id"].startswith("espn-volleyball-"):
                by_id[row["id"]].append((day, row))
    retired = []
    for rows in by_id.values():
        if len(rows) != 2:
            continue
        placeholders = [(day, row) for day, row in rows if ids(row) == ("-1", "-2") and
                        row.get("status") == "scheduled" and "TBD" in str(row.get("statusDetail", "")).upper()]
        assigned = [(day, row) for day, row in rows if valid_pair(row) and row.get("status") == "scheduled"]
        if len(placeholders) != 1 or len(assigned) != 1:
            continue
        old_day, old = placeholders[0]
        new_day, new = assigned[0]
        old_seen, new_seen, old_start, new_start = (time(r.get(k)) for r, k in
            ((old, "checkedAt"), (new, "checkedAt"), (old, "start"), (new, "start")))
        if (old_day == new_day or not all((old_seen, new_seen, old_start, new_start)) or not old_seen < new_seen <= now or
            old_start.astimezone(TH).date().isoformat() != old_day or new_start.astimezone(TH).date().isoformat() != new_day or
            old.get("date") != old_day or new.get("date") != new_day or not scoped_context(old) or
            abs(new_start - old_start) > timedelta(days=2) or scoped_context(old) != scoped_context(new) or
            any(old.get(k) for k in ("winner", "priceInfo")) or any(old.get("score") or []) or
            any(old.get("periodScores") or []) or new.get("kickoffConfirmed") is False or
            not source_url(new.get("source"), "www.espn.com")):
            continue
        evidence = {"id": new["id"], "original": old, "currentDate": new_day, "currentStart": new["start"],
                    "teamIds": list(ids(new)), "provider": "ESPN", "source": new["source"], "checkedAt": new["checkedAt"]}
        docs[old_day].setdefault("supersededBracketSlots", {})[old["id"]] = evidence
        docs[old_day]["matches"].remove(old)
        retired.append(evidence)
    return retired


def normalized_standing(standing, context, expected_id, now):
    if not isinstance(standing, dict) or standing.get("provider") != "ESPN" or standing.get("teamId") != expected_id:
        return None
    feed, season = context
    source = standing.get("source")
    if not source_url(source, "site.api.espn.com"):
        return None
    url = urlsplit(source)
    gender, league = NCAA[feed]
    checked = time(standing.get("checkedAt"))
    if (url.path != f"/apis/v2/sports/{feed}/standings" or parse_qs(url.query).get("season") != [str(season)] or
        not checked or checked > now or standing.get("seasonYear") != season or standing.get("league") != league or
        standing.get("gender") != gender or not present(standing.get("scope"))):
        return None
    result = {k: standing.get(k) for k in ("teamId", "name", "scope", "season", "seasonYear", "league", "provider", "source", "checkedAt", "gender")}
    fields = ("rank", "points", "wins", "losses")
    for field in fields:
        n = standing.get(field)
        if type(n) in (int, float) and 0 <= n < 1_000_000 and int(n) == n and (field != "rank" or n > 0):
            result[field] = int(n)
    views = standing.get("views")
    overall = views.get("overall") if isinstance(views, dict) else None
    if isinstance(overall, dict) and "wins" in result and "losses" in result:
        played = overall.get("played")
        if type(played) in (int, float) and played == result["wins"] + result["losses"]:
            result["views"] = {"overall": {"played": int(played), "wins": result["wins"], "losses": result["losses"]}}
    if not any(k in result for k in fields):
        return None
    result.update(tableKey=f"ESPN|{feed}|{season}", discipline="teams")
    return result


def standings_index(rows, now, retained=()):
    snapshots = {}
    conflicts = set()

    def add(s):
        if s:
            key = (s["tableKey"], s["scope"], s["teamId"], time(s["checkedAt"]))
            if snapshots.setdefault(key, s) != s:
                conflicts.add(key)

    for group in retained:
        parts = group["tableKey"].split("|")
        if len(parts) == 3 and parts[0] == "ESPN" and parts[1] in NCAA and parts[2].isdigit():
            for record in group["observations"]:
                add(normalized_standing(record, (parts[1], int(parts[2])), group["teamId"], now))
    for row in rows:
        context = scoped_context(row)
        standings = row.get("standings")
        if not context or not valid_pair(row) or not isinstance(standings, list) or len(standings) != 2:
            continue
        for side, standing in enumerate(standings):
            add(normalized_standing(standing, context, str(ids(row)[side]), now))
    index = defaultdict(list)
    for key, value in snapshots.items():
        if key not in conflicts:
            index[(key[0], key[2])].append(value)
    return index, len(conflicts)


def before_kickoff_table(row, index, now):
    context = scoped_context(row)
    cutoff = time(row.get("start"))
    if not known_identity(row) or not context or not cutoff or row.get("status") not in ("scheduled", "live", "completed"):
        return None
    feed, season = context
    key = f"ESPN|{feed}|{season}"
    sides = []
    for identity in ids(row):
        scopes = {}
        for s in index.get((key, str(identity)), []):
            seen = time(s["checkedAt"])
            if seen >= cutoff or seen > now:
                continue
            scopes[(s["scope"], seen)] = s
        sides.append(scopes)
    common = sides[0].keys() & sides[1].keys()
    if len({scope for scope, _ in common}) != 1:
        return None
    snapshot = max(common, key=lambda item: item[1])
    return [dict(side[snapshot], basis="retained_pre_kickoff_native_table") for side in sides]


def valid_win_loss(record):
    """Explicit integral W/L totals; reject inconsistent played/draw counts and views."""
    if not isinstance(record,dict):return False
    def count(v):
        return type(v) in (int,float) and 0<=v<1000000 and int(v)==v
    w,l=record.get("wins"),record.get("losses")
    if not count(w) or not count(l) or w+l>=1000000:return False
    views=record.get("views")
    if views is not None and not isinstance(views,dict):return False
    overall=views.get("overall") if isinstance(views,dict) else None
    if overall is not None and not isinstance(overall,dict):return False
    for v in (record,overall or {}):
        for k,expected in (("wins",w),("losses",l),("played",w+l),("draws",0)):
            n=v.get(k)
            if n is not None and (not count(n) or n!=expected):return False
    return True


def retained_native_rank_pair(row,candidates,now,*,metric="rank"):
    """Native same-fixture table only, with explicit league/season/group and pre-match time."""
    if metric not in ("rank","points","record"):raise ValueError("Unsupported standing metric")
    start=time(row.get("start"))
    if (not known_identity(row) or row.get("provider")!="Scores24" or row.get("gender") not in ("men","women")
        or row.get("discipline")!="teams" or not start or start.astimezone(TH).date().isoformat()!=row.get("date")
        or row.get("status") not in ("scheduled","live","completed") or row.get("kickoffConfirmed") is False
        or row.get("timeValid") is False):
        return None
    def context(r):
        contexts=set()
        for c in r.get("sourceContexts") or []:
            if not isinstance(c,dict):continue
            slug=c.get("leagueSlug")
            if (c.get("provider")=="Scores24" and c.get("tableEligible") is not False
                and isinstance(slug,str) and re.fullmatch(r"[A-Za-z0-9_-]+",slug)
                and c.get("tableKey")=="Scores24|volleyball|"+slug
                and c.get("leagueName")==r.get("competition")
                and c.get("teamIds")==list(map(str,ids(r)))):
                contexts.add(slug)
        return next(iter(contexts)) if len(contexts)==1 else None
    slug=context(row)
    if not slug:return None
    source="https://scores24.live/en/volleyball/l-"+slug+"/standings"
    keys=("id","provider","country","competition","gender","discipline","date","a","b","aId","bId")
    pairs=[]
    for c in candidates:
        if not isinstance(c,dict) or not known_identity(c) or any(c.get(k)!=row.get(k) for k in keys):continue
        if (time(c.get("start"))!=start or context(c)!=slug or c.get("kickoffConfirmed") is False
            or c.get("timeValid") is False or not time(c.get("checkedAt")) or time(c["checkedAt"])>now):continue
        raw=c.get("standings")
        if not isinstance(raw,list) or len(raw)!=2 or not all(isinstance(v,dict) for v in raw):continue
        p,q=raw
        fields=("provider","source","scope","season","gender","basis","checkedAt")
        if any(p.get(k)!=q.get(k) for k in fields):continue
        observed=time(p.get("checkedAt"))
        if not observed or not observed<start or observed>now:continue
        if (p.get("provider")!="Scores24" or p.get("source")!=source or p.get("basis")!="latest_verified_table"
            or p.get("gender")!=row["gender"] or not present(p.get("scope")) or not present(p.get("season"))
            or (present(row.get("season")) and row["season"]!=p["season"])):continue
        if any(v.get("teamId")!=str(tid) or v.get("volleyballStanding") is not True
               for v,tid in zip(raw,ids(row))):continue
        if metric=="record":
            if not all(valid_win_loss(v) for v in raw):continue
        elif any(type(v.get(metric)) not in (int,float) or not (0 if metric=="points" else 1)<=v[metric]<1000000
                 or int(v[metric])!=v[metric] for v in raw):continue
        if metric=="points":
            if any(v.get("unit")!="points" for v in raw):continue
            # An explicit overall value must agree with its native total.
            def compatible(v):
                views=v.get("views")
                overall=views.get("overall") if isinstance(views,dict) else None
                return not isinstance(overall,dict) or overall.get("points") is None or (
                    type(overall["points"]) in (int,float) and overall["points"]==v["points"])
            if not all(compatible(v) for v in raw):continue
        selected_fields=(*fields,"teamId")+ (("wins","losses") if metric=="record" else (metric,))+(("unit",) if metric=="points" else ())
        pairs.append((observed,[{k:v[k] for k in selected_fields} for v in raw]))
    if not pairs:return None
    if len({(p[0]["season"],p[0]["scope"]) for _,p in pairs})!=1:return None
    newest=max(t for t,_ in pairs)
    selected=[p for t,p in pairs if t==newest]
    return selected[0] if all(p==selected[0] for p in selected) else None

def cached_native_metric_pair(row, tables, now, *, metric):
    """Recover Scores24 ranks, league points or season W/L from an exact native table.

    Require an explicit fixture season and a common group. Do not infer
    league identity from team names or copy a table observed after kickoff.
    """
    from volleyball_provider_discovery_v656 import native_scope
    if metric not in ("rank", "points", "record"):
        raise ValueError("Unsupported cached standing metric")
    if not isinstance(tables, dict) or row.get("status") not in ("scheduled", "live", "completed"):
        return None, "unsupported_fixture_or_cache"
    slug = native_scope(row, row.get("date"), now)
    if not slug:
        return None, "unverified_native_scope"
    season = season_year_pair(row.get("season"))
    start = time(row.get("start"))
    if not season or start.astimezone(TH).year not in season:
        return None, "missing_explicit_fixture_season"
    table = tables.get("Scores24|volleyball|"+slug)
    if not isinstance(table, dict):
        return None, "missing_native_table"
    source = "https://scores24.live/en/volleyball/l-"+slug+"/standings"
    seen = time(table.get("checkedAt"))
    if (table.get("provider") != "Scores24" or table.get("sport") != "volleyball"
        or table.get("source") != source or table.get("leagueName") != row.get("competition")
        or table.get("gender") not in (None, row["gender"]) or table.get("notApplicable") is True):
        return None, "table_identity_mismatch"
    if not seen or seen > now or seen >= start or min(start, now)-seen > timedelta(hours=24):
        return None, "table_time_unverified_or_stale"
    records = table.get("rows")
    if not isinstance(records, list):
        return None, "invalid_table_rows"
    pair = []
    for tid in map(str, ids(row)):
        candidates = [v for v in records if isinstance(v, dict) and v.get("teamId") == tid]
        if not candidates:
            return None, "missing_exact_team"
        fields = ("provider", "source", "scope", "season", "gender", "basis", "checkedAt",
                  "teamId", "volleyballStanding")
        fields += ("wins", "losses") if metric == "record" else (metric,)
        if metric == "points":
            fields += ("unit",)
        for v in candidates:
            if (v.get("provider") != "Scores24" or v.get("source") != source
                or v.get("gender") != row["gender"] or v.get("basis") != "latest_verified_table"
                or v.get("volleyballStanding") is not True or not present(v.get("scope"))
                or season_year_pair(v.get("season")) != season or time(v.get("checkedAt")) != seen):
                return None, "invalid_native_team_"+metric
            if metric == "record":
                # Require explicit native season totals, not set counts or
                # a partial match-history sample. Zero is a valid count.
                if v.get("unit") not in ("points", "season_record") or not valid_win_loss(v):
                    return None, "invalid_native_team_record"
            elif type(v.get(metric)) is not int or not (1 if metric == "rank" else 0) <= v[metric] < 1000000:
                return None, "invalid_native_team_"+metric
            if metric == "points":
                if v.get("unit") != "points":
                    return None, "invalid_league_points_unit"
                views = v.get("views")
                if views is not None and not isinstance(views, dict):
                    return None, "invalid_league_points_view"
                overall = views.get("overall") if isinstance(views, dict) else None
                if overall is not None and not isinstance(overall, dict):
                    return None, "invalid_league_points_view"
                total = overall.get("points") if isinstance(overall, dict) else None
                if total is not None and (type(total) is not int or total != v["points"]):
                    return None, "conflicting_league_points"
        normalized = [{k: v[k] for k in fields} for v in candidates]
        if any(v != normalized[0] for v in normalized):
            return None, "ambiguous_native_team_"+metric
        pair.append(normalized[0])
    if any(pair[0][k] != pair[1][k] for k in ("scope", "season", "checkedAt")) or (metric == "rank" and pair[0]["rank"] == pair[1]["rank"]):
        return None, "incompatible_native_"+metric+"_pair"
    return pair, "verified_cached_pair"


def cached_native_rank_pair(row, tables, now):
    return cached_native_metric_pair(row, tables, now, metric="rank")


def cached_native_points_pair(row, tables, now):
    return cached_native_metric_pair(row, tables, now, metric="points")


def cached_native_record_pair(row, tables, now):
    return cached_native_metric_pair(row, tables, now, metric="record")


def recover_rank_pair(row,pair,now):
    """Fill only absent native rank fields; do not mix different table observations."""
    if not pair or len(pair)!=2 or not known_identity(row):return 0
    raw=row.get("standings")
    if raw is None or raw==[]:raw=[None,None]
    if not isinstance(raw,list) or len(raw)!=2 or any(v is not None and not isinstance(v,dict) for v in raw):return 0
    start=time(row.get("start"))
    fields=("provider","source","scope","season","gender","checkedAt")
    if not start or any(not isinstance(p,dict) or p.get("teamId")!=str(tid) or p.get("provider")!=row["provider"]
        or p.get("gender")!=row.get("gender") or not source_url(p.get("source")) or not time(p.get("checkedAt"))
        or not time(p["checkedAt"])<start or time(p["checkedAt"])>now
        or type(p.get("rank")) not in (int,float) or not 0<p["rank"]<1000000 or int(p["rank"])!=p["rank"]
        for p,tid in zip(pair,ids(row))):return 0
    if any(pair[0].get(k)!=pair[1].get(k) for k in fields):return 0
    if pair[0]["rank"]==pair[1]["rank"]:return 0
    if any(v and (any(v.get(k)!=p.get(k) for k in (*fields,"teamId"))
        or v.get("rank") not in (None,p["rank"])) for v,p in zip(raw,pair)):return 0
    out=deepcopy(raw);changed=0
    for i,p in enumerate(pair):
        if not out[i]:
            out[i]=deepcopy(p)
            # Keep only native rank and its scope, not unrelated recovered fields.
            out[i]={k:out[i][k] for k in (*fields,"teamId","rank") if k in out[i]}
            out[i]["basis"]="retained_pre_kickoff_native_rank"
            changed+=1
        elif out[i].get("rank") is None:
            out[i]["rank"]=p["rank"]
            out[i]["rankRecoveryBasis"]="retained_pre_kickoff_native_rank"
            changed+=1
    if changed:row["standings"]=out
    return changed


def recover_points_pair(row,pair,now):
    """Fill absent league points, including explicit zero, using the same snapshot."""
    if not pair or len(pair)!=2 or not known_identity(row) or row.get("provider")!="Scores24":
        return 0
    raw=row.get("standings")
    if raw is None or raw==[]:raw=[None,None]
    if not isinstance(raw,list) or len(raw)!=2 or any(v is not None and not isinstance(v,dict) for v in raw):return 0
    start=time(row.get("start"))
    fields=("provider","source","scope","season","gender","checkedAt")
    if not start or row.get("kickoffConfirmed") is False or row.get("timeValid") is False:return 0
    for p,tid in zip(pair,ids(row)):
        if (not isinstance(p,dict) or p.get("teamId")!=str(tid) or p.get("provider")!="Scores24"
            or p.get("gender")!=row.get("gender") or p.get("unit")!="points" or p.get("basis")!="latest_verified_table"
            or not source_url(p.get("source"),"scores24.live") or not present(p.get("season")) or not present(p.get("scope"))
            or not time(p.get("checkedAt")) or not time(p["checkedAt"])<start or time(p["checkedAt"])>now
            or type(p.get("points")) not in (int,float) or not 0<=p["points"]<1000000 or int(p["points"])!=p["points"]):
            return 0
    if any(pair[0].get(k)!=pair[1].get(k) for k in fields):return 0
    for v,p in zip(raw,pair):
        if not v:continue
        if any(v.get(k)!=p.get(k) for k in (*fields,"teamId")):return 0
        if v.get("basis") not in ("latest_verified_table","retained_pre_kickoff_native_rank","retained_pre_kickoff_native_points","retained_pre_kickoff_native_record"):return 0
        if v.get("unit") not in (None,"points","season_record"):return 0
        values=[v.get("points")]
        views=v.get("views")
        if views is not None and not isinstance(views,dict):return 0
        overall=views.get("overall") if isinstance(views,dict) else None
        if overall is not None and not isinstance(overall,dict):return 0
        if isinstance(overall,dict):values.append(overall.get("points"))
        if any(x is not None and (type(x) not in (int,float) or x!=p["points"]) for x in values):return 0
    out=deepcopy(raw);changed=0
    for i,p in enumerate(pair):
        if not out[i]:
            out[i]=deepcopy(p)
            out[i]["basis"]="retained_pre_kickoff_native_points"
            changed+=1
        elif out[i].get("points") is None:
            out[i]["points"]=p["points"]
            out[i]["unit"]="points"
            out[i]["pointsRecoveryBasis"]="retained_pre_kickoff_native_points"
            changed+=1
        # Mirror the validated total only into an existing overall view.
        views=out[i].get("views")
        overall=views.get("overall") if isinstance(views,dict) else None
        if isinstance(overall,dict) and overall.get("points") is None:
            overall["points"]=p["points"]
    if changed:row["standings"]=out
    return changed


def recover_win_loss_pair(row,pair,now):
    """Project verified season totals only. Never use a partial match archive as a full season."""
    if not isinstance(pair,list) or len(pair)!=2 or not known_identity(row):return 0
    provider=row.get("provider")
    if provider not in ("Scores24","ESPN") or row.get("discipline")!="teams" or row.get("gender") not in ("men","women"):
        return 0
    start=time(row.get("start"))
    if (not start or start.astimezone(TH).date().isoformat()!=row.get("date")
        or row.get("kickoffConfirmed") is False or row.get("timeValid") is False
        or row.get("status") not in ("scheduled","live","completed")):return 0
    fields=("provider","source","scope","season","gender","checkedAt")
    if provider=="ESPN":fields+=("seasonYear","league")
    for p,tid in zip(pair,ids(row)):
        if not isinstance(p,dict) or p.get("teamId")!=str(tid) or p.get("provider")!=provider or p.get("gender")!=row["gender"]:return 0
        observed=time(p.get("checkedAt"))
        if not observed or observed>=start or observed>now or not present(p.get("scope")) or not present(p.get("season")):return 0
        if not valid_win_loss(p):return 0
        if provider=="Scores24":
            if p.get("basis")!="latest_verified_table" or not source_url(p.get("source"),"scores24.live"):return 0
        else:
            context=scoped_context(row)
            if not context or p.get("basis")!="retained_pre_kickoff_native_table":return 0
            checked=normalized_standing(p,context,str(tid),now)
            if not checked or not valid_win_loss(checked):return 0
    if any(pair[0].get(k)!=pair[1].get(k) for k in fields):return 0
    raw=row.get("standings")
    if raw is None or raw==[]:raw=[None,None]
    if not isinstance(raw,list) or len(raw)!=2 or any(v is not None and not isinstance(v,dict) for v in raw):return 0
    for old,p in zip(raw,pair):
        if not old:continue
        if any(old.get(k)!=p.get(k) for k in (*fields,"teamId")):return 0
        if provider=="Scores24" and old.get("basis") not in (
            "latest_verified_table","retained_pre_kickoff_native_rank",
            "retained_pre_kickoff_native_points","retained_pre_kickoff_native_record"):
            return 0
        views=old.get("views")
        if views is not None and not isinstance(views,dict):return 0
        overall=views.get("overall") if isinstance(views,dict) else None
        if overall is not None and not isinstance(overall,dict):return 0
        for v in (old,overall or {}):
            for k,expected in (("wins",p["wins"]),("losses",p["losses"]),("played",p["wins"]+p["losses"]),("draws",0)):
                n=v.get(k)
                if n is not None and (type(n) not in (int,float) or n!=expected):return 0
    out=deepcopy(raw);changed=0
    for i,p in enumerate(pair):
        if not out[i]:
            out[i]={k:p[k] for k in (*fields,"teamId","wins","losses")}
            out[i]["basis"]="retained_pre_kickoff_native_record"
            changed+=2
        else:
            for k in ("wins","losses"):
                if out[i].get(k) is None:
                    out[i][k]=p[k]
                    changed+=1
                    out[i]["recordRecoveryBasis"]="retained_pre_kickoff_native_record"
            views=out[i].get("views")
            overall=views.get("overall") if isinstance(views,dict) else None
            if isinstance(overall,dict):
                for k in ("wins","losses"):
                    if overall.get(k) is None:overall[k]=p[k]
    if changed:row["standings"]=out
    return changed


def season_year_pair(value):
    """Normalize explicit season labels only; never infer a season from a date."""
    if not isinstance(value,str):return None
    m=re.fullmatch(r"(20[0-9]{2}|[0-9]{2})(?:[/\-](20[0-9]{2}|[0-9]{2}))?",value.strip())
    if not m:return None
    a=int(m[1]);a=a+2000 if a<100 else a
    b=int(m[2]) if m[2] else a
    if b<100:b+=2000
    return (a,b) if b in (a,a+1) else None

def native_previous_scores24(row,tables,now):
    """Read exact domestic league prior-season ranks from the existing cache."""
    empty=[None,None]
    if (not known_identity(row) or row.get("provider")!="Scores24" or row.get("gender") not in ("men","women")
        or row.get("discipline")!="teams" or row.get("kickoffConfirmed") is False or row.get("timeValid") is False):
        return empty
    kickoff=time(row.get("start"))
    if not kickoff or kickoff.astimezone(TH).date().isoformat()!=row.get("date"):return empty
    contexts=set()
    for c in row.get("sourceContexts") or []:
        if not isinstance(c,dict):continue
        slug=c.get("leagueSlug")
        if (c.get("provider")=="Scores24" and c.get("tableEligible") is not False
            and isinstance(slug,str) and re.fullmatch(r"[A-Za-z0-9_-]+",slug)
            and c.get("tableKey")=="Scores24|volleyball|"+slug
            and c.get("leagueName")==row.get("competition") and c.get("teamIds")==list(map(str,ids(row)))):
            contexts.add(slug)
    if len(contexts)!=1:return empty
    slug=next(iter(contexts));key="Scores24|volleyball|"+slug
    table=tables.get(key)
    if not isinstance(table,dict):return empty
    current=season_year_pair(table.get("currentSeason"));prior=season_year_pair(table.get("season"))
    if not current or prior!=tuple(v-1 for v in current):return empty
    if table.get("fixtureYears")!=[str(v) for v in (current if current[0]!=current[1] else current[:1])]:return empty
    if kickoff.astimezone(TH).year not in current:return empty
    observed=time(table.get("checkedAt"))
    if not observed or not observed<kickoff or observed>now:return empty
    source=table.get("source")
    if not source_url(source,"scores24.live"):return empty
    url=urlsplit(source)
    requested=parse_qs(url.query).get("season",[])
    if url.path!="/en/volleyball/l-"+slug+"/standings" or len(requested)!=1 or season_year_pair(requested[0])!=prior:return empty
    if present(row.get("season")) and season_year_pair(row["season"])!=current:return empty
    standings=row.get("standings")
    if not isinstance(standings,list) or len(standings)!=2:return empty
    positions=table.get("teams")
    if not isinstance(positions,dict):return empty
    result=[]
    for s,tid in zip(standings,ids(row)):
        tid=str(tid)
        at=time(s.get("checkedAt")) if isinstance(s,dict) else None
        if (not isinstance(s,dict) or s.get("provider")!="Scores24" or s.get("teamId")!=tid
            or s.get("source")!="https://scores24.live/en/volleyball/l-"+slug+"/standings"
            or s.get("gender")!=row["gender"] or season_year_pair(s.get("season"))!=current
            or s.get("basis") not in ("latest_verified_table","retained_pre_kickoff_native_rank")
            or not present(s.get("scope")) or not at or at>=kickoff or at>now):
            result.append(None);continue
        ranks=positions.get(tid)
        if (not isinstance(ranks,list) or len(ranks)!=1 or not isinstance(ranks[0],list) or len(ranks[0])!=2
            or type(ranks[0][0]) is not int or not 0<ranks[0][0]<1000000 or ranks[0][1]!=s["scope"]):
            result.append(None);continue
        result.append(dict(rank=ranks[0][0],scope=ranks[0][1],season=table["season"],source=source,
            checkedAt=table["checkedAt"],teamId=tid,tableKey=key,basis="verified_native_previous_season"))
    return result

def previous_table(row, current, tables, now):
    context = scoped_context(row)
    if not context or not current:
        return None
    feed, year = context
    first, _ = current
    table = tables.get(first["tableKey"], {})
    kickoff, observed, end = (time(v) for v in (row.get("start"), table.get("checkedAt"), table.get("end")))
    # Prior queue stores an ISO date without a timezone; require the whole day to have ended.
    if end is None and isinstance(table.get("end"),str) and re.fullmatch(r"20[0-9]{2}-[0-9]{2}-[0-9]{2}",table["end"]):
        end=time(table["end"]+"T23:59:59.999999+00:00")
    source = table.get("source")
    # ESPN's explicit season ID can end on Jan 1 UTC of the next year.
    if (not all((kickoff, observed, end)) or not end < observed < min(kickoff, now) or table.get("currentSeason") or
        table.get("season") != str(year - 1) or end.year not in (year - 1, year) or
        not source_url(source, "site.api.espn.com")):
        return None
    url = urlsplit(source)
    if url.path != f"/apis/v2/sports/{feed}/standings" or parse_qs(url.query).get("season") != [str(year - 1)]:
        return None
    positions = table.get("teams")
    if not isinstance(positions, dict):
        return None
    picked = []
    for identity in map(str, ids(row)):
        found = positions.get(identity)
        if not isinstance(found, list) or len(found) != 1 or not isinstance(found[0], list) or len(found[0]) != 2:
            picked.append(None)
            continue
        rank, scope = found[0]
        if type(rank) is not int or rank < 1 or scope != first["scope"]:
            picked.append(None)
            continue
        picked.append(dict(teamId=identity, rank=rank, scope=scope, season=table["season"], seasonYear=year-1,
                           checkedAt=table["checkedAt"], effectiveEnd=table["end"], provider="ESPN", source=source,
                           tableKey=first["tableKey"], basis="retained_pre_kickoff_previous_season"))
    return picked if any(picked) else None


def result_index(rows, now):
    fixtures = defaultdict(list)
    blocked = set()
    for row in rows:
        observed = time(row.get("checkedAt"))
        if row.get("sourceConflicts"):
            blocked.add((row.get("provider"), row.get("id")))
        if (row.get("gender") in ("men", "women") and observed and observed <= now and safe_final(row)
            and source_url(row.get("source")) and not (row.get("fieldEvidence") or {}).get("gender")):
            fixtures[(row["provider"], row["id"])].append(row)
    teams = defaultdict(list)
    for key, candidates in fixtures.items():
        signatures = {(fixture_scope(r), ids(r), time(r["start"]), r["gender"], safe_final(r)) for r in candidates}
        if key in blocked or len(signatures) != 1:
            continue
        best = min(candidates, key=lambda r: time(r["checkedAt"]))
        for side in ("a", "b"):
            teams[(*fixture_scope(best), best["gender"],
                   str(best[side+"Id"]), best[side])].append((best, side))
    return teams


def team_form(row, index, now):
    cutoff = time(row.get("start"))
    if (not known_identity(row) or not cutoff or row.get("kickoffConfirmed") is False or
        row.get("status") not in ("scheduled", "live", "completed") or row.get("gender") not in ("men", "women")):
        return None
    recovered = []
    for side in ("a", "b"):
        rows = index.get((*fixture_scope(row), row["gender"],
                          str(row[side+"Id"]), row[side]), [])
        rows = sorted(((r, s) for r, s in rows if r["id"] != row["id"] and time(r["start"]) < cutoff
                       and time(r["checkedAt"]) < cutoff and time(r["checkedAt"]) <= now),
                      key=lambda item: (time(item[0]["start"]), item[0]["id"]), reverse=True)
        # Native orientation in a neutral tournament is not a home/away result.
        scopes = {"overall": rows, "home": [item for item in rows if item[0].get("neutralSite") is False and item[1] == "a"],
                  "away": [item for item in rows if item[0].get("neutralSite") is False and item[1] == "b"], "competition": rows}
        if present(row.get("season")):
            scopes["season"] = [item for item in scopes["competition"] if item[0].get("season") == row["season"]]
        reports = {}
        for scope, items in scopes.items():
            values = []
            for r, s in items[:25]:
                own, opp = safe_final(r)
                if s == "b":
                    own, opp = opp, own
                values.append({"id": r["id"], "won": own > opp, "setsWon": own, "setsLost": opp,
                               "checkedAt": r["checkedAt"], "source": r["source"]})
            reports[scope] = {str(n): {"played": len(values[:n]), "wins": sum(p["won"] for p in values[:n]),
                 "losses": sum(not p["won"] for p in values[:n]), "setsWon": sum(p["setsWon"] for p in values[:n]),
                 "setsLost": sum(p["setsLost"] for p in values[:n])} for n in (5, 10, 15, 20, 25)}
        recovered.append({"scopes": reports, "observations": [dict(id=r["id"], checkedAt=r["checkedAt"], source=r["source"]) for r, _ in rows[:25]]})
    return recovered if any(side["scopes"]["overall"]["25"]["played"] for side in recovered) else None
