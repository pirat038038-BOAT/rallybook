"""Player and team profile queries for the isolated Volleyball Database V2.

Roster membership is NOT evidence that an individual played a match.
Never infer individual statistics from team results.
"""
from volleyball_database_center import _rows, search

def _id(value):
    if type(value) is not int or value < 1:
        raise ValueError("ID must be a positive integer")
    return value

def _paging(page, page_size):
    if type(page) is not int or not 1 <= page <= 100000:
        raise ValueError("Invalid page")
    if type(page_size) is not int or not 1 <= page_size <= 200:
        raise ValueError("Invalid page_size")
    return page_size, (page-1)*page_size

def _page(conn, select, source, where, params, order, page, page_size):
    limit, offset = _paging(page, page_size)
    total = conn.execute("SELECT count(*) FROM "+source+" WHERE "+where,params).fetchone()[0]
    rows = _rows(conn,"SELECT "+select+" FROM "+source+" WHERE "+where+" ORDER BY "+order+" LIMIT ? OFFSET ?",(*params,limit,offset))
    return {"total":total,"page":page,"page_size":page_size,"rows":rows}

def player_profile(conn, person_id, page=1, page_size=50):
    """Public sports profile, observed roster history and separately sourced transfers."""
    _id(person_id)
    _paging(page,page_size)
    people = _rows(conn,"SELECT id,name,role,nationality,position FROM vb2_people WHERE id=? AND role='player'",(person_id,))
    if not people:
        return None
    roster = _page(conn,
        "r.season_id,r.team_id,s.label AS season,c.id AS competition_id,c.name AS competition,t.name AS team,t.country,t.gender,t.discipline,t.kind,z.name AS source,r.observed_at",
        "vb2_rosters r JOIN vb2_seasons s ON s.id=r.season_id JOIN vb2_competitions c ON c.id=s.competition_id JOIN vb2_teams t ON t.id=r.team_id JOIN vb2_sources z ON z.id=r.source_id",
        "r.person_id=?", (person_id,), "s.label DESC,c.name,t.name,r.season_id,r.team_id",page,page_size)
    transfers = search(conn,"transfers",filters={"person_id":person_id},page=page,page_size=page_size)
    return {"player":people[0],"roster_history":roster,"transfer_history":transfers,
            "individual_match_statistics":None,"individual_rankings":None,
            "appearance_evidence_available":False,
            "roster_note":"Observed roster membership does not confirm match participation."}

def team_profile(conn, team_id, page=1, page_size=50, season=None):
    """Team identity, season roster and fixture history. Optional season label."""
    _id(team_id)
    _paging(page,page_size)
    if season is not None and (not isinstance(season,str) or not season.strip() or len(season)>100):
        raise ValueError("Invalid season")
    teams = _rows(conn,"SELECT * FROM vb2_teams WHERE id=?",(team_id,))
    if not teams:
        return None
    where="r.team_id=?"
    params=(team_id,)
    if season is not None:
        where+=" AND s.label=?"
        params+=(season,)
    roster = _page(conn,
        "r.person_id,p.name,p.role,p.nationality,p.position,r.season_id,s.label AS season,c.name AS competition,z.name AS source,r.observed_at",
        "vb2_rosters r JOIN vb2_people p ON p.id=r.person_id JOIN vb2_seasons s ON s.id=r.season_id JOIN vb2_competitions c ON c.id=s.competition_id JOIN vb2_sources z ON z.id=r.source_id",
        where,params,"s.label DESC,c.name,p.name,r.season_id,r.person_id",page,page_size)
    filters={"team_id":team_id}
    if season is not None:
        filters["season"]=season
    fixtures=search(conn,"matches",filters=filters,page=page,page_size=page_size)
    rankings=_page(conn,"r.*,z.name AS source",
        "vb2_rankings r JOIN vb2_sources z ON z.id=r.source_id","r.team_id=?",(team_id,),
        "r.as_of DESC,r.ranking_type,r.source_id,r.id",page,page_size)
    return {"team":teams[0],"season_filter":season,"roster_history":roster,
            "match_history":fixtures,"ranking_history_all_seasons":rankings}

def team_results_summary(conn, team_id, season=None):
    """Count only completed matches with valid regulation match totals.

    Indoor BO5 and BO3 cannot be distinguished from the current schema.
    Only unambiguous BO5 totals for indoor and BO3 totals for beach are counted.
    All other completed results remain explicitly unclassified.
    """
    _id(team_id)
    team=conn.execute("SELECT discipline FROM vb2_teams WHERE id=?",(team_id,)).fetchone()
    if not team:
        return None
    if season is not None and (not isinstance(season,str) or not season.strip() or len(season)>100):
        raise ValueError("Invalid season")
    params=[team_id,team_id]
    where="(m.home_id=? OR m.away_id=?) AND m.status='completed'"
    if season is not None:
        where+=" AND s.label=?"
        params.append(season)
    rows=conn.execute("SELECT m.home_id,m.home_sets,m.away_sets,c.discipline FROM vb2_matches m JOIN vb2_seasons s ON s.id=m.season_id JOIN vb2_competitions c ON c.id=s.competition_id WHERE "+where,params)
    result={"completed":0,"classified":0,"wins":0,"losses":0,"unclassified":0,"win_rate_percent":None}
    target=3 if team[0]=="indoor" else 2
    for home,h,a,discipline in rows:
        result["completed"]+=1
        if discipline!=team[0] or type(h) is not int or type(a) is not int or not (max(h,a)==target and 0<=min(h,a)<target):
            result["unclassified"]+=1
            continue
        result["classified"]+=1
        win=(h>a) if home==team_id else (a>h)
        result["wins" if win else "losses"]+=1
    if result["classified"]:
        result["win_rate_percent"]=round(100*result["wins"]/result["classified"],2)
    return result
