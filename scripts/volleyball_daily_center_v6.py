"""Read-only canonical daily board. No writes to existing public daily archives."""
from datetime import date, datetime, timedelta, timezone
from volleyball_database_center import _rows
from volleyball_source_integration_v2 import _stamp, _id, _source
from volleyball_official_standings_v6 import prematch_pair
from volleyball_team_form_v4 import team_form
from volleyball_priority_mapping_v6 import mapping
from volleyball_archive_import_v3 import verified_sets

TH=timezone(timedelta(hours=7))
WINDOWS=(5,10,15,20,25)

def daily(conn,day,now,*,days=1,country=None,gender=None,competition_id=None,
          season_id=None,window=5,side="overall",standing_source_id=None,phase=None,pool=None,
          upcoming=False,page=1,page_size=50):
    if not isinstance(day,str) or date.fromisoformat(day).isoformat()!=day:raise ValueError("Invalid day")
    if type(days) is not int or not 1<=days<=31 or type(upcoming) is not bool:raise ValueError("Invalid date range")
    if type(window) is not int or window not in WINDOWS or side not in ("overall","home","away"):raise ValueError("Invalid form filter")
    if gender not in (None,"M","W"):raise ValueError("Invalid gender")
    if type(page) is not int or not 1<=page<=100000 or type(page_size) is not int or not 1<=page_size<=100:raise ValueError("Invalid pagination")
    clock=_stamp(now)
    start=datetime.combine(date.fromisoformat(day),datetime.min.time(),TH)
    end=start+timedelta(days=days)
    clauses=["c.discipline='indoor'"];params=[]
    for col,val in (("c.country",country),("c.gender",gender),("c.id",competition_id),("s.id",season_id)):
        if val is not None:
            if col.endswith(".id"):_id(val)
            clauses.append(col+"=?");params.append(val)
    if upcoming:clauses.append("m.status='scheduled'")
    # Exact timezone-aware predicate in SQLite prevents materializing historical fixtures in Python.
    def utc_key(value):
        try:return _stamp(value).isoformat(timespec="microseconds")
        except (TypeError,ValueError,AttributeError,OverflowError):return None
    conn.create_function("vb6_utc_key",1,utc_key,deterministic=True)
    scope=" AND ".join(clauses)
    undated=conn.execute("SELECT count(*) FROM vb2_matches m JOIN vb2_seasons s ON s.id=m.season_id JOIN vb2_competitions c ON c.id=s.competition_id JOIN vb2_teams h ON h.id=m.home_id JOIN vb2_teams a ON a.id=m.away_id WHERE "+scope+" AND vb6_utc_key(m.start_utc) IS NULL",params).fetchone()[0]
    lower=max(start,clock) if upcoming else start
    clauses.extend(["vb6_utc_key(m.start_utc)>=?","vb6_utc_key(m.start_utc)<?"])
    params.extend([utc_key(lower.isoformat()),utc_key(end.isoformat())])
    records=_rows(conn,"""SELECT m.*,s.label AS season,c.id AS competition_id,c.name AS league,c.country,c.gender,
        h.name AS team_a,a.name AS team_b,h.gender AS hg,a.gender AS ag,h.discipline AS hd,a.discipline AS ad
        FROM vb2_matches m JOIN vb2_seasons s ON s.id=m.season_id JOIN vb2_competitions c ON c.id=s.competition_id
        JOIN vb2_teams h ON h.id=m.home_id JOIN vb2_teams a ON a.id=m.away_id WHERE """+" AND ".join(clauses),params)
    matches=[]
    for r in records:
        try:t=_stamp(r["start_utc"])
        except (TypeError,ValueError,AttributeError,OverflowError):continue
        if start<=t<end and (not upcoming or t>=clock):matches.append((t,r))
    matches.sort(key=lambda v:(v[0],v[1]["id"]))
    groups={}
    for t,r in matches:
        key=(r["country"],r["competition_id"],r["gender"])
        g=groups.setdefault(key,{"country":r["country"],"league":r["league"],"gender":r["gender"],"matches":0,"first":t.astimezone(TH).isoformat(),"last":None})
        g["matches"]+=1;g["last"]=t.astimezone(TH).isoformat()
    source_scopes={}
    if standing_source_id is not None:
        _source(conn,standing_source_id)
        if not competition_id or not season_id or not phase or not pool:raise ValueError("Standings require explicit league, season, phase and pool")
        for l in mapping(conn)["rows"]:
            if l["state"]=="bound" and l["candidate_id"]==competition_id:
                for b in l["approved_bindings"]:
                    if b["sourceId"]==standing_source_id:
                        for s in l["seasons"]:source_scopes[s["id"]]=True
        if season_id not in source_scopes:raise PermissionError("Standings source/season not approved")
    tables={r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    output=[];cache={}
    def compact(f,scope):
        if not f:return None
        v=f["windows"][scope][str(window)]
        return {k:v[k] for k in ("played","wins","losses","win_rate_percent","form","full_window")} if v["played"] else None
    def form(tid,cutoff,sid,opponent=None):
        key=(tid,cutoff,sid,opponent)
        if key not in cache:cache[key]=team_form(conn,tid,cutoff,season_id=sid,opponent_id=opponent,require_observation=True,compact_window=window)
        return cache[key]
    offset=(page-1)*page_size
    for t,r in matches[offset:offset+page_size]:
        cutoff=min(t,clock).isoformat()
        row={"id":r["id"],"date":t.astimezone(TH).date().isoformat(),"time":t.astimezone(TH).strftime("%H:%M"),
            "country":r["country"],"league":r["league"],"season":r["season"],"gender":r["gender"],"team_a":r["team_a"],"team_b":r["team_b"],
            "status":r["status"],"rank_a":None,"rank_b":None,"previous_rank_a":None,"previous_rank_b":None,
            "points_a":None,"points_b":None,"wins_a":None,"wins_b":None,"losses_a":None,"losses_b":None,
            "form_a":None,"form_b":None,"h2h":None,"score":None,"set_scores":None,"standing_snapshot_id":None}
        valid_scope=r["hg"]==r["ag"]==r["gender"] and r["hd"]==r["ad"]=="indoor"
        if valid_scope:
            if standing_source_id is not None and r["season_id"] in source_scopes:
                pair=prematch_pair(conn,r["id"],standing_source_id,phase=phase,pool=pool,now=now)
                if pair:
                    for suffix,team in (("a",pair["team_a"]),("b",pair["team_b"])):
                        for k in ("rank","previous_rank","points","wins","losses"):row[k+"_"+suffix]=team[k]
                    row["standing_snapshot_id"]=pair["snapshot"]["id"]
            # Individual form filters are relative to each team; H2H side relative to A.
            for suffix,tid in (("a",r["home_id"]),("b",r["away_id"])):
                row["form_"+suffix]=compact(form(tid,cutoff,r["season_id"]),side)
            row["h2h"]=compact(form(r["home_id"],cutoff,r["season_id"],r["away_id"]),side)
            h,a=r["home_sets"],r["away_sets"]
            if r["status"]=="completed" and t<=clock and type(h) is int and type(a) is int and max(h,a)==3 and 0<=min(h,a)<3:
                # Current stored result, not a historical as-of reconstruction.
                row["score"]=f"{h}:{a}"
                raw=list(conn.execute("SELECT set_no,home_points,away_points FROM vb2_set_scores WHERE match_id=? ORDER BY set_no",(r["id"],)))
                try:
                    if [v[0] for v in raw]==list(range(1,h+a+1)):
                        parts=verified_sets([[v[1] for v in raw],[v[2] for v in raw]],h,a,"indoor")
                        if parts:row["set_scores"]=" / ".join(f"{x}:{y}" for _,x,y in parts)
                except ValueError:pass
        output.append(row)
    counts={}
    for k in ("rank_a","rank_b","previous_rank_a","previous_rank_b","points_a","points_b","wins_a","wins_b","losses_a","losses_b","form_a","form_b","h2h","score","set_scores"):
        applicable=[r for r in output if k not in ("score","set_scores") or r["status"]=="completed"]
        n=len(applicable);a=sum(r[k] is not None for r in applicable)
        counts[k]={"available":a,"applicable":n,"percent":round(100*a/n,2) if n else None,"additional_needed":max(0,(9*n+9)//10-a)}
    return {"version":"6.18","date":day,"days":days,"total":len(matches),"page":page,"page_size":page_size,
            "undated_in_filter":undated,"groups":list(groups.values()),"rows":output,"page_coverage":counts,
            "note":"Stored VB2 fixtures only. Form uses reviewed results before kickoff; standings require explicit season/source/phase/pool. Previous rank means previous snapshot, not previous season. Scores are current stored results. Coverage is selected page only; no odds imported."}
