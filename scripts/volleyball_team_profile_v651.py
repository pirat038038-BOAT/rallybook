"""V6.51 season-specific team profile. No network or writes.
Roster observations are not appearances or current contracts.
"""
from collections import Counter,defaultdict
from volleyball_team_inventory_v637 import build as inventory
from volleyball_team_form_v4 import team_form,WINDOWS
from volleyball_team_comparison_v643 import BLOCKED,summarize
from volleyball_standings_inventory_v640 import build as standings
from volleyball_upcoming_inventory_v638 import build as upcoming
from volleyball_source_integration_v2 import _stamp,resolve

def build(conn,now,*,league_key,season_id,team_id,side="overall",page=1,page_size=25):
    clock=_stamp(now)
    if not league_key or any(type(v) is not int or v<1 for v in (season_id,team_id)) or side not in ("overall","home","away"):
        raise ValueError("Select a league, season and team")
    if type(page) is not int or not 1<=page<=100000 or type(page_size) is not int or not 1<=page_size<=100:
        raise ValueError("Invalid history pagination")
    base=inventory(conn,now)
    if base["state"]!="audited":return base
    scopes=[(r,s) for r in base["rows"] if r["key"]==league_key for s in r["seasons"] if s["seasonId"]==season_id]
    if len(scopes)!=1:raise ValueError("Season outside selected league")
    league,s=scopes[0]
    members={t["teamId"]:t for t in s["teams"] if t["state"] not in BLOCKED}
    if team_id not in members:raise ValueError("Team outside eligible season membership")
    meta=members[team_id]
    f=team_form(conn,team_id,now,season_id=season_id,require_observation=True,
        history_side=side,history_page=page,history_page_size=page_size)
    form=[]
    for venue in ("overall","home","away"):
        for window in (*WINDOWS,"all"):
            form.append({"side":venue,"window":window,**summarize(f["windows"][venue][str(window)])})
    # Exact season label is unique per competition in VB2.
    common=dict(league_key=league_key,season=s["label"],team_id=team_id)
    next_matches=upcoming(conn,now,days=366,page_size=25,**common)
    table=standings(conn,now,page_size=100,**common)
    # All current table scopes are independent; no single global league rank.
    links=defaultdict(set)
    for src,kind,ext,cid,seen,reviewed in conn.execute("""SELECT a.source_id,a.entity_type,a.external_id,a.canonical_id,a.observed_at,b.reviewed_at
        FROM vb2_source_records a JOIN vb2_binding_reviews b USING(source_id,entity_type,external_id)
        JOIN vb2_sources z ON z.id=a.source_id WHERE a.entity_type IN ('competition','season','team','person')
        AND z.import_permission IN ('owned','licensed','open_license') AND trim(z.permission_note)<>'' AND trim(b.reviewer)<>'' AND trim(b.review_note)<>''"""):
        try:
            if _stamp(seen)<=_stamp(reviewed)<=clock and resolve(conn,src,kind,ext)==cid:links[kind,cid].add(src)
        except (ValueError,TypeError,PermissionError,OverflowError):continue
    eligible=links["competition",league["canonicalId"]] & links["season",season_id] & links["team",team_id]
    roster=[];gaps=Counter();latest={}
    for pid,name,nation,position,src,source,observed in conn.execute("""SELECT p.id,p.name,p.nationality,p.position,r.source_id,z.name,r.observed_at
        FROM vb2_rosters r JOIN vb2_people p ON p.id=r.person_id JOIN vb2_sources z ON z.id=r.source_id
        WHERE r.season_id=? AND r.team_id=? AND p.role='player'""",(season_id,team_id)):
        try:
            t=_stamp(observed)
            if t>clock:raise ValueError("Future")
            if src not in eligible or src not in links["person",pid]:raise ValueError("Unreviewed")
        except (ValueError,TypeError,AttributeError,OverflowError):
            gaps["rejectedRosterRows"]+=1;continue
        k=(src,pid)
        if k not in latest or t>latest[k][0]:
            latest[k]=(t,{"id":pid,"player":name,"nationality":nation,"position":position,"sourceId":src,"source":source,"observedAt":t.isoformat()})
    roster=[r for _,r in sorted(latest.values(),key=lambda x:(x[1]["sourceId"],x[1]["player"],x[1]["id"]))]
    history=[{"id":r["match_id"],"dateTimeUtc":r["start_utc"],"side":r["venue_side"],"opponentId":r["opponent_id"],
        "opponent":r["opponent"],"score":str(r["sets_for"])+":"+str(r["sets_against"]),"result":"W" if r["win"] else "L",
        "setScores":r["set_scores"]} for r in f["history"]["rows"]]
    return {"version":"6.51","state":"audited","asOf":clock.isoformat(),"targetCompetitions":base["targetCompetitions"],
        "league":{k:league[k] for k in ("key","priority","country","gender","league","canonicalId")},
        "seasonId":season_id,"season":s["label"],"team":meta,"eligibleMatches":f["eligible_matches"],
        "missingResultEvidence":f["missing_result_evidence"],"excludedCompleted":f["excluded_completed"],
        "form":form,"history":history,"historyTotal":f["history"]["total"],"page":page,"pageSize":page_size,
        "side":side,"upcoming":next_matches["rows"],"upcomingTotal":next_matches["total"],
        "standings":table.get("rows",[]),"standingsTotal":table.get("total",0),"standingsState":table["state"],
        "missingStandingsTables":table.get("missingTables",[]),"roster":roster,
        "reviewedRosterPlayers":len({r["id"] for r in roster}),"gaps":dict(gaps),
        "opponents":[{"id":t["teamId"],"name":t["name"]} for t in members.values() if t["teamId"]!=team_id],
        "verifiedSeasonCoveragePct":None,
        "note":"Season-scoped stored team identity. Form/history use existing observed-result eligibility; roster records are reviewed membership observations, not current contracts or appearances. Upcoming fixtures cover the next 366 days (first 25 displayed); standings show up to 100 team entries across independent source/scope/phase/pool tables. No official completeness or newly collected data."}
