"""Season center for Volleyball Database V2. No provider requests.

Observed results are not official league standings. Different phases and
competition-specific tie-break rules may apply.
"""
from datetime import date, datetime, timezone, timedelta
from volleyball_database_center import _rows, match_detail

BANGKOK = timezone(timedelta(hours=7))

def _id(value):
    if type(value) is not int or value < 1:
        raise ValueError("Positive integer ID required")
    return value

def _day(value):
    if not isinstance(value, str) or date.fromisoformat(value).isoformat() != value:
        raise ValueError("Use YYYY-MM-DD")
    return date.fromisoformat(value)

def _local_day(value):
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            return None
        return parsed.astimezone(BANGKOK).date().isoformat()
    except (ValueError, TypeError, OverflowError, AttributeError):
        return None

def competition_profile(conn, competition_id):
    _id(competition_id)
    rows = _rows(conn, "SELECT * FROM vb2_competitions WHERE id=?", (competition_id,))
    if not rows:
        return None
    seasons = _rows(conn, """
        SELECT s.id,s.label,count(m.id) AS matches,
          count(CASE WHEN m.status='completed' THEN 1 END) AS completed,
          count(CASE WHEN m.status='scheduled' THEN 1 END) AS scheduled
        FROM vb2_seasons s LEFT JOIN vb2_matches m ON m.season_id=s.id
        WHERE s.competition_id=? GROUP BY s.id,s.label
        ORDER BY s.label DESC,s.id
    """, (competition_id,))
    return {"competition":rows[0],"seasons":seasons,"champions_verified":None}

def _match_rows(conn, season_id):
    return _rows(conn, """
        SELECT m.*,h.name AS home_team,a.name AS away_team,
          h.gender AS home_gender,a.gender AS away_gender,
          h.discipline AS home_discipline,a.discipline AS away_discipline
        FROM vb2_matches m JOIN vb2_teams h ON h.id=m.home_id
          JOIN vb2_teams a ON a.id=m.away_id WHERE m.season_id=?
        ORDER BY m.start_utc IS NULL,m.start_utc,m.id
    """, (season_id,))

def _valid_total(row, season):
    target = 3 if season["discipline"] == "indoor" else 2
    h,a = row["home_sets"],row["away_sets"]
    return (row["home_gender"] == row["away_gender"] == season["gender"]
            and row["home_discipline"] == row["away_discipline"] == season["discipline"]
            and type(h) is int and type(a) is int
            and max(h,a)==target and 0<=min(h,a)<target)

def season_center(conn, season_id):
    """Return participant inventory, observed results and Bangkok daily counts."""
    _id(season_id)
    seasons = _rows(conn, """
        SELECT s.id,s.label,s.competition_id,c.name AS competition,
          c.gender,c.discipline,c.country FROM vb2_seasons s
          JOIN vb2_competitions c ON c.id=s.competition_id WHERE s.id=?
    """, (season_id,))
    if not seasons:
        return None
    season=seasons[0]
    teams={}
    def team(tid,name):
        if tid not in teams:
            teams[tid]={"team_id":tid,"name":name,"played":0,"wins":0,
                       "losses":0,"sets_for":0,"sets_against":0,
                       "unclassified_completed":0,"win_rate_percent":None}
        return teams[tid]
    for r in conn.execute("""SELECT DISTINCT t.id,t.name FROM vb2_rosters r
        JOIN vb2_teams t ON t.id=r.team_id WHERE r.season_id=?""",(season_id,)):
        team(*r)
    daily={}
    statuses={}
    excluded=0
    classified=0
    undated=0
    for row in _match_rows(conn,season_id):
        h=team(row["home_id"],row["home_team"])
        a=team(row["away_id"],row["away_team"])
        status=row["status"]
        statuses[status]=statuses.get(status,0)+1
        day=_local_day(row["start_utc"])
        if day is None:
            undated+=1
        else:
            counts=daily.setdefault(day,{"date":day,"matches":0,"completed":0})
            counts["matches"]+=1
            counts["completed"]+=int(status=="completed")
        if status!="completed":
            continue
        if not _valid_total(row,season):
            excluded+=1
            h["unclassified_completed"]+=1
            a["unclassified_completed"]+=1
            continue
        classified+=1
        hs,as_=row["home_sets"],row["away_sets"]
        for t,sc,opp in ((h,hs,as_),(a,as_,hs)):
            t["played"]+=1
            t["wins" if sc>opp else "losses"]+=1
            t["sets_for"]+=sc
            t["sets_against"]+=opp
    for t in teams.values():
        if t["played"]:
            t["win_rate_percent"]=round(100*t["wins"]/t["played"],2)
    return {"season":season,"status_counts":statuses,"classified_completed":classified,
            "unclassified_completed":excluded,"undated_matches":undated,
            "participant_count":len(teams),
            "observed_team_results":sorted(teams.values(),key=lambda t:(t["name"].casefold(),t["team_id"])),
            "daily_counts_bangkok":[daily[k] for k in sorted(daily)],
            "official_standings":None,"champion":None,
            "result_note":"Observed indoor BO5 / beach BO3 totals only; not official standings or confirmed participants."}

def season_matches(conn,season_id,date_from=None,date_to=None,status=None,page=1,page_size=50):
    _id(season_id)
    if type(page) is not int or not 1<=page<=100000 or type(page_size) is not int or not 1<=page_size<=200:
        raise ValueError("Invalid pagination")
    lo=_day(date_from).isoformat() if date_from is not None else None
    hi=_day(date_to).isoformat() if date_to is not None else None
    if lo and hi and lo>hi:
        raise ValueError("Invalid date range")
    if status is not None and status not in ("scheduled","live","completed","postponed","cancelled","unknown"):
        raise ValueError("Invalid status")
    rows=[]
    for r in _match_rows(conn,season_id):
        day=_local_day(r["start_utc"])
        if status is not None and r["status"]!=status:
            continue
        if (lo and (day is None or day<lo)) or (hi and (day is None or day>hi)):
            continue
        rows.append({**r,"date_bangkok":day})
    offset=(page-1)*page_size
    result=rows[offset:offset+page_size]
    for r in result:
        r["sets"]=match_detail(conn,r["id"])["sets"]
    return {"season_id":season_id,"total":len(rows),"page":page,"page_size":page_size,"rows":result}
