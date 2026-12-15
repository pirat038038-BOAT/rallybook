"""V6.52 source-isolated player profile and season performance.
Stored observations only; roster membership never implies appearances.
"""
from collections import defaultdict,Counter
from datetime import date
from html import escape
from volleyball_team_inventory_v637 import build as inventory
from volleyball_team_comparison_v643 import BLOCKED
from volleyball_player_stats_v6 import METRICS,clean_metrics,summary
from volleyball_player_directory_v6 import https,measure
from volleyball_source_integration_v2 import _stamp,resolve
from volleyball_upcoming_inventory_v638 import TH

def build(conn,now,*,league_key,season_id,team_id,person_id=None,source_id=None,side="overall",window=25,page=1):
    clock=_stamp(now)
    if not league_key or any(type(v) is not int or v<1 for v in (season_id,team_id)) or side not in ("overall","home","away") or window not in (5,10,15,20,25,"all") or type(page) is not int or page<1:
        raise ValueError("Invalid player scope")
    for v in (person_id,source_id):
        if v is not None and (type(v) is not int or v<1):raise ValueError("Invalid ID")
    base=inventory(conn,now)
    if base["state"]!="audited":return base
    scopes=[(r,s) for r in base["rows"] if r["key"]==league_key for s in r["seasons"] if s["seasonId"]==season_id]
    if len(scopes)!=1:raise ValueError("Season outside league")
    league,s=scopes[0]
    members={t["teamId"]:t for t in s["teams"] if t["state"] not in BLOCKED}
    if team_id not in members:raise ValueError("Team outside season")
    tables={r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    links=defaultdict(set)
    for src,kind,ext,cid,seen,reviewed in conn.execute("""SELECT a.source_id,a.entity_type,a.external_id,a.canonical_id,a.observed_at,b.reviewed_at
        FROM vb2_source_records a JOIN vb2_binding_reviews b USING(source_id,entity_type,external_id)
        JOIN vb2_sources z ON z.id=a.source_id WHERE z.import_permission IN ('owned','licensed','open_license')
        AND trim(z.permission_note)<>'' AND trim(b.reviewer)<>'' AND trim(b.review_note)<>''"""):
        try:
            if _stamp(seen)<=_stamp(reviewed)<=clock and resolve(conn,src,kind,ext)==cid:links[kind,cid].add(src)
        except (ValueError,TypeError,PermissionError,OverflowError):continue
    scope=links["competition",league["canonicalId"]] & links["season",season_id] & links["team",team_id]
    sources=dict(conn.execute("SELECT id,name FROM vb2_sources"))
    people=dict(conn.execute("SELECT id,name FROM vb2_people WHERE role='player'"))
    candidates=defaultdict(set);gaps=Counter();roster=[]
    for pid,src,seen in conn.execute("SELECT person_id,source_id,observed_at FROM vb2_rosters WHERE season_id=? AND team_id=?",(season_id,team_id)):
        try:
            t=_stamp(seen)
            if t>clock or pid not in people or src not in scope or src not in links["person",pid]:raise ValueError("Roster")
        except (ValueError,TypeError,OverflowError):gaps["rejectedRoster"]+=1;continue
        candidates[pid].add(src)
        roster.append({"personId":pid,"sourceId":src,"observedAt":t.isoformat()})
    appearances=defaultdict(list)
    if "vb2_player_match_stats" in tables:
        sql="""SELECT p.match_id,p.person_id,p.source_id,p.observed_at,p.evidence_url,m.start_utc,m.home_id,m.away_id,m.home_sets,m.away_sets,"""+",".join("p."+k for k in METRICS)+""" FROM vb2_player_match_stats p JOIN vb2_matches m ON m.id=p.match_id WHERE m.season_id=? AND p.team_id=? AND m.status='completed'"""
        for mid,pid,src,seen,url,start,h,a,hs,aws,*vals in conn.execute(sql,(season_id,team_id)):
            try:
                dt,t=_stamp(start),_stamp(seen)
                if not dt<=t<clock or h==a or team_id not in (h,a) or h not in members or a not in members or pid not in people or src not in scope or src not in (links["person",pid]&links["match",mid]&links["team",h]&links["team",a]):raise ValueError("Identity")
                if type(hs) is not int or type(aws) is not int or max(hs,aws)!=3 or not 0<=min(hs,aws)<3:raise ValueError("Score")
                https(url)
                m=clean_metrics(dict(zip(METRICS,vals)),METRICS)
                if all(v is None for v in m.values()) or (m["sets_played"] is not None and not 1<=m["sets_played"]<=hs+aws):raise ValueError("Metrics")
            except (ValueError,TypeError,AttributeError,OverflowError):gaps["rejectedStats"]+=1;continue
            candidates[pid].add(src)
            if pid==person_id:
                home=h==team_id
                appearances[src].append({"id":mid,"startUtc":dt.isoformat(),"date":dt.astimezone(TH).date().isoformat(),"side":"home" if home else "away","opponent":members[a if home else h]["name"],"observedAt":t.isoformat(),**m})
    directory=[{"id":pid,"player":people[pid],"sources":sorted(candidates[pid])} for pid in sorted(candidates,key=lambda p:(people[p],p))]
    if person_id is not None and person_id not in candidates:raise ValueError("Player outside reviewed season observations")
    profiles=[]
    if person_id is not None and "vb6_player_profiles" in tables:
        latest={}
        for src,seen,url,dob,nation,pos,h,w,sp,bl,photo in conn.execute("""SELECT source_id,observed_at,evidence_url,birth_date,nationality,position,height_cm,weight_kg,spike_cm,block_cm,photo_url FROM vb6_player_profiles WHERE person_id=?""",(person_id,)):
            try:
                t=_stamp(seen)
                if t>clock or src not in links["person",person_id]:raise ValueError("Profile")
                https(url)
                for val,lo,hi in ((h,80,270),(w,25,250),(sp,80,450),(bl,80,450)):measure(val,lo,hi)
                born=date.fromisoformat(dob) if dob else None
                if born and not date(1900,1,1)<=born<=t.date():raise ValueError("Birth date")
                if photo:https(photo)
                today=clock.astimezone(TH).date()
                age=today.year-born.year-((today.month,today.day)<(born.month,born.day)) if born else None
            except (ValueError,TypeError,AttributeError,OverflowError):gaps["rejectedProfiles"]+=1;continue
            if src not in latest or t>latest[src][0]:
                latest[src]=(t,{"sourceId":src,"source":sources[src],"observedAt":t.isoformat(),"birthDate":dob,"age":age,"nationality":nation,"position":pos,"heightCm":h,"weightKg":w,"spikeCm":sp,"blockCm":bl,"photoUrl":photo})
        profiles=[r for _,r in sorted(latest.values(),key=lambda x:x[1]["sourceId"])]
    if source_id is not None and person_id is not None and source_id not in candidates[person_id]:raise ValueError("Source outside player season scope")
    rows=[];forms=[]
    for src in sorted(appearances):
        if source_id is not None and src!=source_id:continue
        allrows=sorted(appearances[src],key=lambda r:(r["startUtc"],r["id"]),reverse=True)
        for venue in ("overall","home","away"):
            group=[r for r in allrows if venue=="overall" or r["side"]==venue]
            for n in (5,10,15,20,25,"all"):
                selected=group if n=="all" else group[:n]
                stats=summary(selected,METRICS)
                forms.append({"sourceId":src,"side":venue,"window":n,"observedMatches":len(selected),"pointsAverage":stats["metrics"]["total_points"]["average"],"pointsSample":stats["metrics"]["total_points"]["observed"],"attackAverage":stats["metrics"]["attack_points"]["average"],"blockAverage":stats["metrics"]["block_points"]["average"],"acesAverage":stats["metrics"]["serve_aces"]["average"],"attackEfficiencyPct":stats["attack_efficiency"]["percent"],"positiveReceptionPct":stats["positive_reception"]["percent"]})
        if source_id==src:
            rows=[r for r in allrows if side=="overall" or r["side"]==side]
            if window!="all":rows=rows[:window]
    # History/chart requires a single source. Never sum multiple observations.
    roster_history=[]
    if person_id is not None:
        for sid,tid,src,seen,team,season,comp in conn.execute("""SELECT r.season_id,r.team_id,r.source_id,r.observed_at,t.name,s.label,c.name FROM vb2_rosters r JOIN vb2_teams t ON t.id=r.team_id JOIN vb2_seasons s ON s.id=r.season_id JOIN vb2_competitions c ON c.id=s.competition_id WHERE r.person_id=?""",(person_id,)):
            try:
                t=_stamp(seen)
                cid=conn.execute("SELECT competition_id FROM vb2_seasons WHERE id=?",(sid,)).fetchone()[0]
                if t>clock or src not in (links["person",person_id]&links["team",tid]&links["season",sid]&links["competition",cid]):continue
            except (ValueError,TypeError,OverflowError):continue
            roster_history.append({"season":season,"league":comp,"team":team,"source":sources[src],"observedAt":t.isoformat()})
    roster_history.sort(key=lambda r:r["observedAt"],reverse=True)
    return {"version":"6.52","state":"audited","targetCompetitions":base["targetCompetitions"],"league":league_key,"season":s["label"],"team":members[team_id]["name"],"directory":directory,"player":people.get(person_id),"profiles":profiles,"rosterHistory":roster_history[:100],"rosterHistoryTotal":len(roster_history),"forms":forms,"history":rows[(page-1)*25:page*25],"historyTotal":len(rows),"graph":list(reversed(rows[:25])),"gaps":dict(gaps),"missingOptionalTables":sorted({"vb6_player_profiles","vb2_player_match_stats"}-tables),"verifiedSeasonCoveragePct":None,"note":"Profile observations remain separate by source. Statistics count only reviewed stored appearances; roster membership is not participation. Select one source for history and chart. Photo URL is displayed as text only; no external images fetched. No complete appearance denominator."}

def svg(rows):
    if not rows:return "<p>No eligible observations for selected source.</p>"
    width=max(740,100+len(rows)*72);top,bottom=48,225
    high=max([1,*[r["total_points"] for r in rows if r["total_points"] is not None]])
    def x(i):return 55+(i+.5)*(width-100)/len(rows)
    def y(v):return bottom-(bottom-top)*v/high
    parts=[f'<div class="scroll"><svg xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Player points history" width="{width}" height="285" font-size="12" font-family="system-ui"><rect width="100%" height="100%" fill="white"/><text x="55" y="22" fill="#334155">Total points per observed match</text>']
    prior=None
    for i,r in enumerate(rows):
        xp=x(i);v=r["total_points"]
        parts.append(f'<text x="{xp}" y="250" text-anchor="middle">{escape(r["date"][5:])}</text>')
        if v is None:prior=None;continue
        yp=y(v)
        if prior:parts.append(f'<line x1="{prior[0]}" y1="{prior[1]}" x2="{xp}" y2="{yp}" stroke="#2563eb" stroke-width="2"/>')
        parts.append(f'<circle cx="{xp}" cy="{yp}" r="4" fill="#2563eb"/><text x="{xp}" y="{yp-10}" text-anchor="middle" fill="#1d4ed8" font-weight="700">{v}</text>')
        prior=(xp,yp)
    return "".join(parts)+"</svg></div>"
