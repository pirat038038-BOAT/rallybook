"""Read-only preview of licensed Volleybox pre-match league table candidates.
No fixture writes, no network access and no publication. Exact reviewed local
match/team bindings are required. Never treat a current table as a prior-season
final ranking or combine different observation times.
"""
from collections import Counter
from copy import deepcopy
from volleyball_source_integration_v2 import resolve, _source, _stamp
from volleyball_volleybox_standings import latest_table
from volleyball_volleybox_enrichment import BIND, text, valid_id, TZ

METRICS=("rank","points","wins","losses")

def preview(conn,source_id,document,manifest,now):
    return _evaluate(conn,source_id,document,manifest,now,False)[1]

def enrich_private(conn,source_id,document,manifest,now):
    """Return a separate private in-memory snapshot, never publish or write."""
    return _evaluate(conn,source_id,document,manifest,now,True)

def _evaluate(conn,source_id,document,manifest,now,fill):
    clock=_stamp(now)
    _source(conn,source_id)
    source=conn.execute("SELECT name,import_permission FROM vb2_sources WHERE id=?",(source_id,)).fetchone()
    if tuple(source)!=("Volleybox","licensed"):raise PermissionError("Licensed Volleybox source required")
    if not isinstance(document,dict) or document.get("sport")!="volleyball" or not isinstance(document.get("matches"),list):
        raise ValueError("Expected volleyball daily snapshot")
    if not isinstance(manifest,dict) or not isinstance(manifest.get("permission"),dict):raise ValueError("Expected reviewed private preview manifest")
    grant=manifest["permission"]
    if grant.get("privateUse") is not True or not text(grant.get("reference"),500) or not text(grant.get("reviewer"),120) or not _stamp(grant["reviewedAt"])<=clock<=_stamp(grant["expiresAt"]):
        raise PermissionError("Active private-use permission required")
    if fill and (grant.get("durableStorage") is not True or grant.get("standings") is not True):
        raise PermissionError("Explicit standings storage permission required")
    if fill:document=deepcopy(document)
    bindings=manifest.get("fixtures")
    if not isinstance(bindings,list) or not 1<=len(bindings)<=5000 or not all(isinstance(x,dict) and isinstance(x.get("binding"),dict) and text(x["binding"].get("id")) and text(x.get("externalMatchId")) and text(x.get("externalSeasonId")) and text(x.get("scope")) for x in bindings):
        raise ValueError("Bounded reviewed fixture bindings required")
    if len({x["binding"]["id"] for x in bindings})!=len(bindings) or len({x["externalMatchId"] for x in bindings})!=len(bindings):raise ValueError("Duplicate binding")
    counts=Counter(r["id"] for r in document["matches"] if isinstance(r,dict) and isinstance(r.get("id"),str))
    rows={r["id"]:r for r in document["matches"] if isinstance(r,dict) and isinstance(r.get("id"),str) and counts[r["id"]]==1}
    candidates=Counter();rejected=Counter();matched=0
    for item in bindings:
        b=item["binding"];r=rows.get(b["id"])
        if not r or any(k not in b or b[k]!=r.get(k) for k in BIND) or not all(text(r.get(k)) for k in ("id","provider","source","a","b","competition","country")) or not all(valid_id(r.get(k)) for k in ("aId","bId")) or str(r["aId"])==str(r["bId"]):
            rejected["identity_mismatch"]+=1;continue
        if r.get("sourceConflicts") or r.get("kickoffConfirmed") is False or r.get("timeValid") is False or r.get("status") not in ("scheduled","live","completed") or r.get("discipline") not in ("teams","indoor") or r.get("gender") not in ("men","women"):
            rejected["scope_or_status_mismatch"]+=1;continue
        try:
            kickoff=_stamp(r["start"]);observed=_stamp(r["checkedAt"])
        except (KeyError,ValueError,TypeError,AttributeError):
            rejected["invalid_time"]+=1;continue
        if observed>clock or kickoff.astimezone(TZ).date().isoformat()!=r.get("date") or r["date"]!=document.get("date"):
            rejected["invalid_time"]+=1;continue
        mid=resolve(conn,source_id,"match",item["externalMatchId"])
        sid=resolve(conn,source_id,"season",item["externalSeasonId"])
        local_source=conn.execute("SELECT id FROM vb2_sources WHERE name=?",(r["provider"],)).fetchone()
        if mid is None or sid is None or local_source is None:
            rejected["unreviewed_binding"]+=1;continue
        try:
            local_mid=resolve(conn,local_source[0],"match",r["id"])
            team_ids=tuple(resolve(conn,local_source[0],"team",str(r[k])) for k in ("aId","bId"))
        except PermissionError:
            rejected["unreviewed_binding"]+=1;continue
        canonical=conn.execute("""SELECT m.season_id,m.home_id,m.away_id,m.start_utc,c.gender,c.discipline
            FROM vb2_matches m JOIN vb2_seasons s ON s.id=m.season_id JOIN vb2_competitions c ON c.id=s.competition_id WHERE m.id=?""",(mid,)).fetchone()
        if not canonical or local_mid!=mid or None in team_ids or tuple(canonical[:3])!=(sid,*team_ids) or _stamp(canonical[3])!=kickoff or tuple(canonical[4:])!=({"men":"M","women":"W"}[r["gender"]],"indoor"):
            rejected["canonical_scope_mismatch"]+=1;continue
        cutoff=min(clock,observed,kickoff)
        table=latest_table(conn,source_id,sid,item["scope"],cutoff.isoformat())
        if not table:
            rejected["no_prematch_observation"]+=1;continue
        existing=r.get("standings")
        if existing is not None and (not isinstance(existing,list) or len(existing)!=2 or any(x is not None and not isinstance(x,dict) for x in existing)):
            rejected["invalid_existing_standings"]+=1;continue
        matched+=1
        table_rows={x["teamId"]:x for x in table["rows"]}
        for i,tid in enumerate(team_ids):
            # Do not mix values into an existing table observation, even if
            # a different provider's partial record is missing metrics.
            if existing and existing[i]:continue
            entry=table_rows.get(tid)
            if not entry:continue
            metrics={k:entry[k] for k in METRICS if entry[k] is not None}
            for k in metrics:candidates[k+"AB"[i]]+=1
            if fill and metrics:
                # Private-only representation; retain one whole observation.
                # Never change the daily row's checkedAt or claim a live table.
                if r.get("standings") is None:r["standings"]=[None,None]
                r["standings"][i]={**metrics,"provider":"Volleybox","source":table["sourceUrl"],
                    "checkedAt":table["observedAt"],"basis":"licensed_private_prematch_table",
                    "teamId":r[("aId","bId")[i]],"seasonId":sid,"tableScope":item["scope"]}
    report={"scope":"private_prematch_enriched_copy" if fill else "private_prematch_candidate_counts_only","matchedFixtures":matched,"reviewedFixtures":len(bindings),"candidateFields":dict(candidates),"rejected":dict(rejected)}
    return document,report
