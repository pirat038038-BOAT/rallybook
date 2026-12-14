"""League Center read model for existing canonical VB2 database; no provider calls."""
from datetime import datetime, timezone, timedelta
from volleyball_team_form_v4 import team_form
from volleyball_season_center_v2 import season_center
from volleyball_season_round_v6 import latest_round
from volleyball_official_standings_v6 import standings

WINDOWS=(5,10,15,20,25,"all")
TH=timezone(timedelta(hours=7))

def stamp(v):
    try:
        t=datetime.fromisoformat(v.replace("Z","+00:00"))
        return t if t.utcoffset() is not None else None
    except (TypeError,ValueError,AttributeError,OverflowError):
        return None

def league_center(conn, season_id, now, *, window=5, side="overall", page=1, page_size=100, standing_source_id=None, phase=None, pool=None, view=None):
    if view not in (None,"fixtures","results","review","form","standings"):raise ValueError("Invalid view")
    clock=stamp(now)
    if not clock or type(season_id) is not int or season_id<1 or window not in WINDOWS or side not in ("overall","home","away"):
        raise ValueError("Invalid league query")
    if type(page) is not int or page<1 or type(page_size) is not int or not 1<=page_size<=200:
        raise ValueError("Invalid pagination")
    season=season_center(conn,season_id)
    if season is None:return None
    fixtures=[];results=[];review=[]
    query="""SELECT m.id,m.start_utc,m.status,m.home_id,m.away_id,h.name,a.name,m.home_sets,m.away_sets
             FROM vb2_matches m JOIN vb2_teams h ON h.id=m.home_id
             JOIN vb2_teams a ON a.id=m.away_id WHERE m.season_id=?"""
    for mid,start,status,hid,aid,h,a,hs,aws in (conn.execute(query,(season_id,)) if view not in ("form","standings") else ()):
        instant=stamp(start)
        r=dict(match_id=mid,start_bangkok=instant.astimezone(TH).isoformat() if instant else None,
               status=status,team_a_id=hid,team_b_id=aid,team_a=h,team_b=a,
               final_score=[hs,aws] if status=="completed" else None,round=None)
        if not instant:
            review.append(r)
        elif status=="scheduled" and instant>=clock:
            fixtures.append(r)
        elif status=="completed" and instant<=clock:
            results.append(r)
        else:
            review.append(r)
    fixtures.sort(key=lambda r:(r["start_bangkok"],r["match_id"]))
    results.sort(key=lambda r:(r["start_bangkok"],r["match_id"]),reverse=True)
    def paged(rows,kind):
        offset=(page-1)*page_size
        selected=rows[offset:offset+page_size] if view in (None,kind) else []
        for row in selected:row["round"]=latest_round(conn,row["match_id"],now)
        return {"total":len(rows),"page":page,"rows":selected}
    form=[]
    for t in (season["observed_team_results"] if view in (None,"form") else []):
        data=team_form(conn,t["team_id"],now,season_id=season_id,require_observation=True,compact_window=window if view=="form" else None)
        if data:
            summary=data["windows"][side][str(window)]
            form.append({"team_id":t["team_id"],"team":t["name"],"missing_result_evidence":data["missing_result_evidence"],**summary})
    official=None
    if standing_source_id is not None:
        if phase is None or pool is None:
            raise ValueError("Explicit standings phase and pool required")
        official=standings(conn,season_id,standing_source_id,scope=side,phase=phase,pool=pool,cutoff=now)
    return {"version":"6.18","view":view,"season":season["season"],"as_of":clock.isoformat(),
            "fixtures":paged(fixtures,"fixtures"),"results":paged(results,"results"),"review":paged(review,"review"),
            "form":{"window":window,"side":side,"rows":form,"official_rank":None},
            "official_standings":official,"note":"Form requires authorized, reviewed final-score evidence before cutoff. Fixtures/results lists show current stored status, not historical point-in-time status. Home/away is nominal."}

def h2h(conn, team_a_id, team_b_id, now, *, season_id=None, competition_id=None,
        window=5, side="overall", page=1, page_size=25):
    """Compare the exact same meetings, with venue filters relative to team A."""
    if type(team_a_id) is not int or type(team_b_id) is not int or min(team_a_id,team_b_id)<1 or team_a_id==team_b_id:
        raise ValueError("Distinct team IDs required")
    if window not in WINDOWS or side not in ("overall","home","away"):
        raise ValueError("Invalid H2H window or side")
    if type(page) is not int or page<1 or type(page_size) is not int or not 1<=page_size<=200:
        raise ValueError("Invalid pagination")
    b_side={"overall":"overall","home":"away","away":"home"}[side]
    conn.execute("SAVEPOINT vb69_h2h")
    try:
        teams=conn.execute("SELECT id,gender,discipline FROM vb2_teams WHERE id IN (?,?)",(team_a_id,team_b_id)).fetchall()
        if len(teams)!=2 or tuple(teams[0][1:])!=tuple(teams[1][1:]):
            raise ValueError("Teams must exist and share gender and discipline")
        a=team_form(conn,team_a_id,now,season_id=season_id,competition_id=competition_id,
            opponent_id=team_b_id,require_observation=True,history_side=side,history_page=page,history_page_size=page_size)
        b=team_form(conn,team_b_id,now,season_id=season_id,competition_id=competition_id,
            opponent_id=team_a_id,require_observation=True,history_side=b_side,history_page=page,history_page_size=page_size)
        x,y=a["windows"][side][str(window)],b["windows"][b_side][str(window)]
        if (x["match_ids"]!=y["match_ids"] or x["wins"]!=y["losses"] or x["losses"]!=y["wins"]
                or x["sets_for"]!=y["sets_against"] or x["sets_against"]!=y["sets_for"]):
            raise ValueError("H2H sample or result conflict")
        limit=max(0,x["played"]-(page-1)*page_size)
        ar=a["history"]["rows"][:limit]
        br=b["history"]["rows"][:limit]
        if len(ar)!=len(br):raise ValueError("History size mismatch")
        history=[]
        for u,v in zip(ar,br):
            if u["match_id"]!=v["match_id"] or u["sets_for"]!=v["sets_against"] or u["sets_against"]!=v["sets_for"]:
                raise ValueError("History orientation mismatch")
            us,vs=u["set_scores"],v["set_scores"]
            scores=None
            if us is not None and vs is not None and len(us)==len(vs) and all(
                p["set_no"]==q["set_no"] and p["points_for"]==q["points_against"] and p["points_against"]==q["points_for"]
                for p,q in zip(us,vs)):
                scores=[{"set_no":p["set_no"],"points_a":p["points_for"],"points_b":p["points_against"]} for p in us]
            history.append({"match_id":u["match_id"],"start_bangkok":stamp(u["start_utc"]).astimezone(TH).isoformat(),
                "competition":u["competition"],"season_id":u["season_id"],"team_a_side":u["venue_side"],
                "score_a":u["sets_for"],"score_b":u["sets_against"],"winner_id":team_a_id if u["win"] else team_b_id,
                "set_scores":scores})
        return {"version":"6.9","team_a":a,"team_b":b,"comparison":{"window":window,
                "side_a":side,"side_b":b_side,"team_a":x,"team_b":y},
                "history":{"total":x["played"],"page":page,"page_size":page_size,"rows":history},
                "note":"Both teams use identical observed meetings. Home/away is relative to team A and nominal, not verified venue. Missing matches are not estimated."}
    finally:
        conn.execute("RELEASE vb69_h2h")
