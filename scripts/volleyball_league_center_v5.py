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

def league_center(conn, season_id, now, *, window=5, side="overall", page=1, page_size=100, standing_source_id=None, phase=None, pool=None):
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
    for mid,start,status,hid,aid,h,a,hs,aws in conn.execute(query,(season_id,)):
        instant=stamp(start)
        r=dict(match_id=mid,start_bangkok=instant.astimezone(TH).isoformat() if instant else None,
               status=status,team_a_id=hid,team_b_id=aid,team_a=h,team_b=a,
               final_score=[hs,aws] if status=="completed" else None,round=latest_round(conn,mid,now))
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
    def paged(rows):
        offset=(page-1)*page_size
        return {"total":len(rows),"page":page,"rows":rows[offset:offset+page_size]}
    form=[]
    for t in season["observed_team_results"]:
        data=team_form(conn,t["team_id"],now,season_id=season_id,require_observation=True)
        if data:
            summary=data["windows"][side][str(window)]
            form.append({"team_id":t["team_id"],"team":t["name"],"missing_result_evidence":data["missing_result_evidence"],**summary})
    official=None
    if standing_source_id is not None:
        if phase is None or pool is None:
            raise ValueError("Explicit standings phase and pool required")
        official=standings(conn,season_id,standing_source_id,scope=side,phase=phase,pool=pool,cutoff=now)
    return {"version":"6.7","season":season["season"],"as_of":clock.isoformat(),
            "fixtures":paged(fixtures),"results":paged(results),"review":paged(review),
            "form":{"window":window,"side":side,"rows":form,"official_rank":None},
            "official_standings":official,"note":"Form requires authorized, reviewed final-score evidence before cutoff. Fixtures/results lists show current stored status, not historical point-in-time status. Home/away is nominal."}

def h2h(conn, team_a_id, team_b_id, now, *, season_id=None, competition_id=None):
    if type(team_a_id) is not int or type(team_b_id) is not int or min(team_a_id,team_b_id)<1 or team_a_id==team_b_id:
        raise ValueError("Distinct team IDs required")
    return {"team_a":team_form(conn,team_a_id,now,season_id=season_id,competition_id=competition_id,opponent_id=team_b_id,require_observation=True),
            "team_b":team_form(conn,team_b_id,now,season_id=season_id,competition_id=competition_id,opponent_id=team_a_id,require_observation=True),
            "note":"H2H uses nominal home and away sides from stored records."}
