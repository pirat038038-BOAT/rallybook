"""Local-only, read-only Volleyball Database Center preview (stdlib HTTP).
Not a production server. Use a migrated, authorized V2 SQLite database.
"""
import argparse
from contextlib import closing
from datetime import datetime, timezone
from html import escape
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import sqlite3
from urllib.parse import parse_qs, urlencode, urlsplit
from volleyball_database_center import VIEWS, search, inventory, match_detail
from volleyball_profiles_v2 import player_profile, team_profile
from volleyball_season_center_v2 import competition_profile, season_center
from volleyball_ranking_center_v2 import list_series, leaderboard
from volleyball_quality_v2 import quality_report
from volleyball_player_statistics_v2 import player_statistics
from volleyball_player_directory_v6 import profile_observations, roster_at
from volleyball_player_stats_v6 import player_form
from volleyball_team_stats_v6 import comparison as team_stats_comparison
from volleyball_lineups_v6 import lineups as match_lineups
from volleyball_rally_history_v6 import history as rally_history
from volleyball_daily_center_v6 import daily as daily_center
from volleyball_priority_mapping_v6 import mapping as priority_mapping
from volleyball_league_center_v5 import league_center, h2h
from volleyball_historical_recovery_v6 import coverage as historical_coverage

TABS={"teams":"ทีม","people":"นักกีฬา / บุคลากร","competitions":"ลีก",
      "seasons":"ฤดูกาล","matches":"การแข่งขัน","transfers":"การย้ายทีม",
      "rankings":"อันดับทีมเดิม","ranking-center":"Ranking Center","quality":"คุณภาพข้อมูล"}
DETAILS={"teams":"team","people":"player","competitions":"competition",
         "seasons":"season","matches":"match"}
CSS="""body{font:15px system-ui,sans-serif;background:#f2f5f9;color:#16283d;margin:0}
main{max-width:1440px;margin:auto;padding:24px}header{background:#14283e;color:white;padding:20px}
nav{display:flex;flex-wrap:wrap;gap:8px;margin:18px 0}a{color:#135e96}nav a,.button{padding:9px 12px;background:white;border:1px solid #ccd7e2;border-radius:6px;text-decoration:none}
section,form{background:white;padding:16px;margin:12px 0;border-radius:8px}
form{display:flex;gap:12px;flex-wrap:wrap;align-items:end}label{display:grid;gap:4px}
input,select,button{font:inherit;padding:8px;max-width:240px;border:1px solid #bbc9d7;border-radius:5px}
button{background:#194f79;color:white;cursor:pointer}.scroll{overflow:auto}table{border-collapse:collapse;width:100%;white-space:nowrap}
th,td{padding:9px;text-align:left;border-bottom:1px solid #dbe3eb}th{background:#e7edf5}
small{color:#526778}.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(155px,1fr));gap:10px}
.card{background:white;border-radius:8px;padding:16px}.card strong{display:block;font-size:24px}
h1,h2,h3{margin:8px 0 16px}.notice{padding:12px;background:#fff4d6;border-radius:6px}
"""
def e(value):
    return escape(str(value if value is not None else "—"),quote=True)
def link(path,**params):
    return e(path+("?" + urlencode(params) if params else ""))
def table(rows, detail=None):
    if not rows:
        return "<p>ไม่พบข้อมูล / No records</p>"
    # Do not expose internal reviewer/permission notes.
    keys=[k for k in rows[0] if k not in ("permission_note","review_note","reviewer","evidence_url","source_url")]
    out=["<div class='scroll'><table><thead><tr>"]
    out.extend("<th>"+e(k)+"</th>" for k in keys)
    out.append("</tr></thead><tbody>")
    for row in rows:
        out.append("<tr>")
        for k in keys:
            val=e(row.get(k))
            if detail and k=="id" and (detail!="player" or row.get("role")=="player"):
                val='<a href="'+link("/detail",kind=detail,id=row[k])+'">'+val+'</a>'
            out.append("<td>"+val+"</td>")
        out.append("</tr>")
    out.append("</tbody></table></div>")
    return "".join(out)
def section(title,body):
    return "<section><h2>"+e(title)+"</h2>"+body+"</section>"
def cards(values):
    return '<div class="cards">'+''.join('<div class="card">'+e(k)+'<strong>'+e(v)+'</strong></div>' for k,v in values.items())+'</div>'
def integer(params,key,default=None):
    value=params.get(key)
    if value is None or value=="":
        if default is None:
            raise ValueError("Missing "+key)
        return default
    if len(value)>10 or not value.isascii() or not value.isdecimal():
        raise ValueError("Invalid "+key)
    return int(value)
CONTINENTS={"US":"North America","BR":"South America","JP":"Asia","IT":"Europe","TR":"Europe","TH":"Asia","CN":"Asia","KR":"Asia","PL":"Europe","DE":"Europe","FR":"Europe","GR":"Europe","BE":"Europe","ES":"Europe","VN":"Asia","PH":"Asia","ID":"Asia"}
REGISTRY=Path(__file__).resolve().parents[1]/"data/volleyball-priority-a-v6.json"
AREAS=("Europe","Asia","North America","South America","Oceania","Africa","International")
CSS+="""
body{background:#fff;color:#18212b}header{background:white;color:#18212b;border-bottom:1px solid #ddd}
header h1{font-size:20px;margin:0}main{max-width:1440px;padding:18px}
.shell{display:grid;grid-template-columns:245px minmax(0,1fr);gap:24px}
.sidebar{background:#fafafa;border-radius:8px;padding:12px;align-self:start}
.sidebar a{display:block;padding:8px 10px;color:inherit;text-decoration:none;border-radius:5px}
.sidebar a:hover,.sidebar a:focus{background:#e6efff}.sidebar .sub{padding-left:28px;font-size:14px}
.content{min-width:0}.league-list{display:grid;gap:8px}.nav-label{font-size:12px;font-weight:700;color:#526778;padding:14px 10px 5px}.quick-links{display:flex;gap:8px;flex-wrap:wrap;margin:12px 0}
.league-card{border:1px solid #ddd;border-radius:7px;padding:12px;background:white}
.league-card strong{display:block}.filters{margin:0;padding:8px 0}
@media(max-width:650px){.shell{grid-template-columns:1fr;gap:12px}.sidebar{display:grid;grid-template-columns:repeat(2,minmax(0,1fr))}}
"""
def page_html(title,body):
    items=[("Dashboard","/"),("Daily Matches",link("/daily")),("Upcoming Matches",link("/daily",upcoming=1)),("Leagues","/leagues")]
    nav="".join('<a href="'+url+'">'+e(label)+'</a>' for label,url in items)
    nav+="".join('<a class="sub" href="'+link("/leagues",continent=area)+'">› '+e(area)+'</a>' for area in AREAS)
    nav+='<div class="nav-label">Analytics</div><a href="/season-center">Season / Standings / Form</a><a href="/h2h">Head to Head</a>'
    nav+="".join('<a href="'+link("/browse",entity=key)+'">'+label+'</a>' for label,key in (("Teams","teams"),("Players","people"),("Ranking Center","ranking-center"),("Seasons","seasons"),("Transfers","transfers")))
    nav+='<div class="nav-label">Data Center</div><a href="/coverage">Priority A Coverage</a><a href="/league-modules">250 League Module Center</a><a href="/coverage-dashboard">250 League Coverage Dashboard</a><a href="/native-adapter">Priority A Provider Readiness</a><a href="/daily-columns">250 League Daily Columns</a><a href="/hourly-health">250 League Hourly Health</a><a href="/performance">Volleyball Performance</a><a href="/export">CSV / Excel Export</a><a href="/canonical-audit">250 League Binding Audit</a><a href="/season-inventory">250 League Season Inventory</a><a href="/team-inventory">250 League Team Inventory</a><a href="/team-profile">250 League Team Profile</a><a href="/player-profile">250 League Player Profile</a><a href="/upcoming-inventory">250 League Upcoming Fixtures</a><a href="/history-inventory">250 League Historical Results</a><a href="/standings-inventory">250 League Standings</a><a href="/opponent-rank">Historical Opponent Ranking</a><a href="/ranking-graph">250 League Ranking Graph</a><a href="/odds-graph">250 League Ranking &amp; Odds Graph</a><a href="/form-inventory">250 League Form Analysis</a><a href="/team-comparison">250 League Team Comparison</a><a href="/stats-inventory">250 League Statistics &amp; Lineups</a><a href="/set-analysis">250 League Set Analysis</a><a href="/league-odds">250 League Odds</a><a href="/league-odds-history">250 League Odds History</a><a href="/browse?entity=quality">Data Quality</a>'
    return '<!doctype html><html lang="th"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'+e(title)+'</title><style>'+CSS+'</style><header><h1>Rallybook – Volleyball Center</h1></header><main><div class="shell"><aside class="sidebar">'+nav+'</aside><div class="content"><h1>'+e(title)+'</h1>'+body+'<p><small>Local preview · stored data only</small></p></div></div></main></html>'
def leagues(conn,p):
    import json
    targets=json.loads(REGISTRY.read_text(encoding="utf-8"))["targets"]
    area=p.get("continent","")
    country=p.get("country","")
    gender=p.get("gender","")
    def select(name,options,current,placeholder):
        return '<select name="'+name+'"><option value="">'+placeholder+'</option>'+''.join('<option value="'+e(v)+'"'+(' selected' if v==current else '')+'>'+e(v)+'</option>' for v in options)+'</select>'
    form='<form class="filters" action="/leagues">'+select("continent",AREAS,area,"All Continents")+select("country",sorted({r["country"] for r in targets}),country,"All Countries")+select("gender",["M","W"],gender,"All genders")+'<button>Filter</button></form>'
    form+='<p>'+ " ".join('<a class="button" href="'+link("/leagues",continent=area,country=country,gender=g)+'">'+label+'</a>' for g,label in (("","All"),("M","Men"),("W","Women")))+'</p>'
    rows=[r for r in targets if (not area or r.get("continent",CONTINENTS.get(r["countryCode"]))==area) and (not country or r["country"]==country) and (not gender or r["gender"]==gender)]
    body=form+'<p>'+e(len(rows))+' Priority A leagues</p><div class="league-list">'
    mapped={r["key"]:r for r in priority_mapping(conn)["rows"]}
    for r in rows:
        m=mapped[r["key"]]
        body+='<div class="league-card"><strong>'+e(r["candidateLeague"])+'</strong><small>'+e(r["country"])+' · '+("Men" if r["gender"]=="M" else "Women")+'</small><p><small>Priority A · Mapping: '+e(m["state"])+'</small></p>'
        if m["candidate_id"]:
            body+='<div class="quick-links"><a class="button" href="'+link("/detail",kind="competition",id=m["candidate_id"])+'">Stored league</a>'
            body+=''.join('<a class="button" href="'+link("/season-center",season_id=v["id"])+'">'+e(v["label"])+'</a>' for v in m["seasons"])
            body+='</div>'
        body+='</div>'
    body+='</div>'+section("Stored competitions",'<a href="/browse?entity=competitions">Browse verified database records</a>')
    return page_html("League Center – Priority A",body)
def pagination(path,params,page,total,size):
    links=[]
    for n,label in ((page-1,"ก่อนหน้า"),(page+1,"ถัดไป")):
        if n>=1 and (n-1)*size<total:
            links.append('<a class="button" href="'+link(path,**{**params,"page":n})+'">'+label+'</a>')
    return "<p>Page "+e(page)+" · "+e(total)+" records</p>"+" ".join(links)
def browse(conn,p):
    entity=p.get("entity","teams")
    if entity=="quality":
        q=quality_report(conn,datetime.now(timezone.utc).isoformat())
        return page_html(TABS[entity],cards(q["totals"])+section("แยกลีกและฤดูกาล",table(q["groups"]))+section("สถานะแหล่งข้อมูล",table(q["sources"]))+section("ปัญหาข้อมูล (สูงสุด 200 รายการ)",table(q["issues"][:200]))+"<p>"+e(q["scope_note"])+"</p>")
    if entity=="ranking-center":
        series=list_series(conn)
        body=section("Ranking series",table(series))
        if series:
            sid=integer(p,"series_id",series[0]["id"])
            options=''.join('<option value="'+e(s["id"])+'"'+(" selected" if s["id"]==sid else "")+'>'+e(s["title"])+'</option>' for s in series)
            body+='<form><input type="hidden" name="entity" value="ranking-center"><label>Series<select name="series_id">'+options+'</select></label><label>As of<input type="date" name="as_of" value="'+e(p.get("as_of",""))+'"></label><button>แสดง</button></form>'
            page=integer(p,"page",1)
            r=leaderboard(conn,sid,p.get("as_of") or None,page,50)
            body+=section("Leaderboard",table(r["rows"]))+pagination("/browse",p,page,r["total"],50)
        return page_html(TABS[entity],body)
    if entity not in VIEWS:
        raise ValueError("Unknown view")
    allowed=VIEWS[entity][5]
    fields=list(allowed)
    if entity=="matches":
        fields+=["date_from","date_to","team_id"]
    f={}
    for key in fields:
        if p.get(key):
            f[key]=integer(p,key) if key.endswith("_id") else p[key]
    page=integer(p,"page",1)
    r=search(conn,entity,p.get("q",""),f,page,50)
    form='<form><input type="hidden" name="entity" value="'+e(entity)+'"><label>ค้นหา<input name="q" value="'+e(p.get("q",""))+'"></label>'
    for k in fields:
        form+='<label>'+e(k)+'<input name="'+e(k)+'" value="'+e(p.get(k,""))+'"></label>'
    form+='<button>ค้นหา</button></form>'
    if entity=="matches":
        form+="<small>วันที่ในตัวกรองนี้ใช้ UTC</small>"
    return page_html(TABS[entity],form+section("ผลการค้นหา",table(r["rows"],DETAILS.get(entity)))+pagination("/browse",p,page,r["total"],50))
def detail(conn,p):
    kind=p.get("kind")
    ident=integer(p,"id")
    page=integer(p,"page",1)
    if kind=="player":
        data=player_profile(conn,ident,page,50)
        if data is None:return None
        body=cards(data["player"])+section("ประวัติทีม",table(data["roster_history"]["rows"]))+section("ประวัติการย้ายทีม",table(data["transfer_history"]["rows"]))
        observations=profile_observations(conn,ident,datetime.now(timezone.utc).isoformat())
        public_fields=("source","observed_at","birth_date","nationality","position","height_cm","weight_kg","spike_cm","block_cm")
        body+=section("Player profile – verified source observations",table([{k:r[k] for k in public_fields} for r in observations]))
        # Photo URL retained in DB only. Local preview CSP deliberately disallows external images.
        total=max(data["roster_history"]["total"],data["transfer_history"]["total"])
        sources=[]
        if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='vb2_player_match_stats'").fetchone():
            sources=conn.execute("""SELECT DISTINCT p.source_id,s.name FROM vb2_player_match_stats p JOIN vb2_sources s ON s.id=p.source_id WHERE p.person_id=?
                AND s.import_permission IN ('owned','licensed','open_license') AND trim(s.permission_note)<>'' ORDER BY s.name""",(ident,)).fetchall()
        if sources:
            sid=integer(p,"source_id",sources[0][0])
            if sid not in {v[0] for v in sources}:raise ValueError("Unknown player statistics source")
            filters=conn.execute("""SELECT DISTINCT c.id,c.name,c.country,c.gender,m.season_id,s.label,p.team_id,t.name
                FROM vb2_player_match_stats p JOIN vb2_matches m ON m.id=p.match_id
                JOIN vb2_seasons s ON s.id=m.season_id JOIN vb2_competitions c ON c.id=s.competition_id
                JOIN vb2_teams t ON t.id=p.team_id WHERE p.person_id=? AND p.source_id=? ORDER BY c.name,s.label,t.name""",(ident,sid)).fetchall()
            def pick(key,options):
                return integer(p,key,0) or None
            def select(name,options,current,all_label=None):
                choices=[(0,all_label)]+list(options) if all_label else list(options)
                return '<label>'+e(name)+' <select name="'+e(name)+'">'+''.join('<option value="'+e(v)+'"'+(' selected' if str(v)==str(current or 0) else '')+'>'+e(label)+'</option>' for v,label in choices)+'</select></label>'
            competition=pick("competition_id",filters)
            season=pick("season_id",filters)
            team=pick("team_id",filters)
            scope=p.get("side","overall")
            raw_window=p.get("window","10")
            window="all" if raw_window=="all" else integer(p,"window",10)
            set_no=pick("set_no",filters)
            form='<form action="/detail"><input type="hidden" name="kind" value="player"><input type="hidden" name="id" value="'+e(ident)+'">'
            form+=select("source_id",sources,sid)
            form+=select("competition_id",sorted({(r[0],str(r[2])+" · "+str(r[1])+" · "+str(r[3])) for r in filters}),competition,"All leagues")
            form+=select("season_id",sorted({(r[4],str(r[1])+" · "+str(r[5])) for r in filters}),season,"All seasons")
            form+=select("team_id",sorted({(r[6],r[7]) for r in filters}),team,"All teams")
            form+=select("side",[(v,v.title()) for v in ("overall","home","away")],scope)
            form+=select("window",[(v,str(v)) for v in (5,10,15,20,25,"all")],window)
            form+=select("set_no",[(v,"Set "+str(v)) for v in range(1,6)],set_no,"All sets")
            form+='<button type="submit">Filter statistics</button></form>'
            stats=player_form(conn,ident,sid,datetime.now(timezone.utc).isoformat(),competition_id=competition,season_id=season,team_id=team,window=window,side=scope,set_no=set_no)
            summary=stats["match_summary"]
            body+=section("Player statistics",form+cards({"Observed appearances":summary["rows"],"Points/match":summary["metrics"]["total_points"]["average"],"Points/set":summary["points_per_set"],"Attack efficiency %":summary["attack_efficiency"]["percent"],"Positive reception %":summary["positive_reception"]["percent"]})+table([{"metric":k,**v} for k,v in summary["metrics"].items()]))
            body+=section("Set analysis",table([{"set":n,"observed_rows":v["rows"],"points":v["metrics"]["total_points"]["sum"],"attack_efficiency_percent":v["attack_efficiency"]["percent"],"reception_percent":v["positive_reception"]["percent"]} for n,v in stats["set_analysis"].items()]))
            history_fields=("match_id","start_utc","team","season_id","sets_played","total_points","attack_points","block_points","serve_aces")
            body+=section("Player match history (latest 200)",table([{k:r[k] for k in history_fields} for r in stats["match_history"]])+"<p>"+e(stats["note"])+"</p>")
        else:body+=section("สถิติการลงแข่งขัน","<p>ยังไม่มีข้อมูลที่มีหลักฐานรองรับ</p>")
    elif kind=="team":
        data=team_profile(conn,ident,page,50)
        if data is None:return None
        body=cards(data["team"])+section("รายชื่อและฤดูกาล",table(data["roster_history"]["rows"]))+section("ประวัติการแข่งขัน",table(data["match_history"]["rows"],"match"))+section("อันดับย้อนหลัง",table(data["ranking_history_all_seasons"]["rows"]))
        if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='vb6_roster_snapshots'").fetchone():
            snapshots=conn.execute("""SELECT DISTINCT r.season_id,r.source_id,s.label,z.name
                FROM vb6_roster_snapshots r JOIN vb2_seasons s ON s.id=r.season_id
                JOIN vb2_sources z ON z.id=r.source_id WHERE r.team_id=?
                AND z.import_permission IN ('owned','licensed','open_license') AND trim(z.permission_note)<>'' ORDER BY s.label DESC,z.name""",(ident,)).fetchall()
            if snapshots:
                links=" ".join('<a class="button" href="'+link("/detail",kind="team",id=ident,roster_season=sid,roster_source=src)+'">'+e(label)+" · "+e(name)+'</a>' for sid,src,label,name in snapshots)
                sid=integer(p,"roster_season",snapshots[0][0])
                src=integer(p,"roster_source",snapshots[0][1])
                if (sid,src) not in {(r[0],r[1]) for r in snapshots}:raise ValueError("Unknown roster scope")
                roster=roster_at(conn,sid,ident,src,datetime.now(timezone.utc).isoformat())
                body+=section("Season roster snapshots",links+table(roster["rows"] if roster else []))
        total=max(data[k]["total"] for k in ("roster_history","match_history","ranking_history_all_seasons"))
    elif kind=="competition":
        data=competition_profile(conn,ident)
        if data is None:return None
        body=cards(data["competition"])+section("ฤดูกาล",table(data["seasons"],"season"))
        total=0
    elif kind=="season":
        data=season_center(conn,ident)
        if data is None:return None
        body='<div class="quick-links"><a class="button" href="'+link("/season-center",season_id=ident)+'">League analytics / Standings / Form</a><a class="button" href="'+link("/daily",season_id=ident)+'">Daily matches</a></div>'+cards(data["season"])+section("สถิติทีมจากผลที่มีในฐานข้อมูล",table(data["observed_team_results"]))+section("ปฏิทินตามเวลาไทย",table(data["daily_counts_bangkok"]))+"<p>"+e(data["result_note"])+"</p>"
        total=0
    elif kind=="match":
        data=match_detail(conn,ident)
        if data is None:return None
        body='<div class="quick-links"><a class="button" href="'+link("/season-center",season_id=data["season_id"])+'">Season Center</a><a class="button" href="'+link("/h2h",match_id=ident)+'">Pre-match H2H</a><a class="button" href="'+link("/detail",kind="team",id=data["home_id"])+'">Team A</a><a class="button" href="'+link("/detail",kind="team",id=data["away_id"])+'">Team B</a></div>'+cards({k:v for k,v in data.items() if k!="sets"})+section("คะแนนรายเซต",table(data["sets"]))
        if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='vb6_team_stats'").fetchone():
            sources=conn.execute("""SELECT DISTINCT t.source_id,s.name FROM vb6_team_stats t JOIN vb2_sources s ON s.id=t.source_id
                WHERE t.match_id=? AND s.import_permission IN ('owned','licensed','open_license') AND trim(s.permission_note)<>'' ORDER BY s.name""",(ident,)).fetchall()
            if sources:
                sid=integer(p,"stats_source",sources[0][0])
                if sid not in {v[0] for v in sources}:raise ValueError("Unknown team stats source")
                no=integer(p,"set_no",0)
                stats=team_stats_comparison(conn,ident,sid,datetime.now(timezone.utc).isoformat(),set_no=no)
                periods=[r[0] for r in conn.execute("SELECT DISTINCT set_no FROM vb6_team_stats WHERE match_id=? AND source_id=? ORDER BY set_no",(ident,sid))]
                form='<form action="/detail"><input type="hidden" name="kind" value="match"><input type="hidden" name="id" value="'+e(ident)+'"><label>Source<select name="stats_source">'
                form+=''.join('<option value="'+e(v)+'"'+(' selected' if v==sid else '')+'>'+e(name)+'</option>' for v,name in sources)
                form+='</select></label><label>Period<select name="set_no">'
                form+=''.join('<option value="'+e(n)+'"'+(' selected' if n==no else '')+'>'+('Full match' if n==0 else 'Set '+str(n))+'</option>' for n in sorted(set(periods+[0,no])))
                form+='</select></label><button>Filter</button></form>'
                names=dict(conn.execute("SELECT id,name FROM vb2_teams WHERE id IN (?,?)",(stats["team_a_id"],stats["team_b_id"])))
                body+=section("Team Stats",form+cards({"Team A":names.get(stats["team_a_id"]),"Team B":names.get(stats["team_b_id"]),"Paired metrics":str(stats["paired_metrics"])+"/"+str(stats["metric_count"])})+table(stats["rows"])+"<p>"+e(stats["note"])+"</p>")
            else:
                body+=section("Team Stats","<p>ยังไม่มีข้อมูลที่ผ่านการตรวจสอบ</p>")
        if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='vb6_lineup_snapshots'").fetchone():
            sources=conn.execute("""SELECT DISTINCT l.source_id,s.name FROM vb6_lineup_snapshots l JOIN vb2_sources s ON s.id=l.source_id
                WHERE l.match_id=? AND s.import_permission IN ('owned','licensed','open_license') AND trim(s.permission_note)<>'' ORDER BY s.name""",(ident,)).fetchall()
            if sources:
                sid=integer(p,"lineup_source",sources[0][0])
                if sid not in {v[0] for v in sources}:raise ValueError("Unknown lineup source")
                no=integer(p,"lineup_set",1)
                lineup=match_lineups(conn,ident,sid,datetime.now(timezone.utc).isoformat(),set_no=no)
                form='<form action="/detail"><input type="hidden" name="kind" value="match"><input type="hidden" name="id" value="'+e(ident)+'"><label>Source<select name="lineup_source">'
                form+=''.join('<option value="'+e(v)+'"'+(' selected' if v==sid else '')+'>'+e(name)+'</option>' for v,name in sources)
                form+='</select></label><label>Set<select name="lineup_set">'
                form+=''.join('<option value="'+str(n)+'"'+(' selected' if n==no else '')+'>Set '+str(n)+'</option>' for n in range(1,6))
                form+='</select></label><button>Filter</button></form>'
                names=dict(conn.execute("SELECT id,name FROM vb2_teams WHERE id IN (?,?)",tuple(t["team_id"] for t in lineup["teams"])))
                content=form
                for t in lineup["teams"]:
                    content+='<h3>'+e(names.get(t["team_id"]))+'</h3>'
                    if not t["snapshot"]:
                        content+='<p>ยังไม่มีรายชื่อผู้เล่นที่ยืนยันแล้ว</p>'
                        continue
                    positions={r["rotation_position"]:r for r in t["players"] if r["role"]=="starter"}
                    content+='<table><caption>Starting rotation — net above front row</caption><tbody>'
                    for row in ((4,3,2),(5,6,1)):
                        content+='<tr>'
                        for n in row:
                            r=positions.get(n)
                            content+='<td><strong>'+str(n)+'</strong> '
                            if r:
                                content+='<a href="'+link("/detail",kind="player",id=r["person_id"])+'">'+e(r["name"])+'</a> · '+e(r["jersey"])
                            else:content+='—'
                            content+='</td>'
                        content+='</tr>'
                    content+='</tbody></table>'
                    content+='<p>Players: '+ ' · '.join('<a href="'+link("/detail",kind="player",id=r["person_id"])+'">'+e(r["name"])+'</a>' for r in t["players"])+'</p>'
                    content+=table(t["players"])+section("Reported substitutions",table(t["substitutions"]))
                body+=section("Lineups & Rotation",content+"<p>"+e(lineup["note"])+"</p>")
            else:body+=section("Lineups & Rotation","<p>ยังไม่มีข้อมูลที่ยืนยันแล้ว</p>")
        if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='vb6_rally_snapshots'").fetchone():
            sources=conn.execute("""SELECT DISTINCT r.source_id,s.name FROM vb6_rally_snapshots r JOIN vb2_sources s ON s.id=r.source_id
                WHERE r.match_id=? AND s.import_permission IN ('owned','licensed','open_license') AND trim(s.permission_note)<>'' ORDER BY s.name""",(ident,)).fetchall()
            if sources:
                sid=integer(p,"rally_source",sources[0][0])
                if sid not in {v[0] for v in sources}:raise ValueError("Unknown rally source")
                no=integer(p,"rally_set",1)
                form='<form action="/detail"><input type="hidden" name="kind" value="match"><input type="hidden" name="id" value="'+e(ident)+'"><label>Source<select name="rally_source">'
                form+=''.join('<option value="'+e(v)+'"'+(' selected' if v==sid else '')+'>'+e(name)+'</option>' for v,name in sources)
                form+='</select></label><label>Set<select name="rally_set">'
                form+=''.join('<option value="'+str(n)+'"'+(' selected' if n==no else '')+'>Set '+str(n)+'</option>' for n in range(1,6))
                form+='</select></label><button>Filter</button></form>'
                try:
                    rally=rally_history(conn,ident,sid,datetime.now(timezone.utc).isoformat(),set_no=no)
                except ValueError:
                    rally=None
                    form+='<p>Point history conflicts or incomplete final score; review required.</p>'
                if rally:
                    rows=rally["rows"]
                    width=max(600,24*(len(rows)+1)+40)
                    scale=85/max(1,max(abs(r["difference"]) for r in rows))
                    chart='<div style="overflow-x:auto"><svg xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Team A minus Team B score advantage" width="'+str(width)+'" height="220" viewBox="0 0 '+str(width)+' 220">'
                    chart+='<line x1="25" y1="110" x2="'+str(width-15)+'" y2="110" stroke="currentColor" opacity=".5"/>'
                    for r in rows:
                        x=25+24*r["sequence"]
                        diff=r["difference"]
                        h=abs(diff)*scale
                        color="#2563eb" if diff>=0 else "#ea580c"
                        y=110-h if diff>=0 else 110
                        chart+='<rect x="'+str(x-7)+'" y="'+str(y)+'" width="14" height="'+str(max(h,1))+'" fill="'+color+'"/>'
                        chart+='<text x="'+str(x)+'" y="'+str(y-5 if diff>=0 else y+h+12)+'" text-anchor="middle" font-size="10" fill="currentColor">'+str(diff)+'</text>'
                        chart+='<text x="'+str(x)+'" y="210" text-anchor="middle" font-size="10" fill="currentColor">'+str(r["sequence"])+'</text>'
                    chart+='</svg></div><p>Blue: A leads. Orange: B leads. X: point sequence.</p>'
                    body+=section("Point by Point / Match History",form+cards(rally["summary"])+chart+table(rows)+"<p>"+e(rally["note"])+"</p>")
                else:body+=section("Point by Point / Match History",form+"<p>No verified complete point history for this set.</p>")
            else:body+=section("Point by Point / Match History","<p>ยังไม่มีข้อมูลที่ยืนยันแล้ว</p>")
        total=0
    else:raise ValueError("Unknown detail")
    return page_html(kind,body+pagination("/detail",p,page,total,50))
def daily_page(conn,p):
    from zoneinfo import ZoneInfo
    now=datetime.now(timezone.utc)
    day=p.get("day") or now.astimezone(ZoneInfo("Asia/Bangkok")).date().isoformat()
    upcoming=p.get("upcoming")=="1"
    days=integer(p,"days",30 if upcoming else 1)
    gender=p.get("gender") or None
    country=p.get("country") or None
    cid=integer(p,"competition_id",0) or None
    season=integer(p,"season_id",0) or None
    source=integer(p,"standing_source_id",0) or None
    window=integer(p,"window",5)
    side=p.get("side","overall")
    phase=p.get("phase") or None
    pool=p.get("pool") or None
    page=integer(p,"page",1)
    data=daily_center(conn,day,now.isoformat(),days=days,country=country,gender=gender,
        competition_id=cid,season_id=season,window=window,side=side,standing_source_id=source,
        phase=phase,pool=pool,upcoming=upcoming,page=page)
    def select(key,values,current,placeholder=None):
        options=[("",placeholder)]+list(values) if placeholder is not None else list(values)
        return '<label>'+e(key)+'<select name="'+e(key)+'">'+''.join('<option value="'+e(v)+'"'+(' selected' if str(v)==str(current if current is not None else "") else '')+'>'+e(label)+'</option>' for v,label in options)+'</select></label>'
    countries=[r[0] for r in conn.execute("SELECT DISTINCT country FROM vb2_competitions WHERE discipline='indoor' AND country IS NOT NULL ORDER BY country")]
    leagues=conn.execute("SELECT id,name,country,gender FROM vb2_competitions WHERE discipline='indoor' ORDER BY country,name").fetchall()
    seasons=conn.execute("SELECT s.id,s.label,c.name FROM vb2_seasons s JOIN vb2_competitions c ON c.id=s.competition_id WHERE c.discipline='indoor' ORDER BY c.name,s.label DESC").fetchall()
    sources=conn.execute("SELECT id,name FROM vb2_sources WHERE import_permission IN ('owned','licensed','open_license') AND trim(permission_note)<>'' ORDER BY name").fetchall()
    form='<form action="/daily"><input type="hidden" name="upcoming" value="'+("1" if upcoming else "0")+'"><label>Bangkok date<input type="date" name="day" value="'+e(day)+'"></label><label>Days<input type="number" name="days" min="1" max="31" value="'+str(days)+'"></label>'
    form+=select("country",[(v,v) for v in countries],country,"All countries")
    form+=select("gender",[("M","Men"),("W","Women")],gender,"All genders")
    form+=select("competition_id",[(r[0],str(r[2])+" · "+r[1]+" · "+r[3]) for r in leagues],cid,"All leagues")
    form+=select("season_id",[(r[0],r[2]+" · "+r[1]) for r in seasons],season,"All seasons")
    form+=select("window",[(v,str(v)) for v in (5,10,15,20,25)],window)
    form+=select("side",[(v,v.title()) for v in ("overall","home","away")],side)
    form+=select("standing_source_id",sources,source,"No standings source selected")
    for k,v in (("phase",phase),("pool",pool)):
        form+='<label>'+e(k)+'<input name="'+k+'" value="'+e(v or "")+'"></label>'
    form+='<button>Filter</button></form><p>Standings: select approved league, season, source, phase and pool together.</p>'
    rows=[]
    for r in data["rows"]:
        q=dict(r)
        for k in ("form_a","form_b","h2h"):
            v=q[k]
            q[k]=(str(v["wins"])+"W / "+str(v["losses"])+"L ("+str(v["played"])+") · "+" ".join(v["form"])) if v else None
        rows.append(q)
    body=form+cards({"Stored matches":data["total"],"Undated records in filter":data["undated_in_filter"]})
    body+=section("Leagues / first and last kickoff",table(data["groups"]))
    body+=section("Daily Matches",table(rows,detail="match")+pagination("/daily",p,page,data["total"],50))
    body+=section("Column coverage (current page)",table([{"column":k,**v} for k,v in data["page_coverage"].items()]))
    return page_html("Upcoming Matches" if upcoming else "Daily Matches",body+"<p>"+e(data["note"])+"</p>")

def select_field(key,options,current,placeholder=None):
    options=([("",placeholder)] if placeholder is not None else [])+list(options)
    return '<label>'+e(key)+'<select name="'+e(key)+'">'+''.join('<option value="'+e(v)+'"'+(' selected' if str(v)==str(current if current is not None else "") else '')+'>'+e(label)+'</option>' for v,label in options)+'</select></label>'

def window_filter(p):
    return "all" if p.get("window")=="all" else integer(p,"window",5)

def season_page(conn,p):
    seasons=conn.execute("""SELECT s.id,s.label,c.name,c.country,c.gender FROM vb2_seasons s
        JOIN vb2_competitions c ON c.id=s.competition_id WHERE c.discipline='indoor' ORDER BY c.country,c.name,s.label DESC""").fetchall()
    sid=integer(p,"season_id",0) or None
    window=window_filter(p);side=p.get("side","overall");tab=p.get("tab","fixtures")
    if tab not in ("fixtures","results","review","form","standings"):raise ValueError("Unknown season tab")
    form='<form action="/season-center">'+select_field("season_id",[(r[0],str(r[3])+" · "+r[2]+" · "+r[4]+" · "+r[1]) for r in seasons],sid,"Select season")
    form+=select_field("tab",[(v,v.title()) for v in ("fixtures","results","review","form","standings")],tab)
    form+=select_field("window",[(v,str(v)) for v in (5,10,15,20,25,"all")],window)+select_field("side",[(v,v.title()) for v in ("overall","home","away")],side)
    scopes=[]
    if sid:
        if sid not in {r[0] for r in seasons}:raise ValueError("Unknown indoor season")
        approved={b["sourceId"] for r in priority_mapping(conn)["rows"] if r["state"]=="bound" and sid in {s["id"] for s in r["seasons"]} for b in r["approved_bindings"]}
        if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='vb6_standing_snapshots'").fetchone():
            scopes=[tuple(r) for r in conn.execute("""SELECT DISTINCT o.source_id,o.phase,o.pool,z.name FROM vb6_standing_snapshots o
                JOIN vb2_sources z ON z.id=o.source_id WHERE o.season_id=? AND z.import_permission IN ('owned','licensed','open_license')
                AND trim(z.permission_note)<>'' ORDER BY z.name,o.phase,o.pool""",(sid,)) if r[0] in approved]
    import json
    scope_key=p.get("standing_scope","")
    keys={json.dumps(list(r[:3]),ensure_ascii=False,separators=(",",":")):r for r in scopes}
    form+=select_field("standing_scope",[(k,r[3]+" · "+r[1]+" · "+r[2]) for k,r in keys.items()],scope_key,"Select approved standings scope")
    form+='<button>Show</button></form>'
    if not sid:return page_html("Season Center",form+"<p>Select a stored season first.</p>")
    if scope_key and scope_key not in keys:raise ValueError("Unknown standings scope")
    src,phase,pool=keys[scope_key][:3] if scope_key else (None,None,None)
    page=integer(p,"page",1)
    result=league_center(conn,sid,datetime.now(timezone.utc).isoformat(),window=window,side=side,page=page,page_size=50,
        standing_source_id=src if tab=="standings" else None,phase=phase,pool=pool,view=tab)
    if result is None:return None
    nav='<div class="quick-links">'+''.join('<a class="button" href="'+link("/season-center",**{**p,"season_id":sid,"tab":v,"page":1})+'">'+e(v.title())+'</a>' for v in ("fixtures","results","review","form","standings"))+'</div>'
    body=form+cards(result["season"])+nav
    if tab in ("fixtures","results","review"):
        data=result[tab]
        rows=[{"id":r["match_id"],"start_bangkok":r["start_bangkok"],"team_a":r["team_a"],"team_b":r["team_b"],"status":r["status"],"score":r["final_score"],"round":r["round"]} for r in data["rows"]]
        body+=section(tab.title(),table(rows,"match")+pagination("/season-center",p,page,data["total"],50))
    elif tab=="form":
        fields=("played","wins","losses","win_rate_percent","sets_for","sets_against","sets_difference","missing_result_evidence")
        rows=[{"id":r["team_id"],"team":r["team"],**{k:r[k] for k in fields},"form":" ".join(r["form"])} for r in result["form"]["rows"]]
        body+=section("Observed form — not official ranks",table(rows,"team"))
    else:
        official=result["official_standings"]
        body+=section("Official standings",table([{"id":r["team_id"],**r} for r in official["rows"]],"team") if official else "<p>No approved standings snapshot for selected scope.</p>")
    return page_html("Season Center",body+"<p>"+e(result["note"])+"</p>")

def h2h_page(conn,p):
    from volleyball_source_integration_v2 import _stamp
    now=datetime.now(timezone.utc)
    mid=integer(p,"match_id",0) or None
    sid=integer(p,"season_id",0) or None
    a=integer(p,"team_a",0) or None;b=integer(p,"team_b",0) or None
    if mid:
        m=match_detail(conn,mid)
        if not m:return None
        a,b,sid=m["home_id"],m["away_id"],m["season_id"]
        if not m["start_utc"]:raise ValueError("Match has no verified kickoff")
        now=min(now,_stamp(m["start_utc"]))
    teams=conn.execute("SELECT id,name,gender,country FROM vb2_teams WHERE discipline='indoor' ORDER BY name,id").fetchall()
    options=[(r[0],r[1]+" · "+r[2]+" · "+str(r[3] or "")) for r in teams]
    seasons=conn.execute("SELECT s.id,c.name,s.label FROM vb2_seasons s JOIN vb2_competitions c ON c.id=s.competition_id WHERE c.discipline='indoor' ORDER BY c.name,s.label DESC").fetchall()
    window=window_filter(p);side=p.get("side","overall");page=integer(p,"page",1)
    form='<form action="/h2h">'
    if mid:form+='<input type="hidden" name="match_id" value="'+str(mid)+'"><p>Pre-match scope fixed to selected fixture.</p>'
    else:
        form+=select_field("team_a",options,a,"Select team A")+select_field("team_b",options,b,"Select team B")+select_field("season_id",[(r[0],r[1]+" · "+r[2]) for r in seasons],sid,"All stored seasons")
    form+=select_field("window",[(v,str(v)) for v in (5,10,15,20,25,"all")],window)+select_field("side",[(v,v.title()) for v in ("overall","home","away")],side)+'<button>Compare</button></form>'
    if not a or not b:return page_html("H2H Center",form)
    if not {a,b}<={r[0] for r in teams}:raise ValueError("Unknown indoor teams")
    result=h2h(conn,a,b,now.isoformat(),season_id=sid,window=window,side=side,page=page,page_size=25)
    comparison=result["comparison"]
    fields=("played","wins","losses","win_rate_percent","sets_for","sets_against","sets_difference")
    rows=[{"metric":k,"team_a":comparison["team_a"][k],"team_b":comparison["team_b"][k]} for k in fields]
    hist=result["history"]
    history_rows=[{"id":r["match_id"],**r} for r in hist["rows"]]
    return page_html("H2H Center",form+cards({"Team A":result["team_a"]["team"],"Team B":result["team_b"]["team"],"Cutoff UTC":now.isoformat()})+section("Comparison",table(rows))+section("Meeting history",table(history_rows,"match")+pagination("/h2h",p,page,hist["total"],25))+"<p>"+e(result["note"])+"</p>")

def statistics_coverage_page(conn,p):
    from volleyball_historical_statistics_v629 import audit
    country=p.get("country","");gender=p.get("gender","")
    data=audit(conn,datetime.now(timezone.utc).isoformat(),country=country,gender=gender)
    rows=[]
    for r in data["rows"]:
        base={k:r[k] for k in ("country","league","gender","season","mapping_state")}
        stats=r["statistics"]
        if stats is None:
            rows.append({**base,"column":"no stored season","present":None,"applicable_stored":None,"coverage_percent":None,"additional_needed":None})
            continue
        for k,v in stats["columns"].items():rows.append({**base,"column":k,**v})
        for scope,windows in stats["form_windows"].items():
            for w,v in windows.items():rows.append({**base,"column":"form "+scope+" "+w,**v})
        for w,v in stats["h2h_windows"].items():rows.append({**base,"column":"H2H "+w,**v})
    from volleyball_priority_mapping_v6 import mapping
    countries=sorted({r["country"] for r in mapping(conn)["rows"]})
    form='<form action="/statistics-coverage">'+select_field("country",[(v,v) for v in countries],country,"All countries")+select_field("gender",[("M","Men"),("W","Women")],gender,"All genders")+'<button>Filter</button></form>'
    return page_html("Historical Statistics Coverage",form+cards({"Target %":90,"Report rows":len(rows),"Missing statistics tables":len(data["missing_stat_tables"])})+section("Evidence-backed stored statistics",table(rows))+"<p>"+e(data["note"])+"</p>")

def coverage_page(conn,p):
    data=historical_coverage(conn,datetime.now(timezone.utc).isoformat())
    country=p.get("country","");gender=p.get("gender","")
    form='<form action="/coverage">'+select_field("country",[(v,v) for v in sorted({r["country"] for r in data["rows"]})],country,"All countries")+select_field("gender",[("M","Men"),("W","Women")],gender,"All genders")+'<button>Filter</button></form>'
    rows=[]
    for r in data["rows"]:
        if (country and r["country"]!=country) or (gender and r["gender"]!=gender):continue
        for k,v in r["columns"].items():
            n=v["applicable_stored"];a=v["present"]
            rows.append({"country":r["country"],"league":r["league"],"gender":r["gender"],"season":r["season"],"mapping":r["mapping_state"],"column":k,**v,"additional_needed":max(0,(9*n+9)//10-a) if n else None})
    return page_html("Priority A Coverage",form+'<p><a href="/statistics-coverage">Historical Statistics Coverage</a></p>'+cards({"Target %":90,"Report rows":len(rows)})+section("Stored data coverage",table(rows))+"<p>"+e(data["note"])+"</p>")

def canonical_audit_page(conn,p):
    from volleyball_canonical_binding_audit_v635 import audit
    data=audit(conn)
    if data["state"]!="audited":
        return page_html("250 League Binding Audit","<p>Required database schema is missing. No bindings verified.</p>"+table([{"missing_table":v} for v in data["missingTables"]]))
    area=p.get("priority","");gender=p.get("gender","");country=p.get("country","");state=p.get("state","")
    rows=data["rows"]
    form='<form action="/canonical-audit">'+select_field("priority",[(v,v) for v in ("A","B","C","D")],area,"All priorities")+select_field("gender",[("M","Men"),("W","Women")],gender,"All genders")+select_field("country",[(v,v) for v in sorted({r["country"] for r in rows})],country,"All countries")+select_field("state",[(v,v) for v in sorted(data["states"])],state,"All states")+'<button>Filter</button></form>'
    selected=[r for r in rows if (not area or r["priority"]==area) and (not gender or r["gender"]==gender) and (not country or r["country"]==country) and (not state or r["state"]==state)]
    items=[{**{k:r[k] for k in ("key","priority","country","gender","league","state","canonicalId")},
            "seasons":len(r["seasons"]),"configured_valid":r["validConfiguredBindings"],
            "review_proposals":len(r["registryReviewProposals"])} for r in selected]
    body=cards({"Targets":data["targetCompetitions"],"Valid configured leagues":data["configuredValidLeagues"],
                "Review proposals":data["leaguesWithRegistryReviewProposals"],"Filtered":len(items)})
    body+=form+section("Binding status",table(items))+"<p>"+e(data["note"])+"</p>"
    return page_html("250 League Binding Audit",body)

def season_inventory_page(conn,p):
    from volleyball_season_inventory_v636 import build
    data=build(conn,datetime.now(timezone.utc).isoformat())
    if data["state"]!="audited":
        return page_html("250 League Season Inventory","<p>Required database schema is missing. No season coverage verified.</p>"+table([{"missing_table":v} for v in data["missingTables"]]))
    rows=data["rows"]
    priority=p.get("priority","");country=p.get("country","");gender=p.get("gender","");season=p.get("season","")
    form='<form action="/season-inventory">'+select_field("priority",[(v,v) for v in ("A","B","C","D")],priority,"All priorities")+select_field("country",[(v,v) for v in sorted({r["country"] for r in rows})],country,"All countries")+select_field("gender",[("M","Men"),("W","Women")],gender,"All genders")+select_field("season",[(v,v) for v in sorted({s["label"] for r in rows for s in r["seasons"]},reverse=True)],season,"All seasons")+'<button>Filter</button></form>'
    items=[]
    for r in rows:
        if (priority and r["priority"]!=priority) or (country and r["country"]!=country) or (gender and r["gender"]!=gender):continue
        common={k:r[k] for k in ("key","priority","country","gender","league")}
        for s in r["seasons"] or [{"label":None,"state":r["state"]}]:
            if season and s["label"]!=season:continue
            items.append({**common,"season":s["label"],"state":s["state"],
                          **{k:s.get(k) for k in ("storedFixtures","upcomingStored","completedDated","missingOrInvalidDate","pastScheduled","futureCompletedConflict","reviewedCommonSourceCount","verifiedCoveragePct")}})
    body=cards({"Targets":data["targetCompetitions"],"Stored seasons":data["storedSeasons"],
                "Reviewed season sources":data["seasonsWithReviewedCommonSource"],"Upcoming stored":data["upcomingStored"]})
    body+=form+section("Season readiness",table(items))+"<p>"+e(data["note"])+"</p>"
    return page_html("250 League Season Inventory",body)

def team_inventory_page(conn,p):
    from volleyball_team_inventory_v637 import build
    data=build(conn,datetime.now(timezone.utc).isoformat())
    if data["state"]!="audited":
        return page_html("250 League Team Inventory","<p>Required database schema is missing.</p>"+table([{"missing_table":v} for v in data["missingTables"]]))
    rows=data["rows"]
    priority=p.get("priority","");country=p.get("country","");gender=p.get("gender","");season=p.get("season","");query=p.get("q","").casefold()
    form='<form action="/team-inventory">'+select_field("priority",[(v,v) for v in ("A","B","C","D")],priority,"All priorities")+select_field("country",[(v,v) for v in sorted({r["country"] for r in rows})],country,"All countries")+select_field("gender",[("M","Men"),("W","Women")],gender,"All genders")+select_field("season",[(v,v) for v in sorted({s["label"] for r in rows for s in r["seasons"]},reverse=True)],season,"All seasons")+'<label>Team <input name="q" value="'+e(p.get("q",""))+'"></label><button>Filter</button></form>'
    league_key=p.get("league_key","")
    form=form.replace("<button>Filter</button>",select_field("league_key",[(r["key"],r["league"]+" · "+r["country"]+" · "+r["gender"]) for r in rows if (not priority or r["priority"]==priority) and (not country or r["country"]==country) and (not gender or r["gender"]==gender)],league_key,"All leagues")+"<button>Filter</button>")
    items=[]
    for r in rows:
        if (priority and r["priority"]!=priority) or (country and r["country"]!=country) or (gender and r["gender"]!=gender):continue
        if league_key and r["key"]!=league_key:continue
        common={k:r[k] for k in ("key","priority","country","gender","league")}
        for s in r["seasons"]:
            if season and s["label"]!=season:continue
            for t in s["teams"]:
                if query and query not in str(t["name"] or "").casefold():continue
                items.append({**common,"season":s["label"],"seasonId":s["seasonId"],"id":t["teamId"],"team":t["name"],"team_country":t.get("country"),"state":t["state"],
                    **{k:t.get(k) for k in ("membershipBasis","storedFixtures","homeFixtures","awayFixtures","upcomingStored","completedDated","rosterPeopleObserved","commonSourceCount")}})
    page=integer(p,"page",1)
    if page<1:raise ValueError("Invalid page")
    size=50
    body=cards({"Targets":data["targetCompetitions"],"Distinct observed teams":data["distinctStoredTeamIds"],"Team-season memberships":data["observedTeamSeasonMemberships"],"Reviewed memberships":data["reviewedTeamSeasonMemberships"],"Filtered":len(items)})
    body+=form+section("Team readiness",table(items[(page-1)*size:page*size],detail="team"))+pagination("/team-inventory",p,page,len(items),size)+"<p>"+e(data["note"])+"</p>"
    body+=section("Season team profiles","<p>"+" · ".join('<a href="'+link("/team-profile",league_key=r["key"],season_id=r["seasonId"],team_id=r["id"])+'">'+e(str(r["team"])+" · "+r["season"])+'</a>' for r in items[(page-1)*size:page*size] if r["state"] not in ("missing_team","scope_conflict","identity_incomplete","duplicate_identity_review"))+"</p>")
    return page_html("250 League Team Inventory",body)

def upcoming_inventory_page(conn,p):
    from volleyball_upcoming_inventory_v638 import build
    from volleyball_canonical_binding_audit_v635 import audit
    base=audit(conn)
    priority=p.get("priority") or None
    country=p.get("country") or None
    gender=p.get("gender") or None
    league_key=p.get("league_key") or None
    season=p.get("season") or None
    team_id=integer(p,"team_id",0) or None
    page=integer(p,"page",1)
    days=integer(p,"days",30)
    data=build(conn,datetime.now(timezone.utc).isoformat(),start_day=p.get("start_day") or None,
               days=days,priority=priority,country=country,gender=gender,league_key=league_key,
               season=season,team_id=team_id,page=page)
    if data["state"]!="audited":
        return page_html("250 League Upcoming Fixtures","<p>Required database schema is missing.</p>"+table([{"missing_table":v} for v in data["missingTables"]]))
    targets=base["rows"]
    league_options=[(r["key"],r["country"]+" · "+r["league"]+" · "+r["gender"]) for r in targets
                    if (not country or r["country"]==country) and (not gender or r["gender"]==gender)
                    and (not priority or r["priority"]==priority)]
    form='<form action="/upcoming-inventory"><label>Start date <input type="date" name="start_day" value="'+e(data["startDay"])+'"></label><label>Days <input type="number" min="1" max="366" name="days" value="'+e(days)+'"></label>'
    form+=select_field("priority",[(v,v) for v in "ABCD"],priority,"All priorities")
    form+=select_field("country",[(v,v) for v in sorted({r["country"] for r in targets})],country,"All countries")
    form+=select_field("gender",[("M","Men"),("W","Women")],gender,"All genders")
    form+=select_field("league_key",league_options,league_key,"All leagues")
    form+=select_field("season",[(v,v) for v in sorted({s["label"] for r in targets for s in r["seasons"]},reverse=True)],season,"All seasons")
    form+='<label>Team ID <input type="number" min="1" name="team_id" value="'+e(team_id if team_id is not None else "")+'"></label><button>Filter</button></form>'
    body=cards({"Targets":data["targetCompetitions"],"Selected leagues":data["selectedCompetitions"],
                "Upcoming stored":data["total"],"Leagues with fixtures":data["leaguesWithUpcoming"],
                "Reviewed identities":data["reviewedIdentityFixtures"]})
    body+=form+section("Fixture gaps",cards(data["gaps"]))
    body+=section("League daily first / last kickoff (Bangkok)",table(data["groups"]))
    body+=section("Upcoming fixtures (Bangkok)",table(data["rows"],detail="match"))
    body+=pagination("/upcoming-inventory",p,page,data["total"],data["pageSize"])+"<p>"+e(data["note"])+"</p>"
    return page_html("250 League Upcoming Fixtures",body)

def history_inventory_page(conn,p):
    from volleyball_history_inventory_v639 import build
    from volleyball_canonical_binding_audit_v635 import audit
    base=audit(conn)
    priority=p.get("priority") or None
    country=p.get("country") or None
    gender=p.get("gender") or None
    league_key=p.get("league_key") or None
    season=p.get("season") or None
    team_id=integer(p,"team_id",0) or None
    page=integer(p,"page",1)
    days=integer(p,"days",90)
    data=build(conn,datetime.now(timezone.utc).isoformat(),start_day=p.get("start_day") or None,
               days=days,priority=priority,country=country,gender=gender,league_key=league_key,
               season=season,team_id=team_id,page=page)
    if data["state"]!="audited":
        return page_html("250 League Historical Results","<p>Required database schema is missing.</p>"+table([{"missing_table":v} for v in data["missingTables"]]))
    targets=base["rows"]
    options=[(r["key"],r["country"]+" · "+r["league"]+" · "+r["gender"]) for r in targets
             if (not country or r["country"]==country) and (not gender or r["gender"]==gender)
             and (not priority or r["priority"]==priority)]
    form='<form action="/history-inventory"><label>Start date <input type="date" name="start_day" value="'+e(data["startDay"])+'"></label><label>Days <input type="number" min="1" max="3660" name="days" value="'+e(days)+'"></label>'
    form+=select_field("priority",[(v,v) for v in "ABCD"],priority,"All priorities")
    form+=select_field("country",[(v,v) for v in sorted({r["country"] for r in targets})],country,"All countries")
    form+=select_field("gender",[("M","Men"),("W","Women")],gender,"All genders")
    form+=select_field("league_key",options,league_key,"All leagues")
    form+=select_field("season",[(v,v) for v in sorted({s["label"] for r in targets for s in r["seasons"]},reverse=True)],season,"All seasons")
    form+='<label>Team ID <input type="number" min="1" name="team_id" value="'+e(team_id if team_id is not None else "")+'"></label><button>Filter</button></form>'
    body=cards({"Targets":data["targetCompetitions"],"Selected leagues":data["selectedCompetitions"],
                "Stored results":data["total"],"Leagues with results":data["leaguesWithResults"]})
    body+=form+section("Result gaps",cards(data["gaps"]))
    body+=section("Stored data coverage",table([{"field":k,**v} for k,v in data["storedCoverage"].items()]))
    body+=section("Historical results (Bangkok)",table(data["rows"],detail="match"))
    body+=pagination("/history-inventory",p,page,data["total"],data["pageSize"])+"<p>"+e(data["note"])+"</p>"
    return page_html("250 League Historical Results",body)

def standings_inventory_page(conn,p):
    from volleyball_standings_inventory_v640 import build
    from volleyball_canonical_binding_audit_v635 import audit
    base=audit(conn)
    priority=p.get("priority") or None
    country=p.get("country") or None
    gender=p.get("gender") or None
    league_key=p.get("league_key") or None
    season=p.get("season") or None
    scope=p.get("scope") or None
    source_id=integer(p,"source_id",0) or None
    phase=p.get("phase") or None
    pool=p.get("pool") or None
    page=integer(p,"page",1)
    data=build(conn,datetime.now(timezone.utc).isoformat(),priority=priority,country=country,
               gender=gender,league_key=league_key,season=season,scope=scope,source_id=source_id,
               phase=phase,pool=pool,page=page)
    if data["state"]!="audited":
        return page_html("250 League Standings","<p>Required database schema is missing.</p>"+table([{"missing_table":v} for v in data["missingTables"]]))
    targets=base["rows"]
    options=[(r["key"],r["country"]+" · "+r["league"]+" · "+r["gender"]) for r in targets
             if (not country or r["country"]==country) and (not gender or r["gender"]==gender)
             and (not priority or r["priority"]==priority)]
    form='<form action="/standings-inventory">'
    form+=select_field("priority",[(v,v) for v in "ABCD"],priority,"All priorities")
    form+=select_field("country",[(v,v) for v in sorted({r["country"] for r in targets})],country,"All countries")
    form+=select_field("gender",[("M","Men"),("W","Women")],gender,"All genders")
    form+=select_field("league_key",options,league_key,"All leagues")
    form+=select_field("season",[(v,v) for v in sorted({s["label"] for r in targets for s in r["seasons"]},reverse=True)],season,"All seasons")
    form+=select_field("scope",[(v,v.title()) for v in ("overall","home","away")],scope,"All scopes")
    for key,value,label in (("source_id",source_id,"Source ID"),("phase",phase,"Phase"),("pool",pool,"Pool")):
        form+='<label>'+e(label)+' <input name="'+e(key)+'" value="'+e(value if value is not None else "")+'"></label>'
    form+='<button>Filter</button></form>'
    body=cards({"Targets":data["targetCompetitions"],"Selected leagues":data["selectedCompetitions"],
                "Leagues with reviewed tables":data["leaguesWithReviewedTables"],"Reviewed tables":data["reviewedTableCount"]})
    body+=form+section("Standings quality gaps",cards(data["gaps"]))
    body+=section("Latest snapshots by source and scope",table(data["tables"]))
    body+=section("Standings and rank changes",table(data["rows"]))
    body+=pagination("/standings-inventory",p,page,data["total"],data["pageSize"])+"<p>"+e(data["note"])+"</p>"
    return page_html("250 League Standings",body)

def opponent_rank_page(conn,p,graph=False,odds_graph=False):
    graph=graph or odds_graph
    route="/odds-graph" if odds_graph else "/ranking-graph" if graph else "/opponent-rank"
    title="250 League Ranking & Odds Graph" if odds_graph else "250 League Ranking Graph" if graph else "250 League Historical Opponent Ranking"
    from volleyball_opponent_rank_v641 import build
    from volleyball_canonical_binding_audit_v635 import audit
    base=audit(conn)
    priority=p.get("priority") or None
    country=p.get("country") or None
    gender=p.get("gender") or None
    league_key=p.get("league_key") or None
    season=p.get("season") or None
    team_id=integer(p,"team_id",0) or None
    source_id=integer(p,"source_id",0) or None
    odds_source_id=integer(p,"odds_source_id",0) or None if odds_graph else None
    bookmaker=p.get("bookmaker","") if odds_graph else ""
    phase=p.get("phase") or None
    pool=p.get("pool") or None
    page=integer(p,"page",1)
    days=integer(p,"days",366 if graph else 90)
    window=integer(p,"window",25) if graph else 25
    if graph and window not in (5,10,15,20,25):raise ValueError("Invalid chart window")
    data=build(conn,datetime.now(timezone.utc).isoformat(),start_day=p.get("start_day") or None,
               days=days,priority=priority,country=country,gender=gender,league_key=league_key,
               season=season,team_id=team_id,source_id=source_id,phase=phase,pool=pool,page=page)
    if data["state"]!="audited":
        return page_html(title,"<p>Required database schema is missing.</p>"+table([{"missing_table":v} for v in data["missingTables"]]))
    targets=base["rows"]
    options=[(r["key"],r["country"]+" · "+r["league"]+" · "+r["gender"]) for r in targets
             if (not country or r["country"]==country) and (not gender or r["gender"]==gender)
             and (not priority or r["priority"]==priority)]
    form='<form action="'+route+'"><label>Start date <input type="date" name="start_day" value="'+e(data["startDay"])+'"></label><label>Days <input type="number" min="1" max="3660" name="days" value="'+e(days)+'"></label>'
    form+=select_field("priority",[(v,v) for v in "ABCD"],priority,"All priorities")
    form+=select_field("country",[(v,v) for v in sorted({r["country"] for r in targets})],country,"All countries")
    form+=select_field("gender",[("M","Men"),("W","Women")],gender,"All genders")
    form+=select_field("league_key",options,league_key,"All leagues")
    form+=select_field("season",[(v,v) for v in sorted({s["label"] for r in targets for s in r["seasons"]},reverse=True)],season,"All seasons")
    for key,value,label in (("team_id",team_id,"Team ID"),("source_id",source_id,"Source ID"),("phase",phase,"Phase"),("pool",pool,"Pool")):
        form+='<label>'+e(label)+' <input name="'+e(key)+'" value="'+e(value if value is not None else "")+'"></label>'
    if graph:form+=select_field("window",[(v,str(v)) for v in (5,10,15,20,25)],window)
    if odds_graph:
        form+='<label>Odds source ID <input type="number" min="1" name="odds_source_id" value="'+e(odds_source_id or "")+'"></label><label>Bookmaker <input name="bookmaker" value="'+e(bookmaker)+'"></label>'
    form+='<button>Filter</button></form>'
    body=cards({"Targets":data["targetCompetitions"],"Stored matches":data["total"],"Rank pairs":data["rankPairsAvailable"],
                "Stored coverage %":data["rankPairStoredCoveragePct"],"Additional to 90%":data["additionalPairsTo90"]})
    body+=form+section("Rank availability",cards(data["rankStates"]))+section("Data gaps",cards(data["gaps"]))
    if graph:
        from volleyball_rank_graph_v649 import build as graph_build,svg
        if not league_key or not season or team_id is None:
            return page_html(title,body+"<p>Select a league, season and team ID for the ranking graph.</p>")
        if not any(k==league_key for k,_ in options):
            raise ValueError("League outside selected filters")
        extra={}
        if odds_graph:
            from volleyball_odds_graph_v650 import build as graph_build,svg
            if not odds_source_id or not bookmaker.strip():
                return page_html(title,body+"<p>Select an odds source ID and bookmaker. No automatic source mixing.</p>")
            extra={"odds_source_id":odds_source_id,"bookmaker":bookmaker}
        chart=graph_build(conn,data["asOf"],league_key=league_key,season=season,team_id=team_id,
                          window=window,start_day=data["startDay"],days=days,source_id=source_id,phase=phase,pool=pool,**extra)
        if chart["state"]!="audited":
            return page_html(title,body+table([{"missing_table":v} for v in chart["missingTables"]]))
        if odds_graph:
            body+=cards({"Available odds pairs":chart["pricePairs"],"Missing archive days":len(chart["missingArchiveDays"]),"Invalid archive days":len(chart["invalidArchiveDays"])})
        body+=cards({"Plotted matches":chart["plottedMatches"],"Available rank pairs":chart["rankPairs"]})
        body+=section("Aligned rank and historical odds" if odds_graph else "Dual-axis historical ranking",svg(chart["rows"]))
        body+=section("Match rank evidence",table(chart["rows"],detail="match"))
        return page_html(title,body+"<p>"+e(chart["note"])+"</p>"+("<p>"+e(chart["oddsNote"])+"</p>" if odds_graph else ""))
    if team_id is not None:body+=section("Opponent rank bands",table(data["opponentBands"]))
    body+=section("Historical ranks before kickoff",table(data["rows"],detail="match"))
    body+=pagination("/opponent-rank",p,page,data["total"],data["pageSize"])+"<p>"+e(data["note"])+"</p>"
    return page_html(title,body)

def form_inventory_page(conn,p):
    from volleyball_form_inventory_v642 import build
    from volleyball_canonical_binding_audit_v635 import audit
    base=audit(conn)
    priority=p.get("priority") or None
    country=p.get("country") or None
    gender=p.get("gender") or None
    league_key=p.get("league_key") or None
    season=p.get("season") or None
    team_id=integer(p,"team_id",0) or None
    side=p.get("side") or "overall"
    page=integer(p,"page",1)
    data=build(conn,datetime.now(timezone.utc).isoformat(),priority=priority,country=country,
               gender=gender,league_key=league_key,season=season,team_id=team_id,side=side,page=page)
    if data["state"]!="audited":
        return page_html("250 League Form Analysis","<p>Required database schema is missing.</p>"+table([{"missing_table":v} for v in data["missingTables"]]))
    targets=base["rows"]
    options=[(r["key"],r["country"]+" · "+r["league"]+" · "+r["gender"]) for r in targets
             if (not country or r["country"]==country) and (not gender or r["gender"]==gender)
             and (not priority or r["priority"]==priority)]
    form='<form action="/form-inventory">'
    form+=select_field("priority",[(v,v) for v in "ABCD"],priority,"All priorities")
    form+=select_field("country",[(v,v) for v in sorted({r["country"] for r in targets})],country,"All countries")
    form+=select_field("gender",[("M","Men"),("W","Women")],gender,"All genders")
    form+=select_field("league_key",options,league_key,"All leagues")
    form+=select_field("season",[(v,v) for v in sorted({s["label"] for r in targets for s in r["seasons"]},reverse=True)],season,"All seasons")
    form+=select_field("side",[(v,v.title()) for v in ("overall","home","away")],side)
    form+='<label>Team ID <input type="number" min="1" name="team_id" value="'+e(team_id if team_id is not None else "")+'"></label><button>Filter</button></form>'
    body=cards({"Targets":data["targetCompetitions"],"Selected leagues":data["selectedCompetitions"],
                "Team-season memberships":data["total"],"Blocked memberships":data["blockedMemberships"]})
    body+=form+section("Result eligibility",table(data["memberships"]))
    body+=section("Form windows 5 / 10 / 15 / 20 / 25",table(data["rows"]))
    body+=pagination("/form-inventory",p,page,data["total"],data["pageSize"])+"<p>"+e(data["note"])+"</p>"
    return page_html("250 League Form Analysis",body)

def team_comparison_page(conn,p):
    from volleyball_team_comparison_v643 import compare, BLOCKED
    from volleyball_team_inventory_v637 import build
    now=datetime.now(timezone.utc).isoformat()
    inventory=build(conn,now)
    if inventory["state"]!="audited":
        return page_html("250 League Team Comparison","<p>Required database schema is missing.</p>"+table([{"missing_table":v} for v in inventory["missingTables"]]))
    season_id=integer(p,"season_id",0) or None
    a=integer(p,"team_a",0) or None
    b=integer(p,"team_b",0) or None
    country=p.get("country") or None
    gender=p.get("gender") or None
    priority=p.get("priority") or None
    league_key=p.get("league_key") or None
    side=p.get("side") or None
    if side not in (None,"overall","home","away"):raise ValueError("Invalid side")
    targets=inventory["rows"]
    leagues=[r for r in targets if (not country or r["country"]==country) and (not gender or r["gender"]==gender) and (not priority or r["priority"]==priority)]
    selected=[r for r in leagues if not league_key or r["key"]==league_key]
    seasons=[(r,s) for r in selected for s in r["seasons"]]
    chosen=next((s for r,s in seasons if s["seasonId"]==season_id),None)
    teams=[(t["teamId"],t["name"]) for t in chosen["teams"] if t["state"] not in BLOCKED] if chosen else []
    form='<form action="/team-comparison">'
    form+=select_field("priority",[(v,v) for v in "ABCD"],priority,"All priorities")
    form+=select_field("country",[(v,v) for v in sorted({r["country"] for r in targets})],country,"All countries")
    form+=select_field("gender",[("M","Men"),("W","Women")],gender,"All genders")
    form+=select_field("league_key",[(r["key"],r["league"]+" · "+r["country"]+" · "+r["gender"]) for r in leagues],league_key,"All leagues")
    form+=select_field("season_id",[(s["seasonId"],r["league"]+" · "+s["label"]) for r,s in seasons],season_id,"Select season")
    form+=select_field("team_a",teams,a,"Select team A")+select_field("team_b",teams,b,"Select team B")
    form+=select_field("side",[(v,v.title()) for v in ("overall","home","away")],side,"All sides")
    form+='<button>Apply / Compare</button></form>'
    body=cards({"Targets":inventory["targetCompetitions"],"Selected leagues":len(selected),"Stored seasons":len(seasons)})+form
    if chosen is None or a is None or b is None:
        return page_html("250 League Team Comparison",body+"<p>Select a season and apply, then choose two distinct teams.</p>")
    if a not in dict(teams) or b not in dict(teams) or a==b:
        return page_html("250 League Team Comparison",body+"<p>Select two distinct eligible teams in this season.</p>")
    data=compare(conn,now,season_id,a,b)
    body+=section("Selected league and teams",table([{"league":data["league"]["league"],"key":data["league"]["key"],"season":data["season"],"teamA":data["teamA"]["name"],"teamB":data["teamB"]["name"]}]))
    body+=section("Result eligibility",table([data["teamA"],data["teamB"]]))
    def flatten(row):
        fields=("played","wins","losses","winRatePct","setsFor","setsAgainst","averageSetsFor","averageSetsAgainst","pointsSample","averagePointsFor","averagePointsAgainst","formNewestFirst","fullWindow")
        return {"window":row["window"],"sideA":row["sideA"],"sideB":row["sideB"],**{k+"A":row["teamA"][k] for k in fields},**{k+"B":row["teamB"][k] for k in fields}}
    rows=[r for r in data["rows"] if side is None or r["sideA"]==side]
    body+=section("Independent form",table([flatten(r) for r in rows if r["mode"]=="form"]))
    body+=section("Head-to-head",table([flatten(r) for r in rows if r["mode"]=="h2h"]))
    body+=section("Recent meetings",table([r for r in data["recentMeetings"] if side in (None,"overall") or r["sideA"]==side],detail="match"))
    body+="<p>"+e(data["note"])+"</p>"
    return page_html("250 League Team Comparison",body)

def stats_inventory_page(conn,p):
    from volleyball_stats_inventory_v644 import build
    from volleyball_canonical_binding_audit_v635 import audit
    priority=p.get("priority") or None
    country=p.get("country") or None
    gender=p.get("gender") or None
    league_key=p.get("league_key") or None
    season=p.get("season") or None
    match_id=integer(p,"match_id",0) or None
    source_id=integer(p,"source_id",0) or None
    page=integer(p,"page",1)
    data=build(conn,datetime.now(timezone.utc).isoformat(),priority=priority,country=country,gender=gender,
               league_key=league_key,season=season,match_id=match_id,source_id=source_id,page=page)
    if data["state"]!="audited":
        return page_html("250 League Statistics & Lineups","<p>Required database schema is missing.</p>"+table([{"missing_table":v} for v in data["missingTables"]]))
    targets=audit(conn)["rows"]
    options=[(r["key"],r["country"]+" · "+r["league"]+" · "+r["gender"]) for r in targets
             if (not country or r["country"]==country) and (not gender or r["gender"]==gender)
             and (not priority or r["priority"]==priority)]
    form='<form action="/stats-inventory">'
    form+=select_field("priority",[(v,v) for v in "ABCD"],priority,"All priorities")
    form+=select_field("country",[(v,v) for v in sorted({r["country"] for r in targets})],country,"All countries")
    form+=select_field("gender",[("M","Men"),("W","Women")],gender,"All genders")
    form+=select_field("league_key",options,league_key,"All leagues")
    form+=select_field("season",[(v,v) for v in sorted({s["label"] for r in targets for s in r["seasons"]},reverse=True)],season,"All seasons")
    for key,value,label in (("match_id",match_id,"Match ID"),("source_id",source_id,"Source ID")):
        form+='<label>'+e(label)+' <input type="number" min="1" name="'+e(key)+'" value="'+e(value if value is not None else "")+'"></label>'
    form+='<button>Filter</button></form>'
    body=cards({"Targets":data["targetCompetitions"],"Stored valid matches":data["storedMatches"],"Source / match rows":data["total"]})+form
    if data["missingOptionalTables"]:body+=section("Unavailable tables",table([{"table":v} for v in data["missingOptionalTables"]]))
    body+=section("Stored match coverage",table([{"field":k,**v} for k,v in data["coverage"].items()]))
    body+=section("Data gaps",cards(data["gaps"]))
    body+=section("Match and source readiness",table(data["rows"],detail="match"))
    body+=pagination("/stats-inventory",p,page,data["total"],data["pageSize"])
    for d in data["details"]:
        body+='<h3>Source '+e(d["sourceId"])+'</h3>'
        body+=section("Player statistics",table(d["players"]))
        body+=section("Team statistics by period (0 = match)",table(d["teamStats"]))
        body+=section("Starting lineup readiness",table(d["lineups"]))
    body+="<p>"+e(data["note"])+"</p>"
    return page_html("250 League Statistics & Lineups",body)

def league_modules_page(conn,p):
    from volleyball_league_modules_v645 import build,MODULES
    from volleyball_canonical_binding_audit_v635 import audit
    filters={k:p.get(k) or None for k in ("priority","country","gender","league_key")}
    data=build(conn,datetime.now(timezone.utc).isoformat(),**filters)
    if data["state"]!="audited":
        return page_html("250 League Module Center","<p>Required database schema is missing.</p>"+table([{"missing_table":v} for v in data["missingTables"]]))
    targets=audit(conn)["rows"]
    form='<form action="/league-modules">'
    form+=select_field("priority",[(v,v) for v in "ABCD"],filters["priority"],"All priorities")
    form+=select_field("country",[(v,v) for v in sorted({r["country"] for r in targets})],filters["country"],"All countries")
    form+=select_field("gender",[("M","Men"),("W","Women")],filters["gender"],"All genders")
    form+=select_field("league_key",[(r["key"],r["country"]+" · "+r["league"]+" · "+r["gender"]) for r in targets],filters["league_key"],"All leagues")
    form+='<button>Filter</button></form>'
    body=cards({"Target leagues":data["targetCompetitions"],"Modules per league":data["modulesPerLeague"],"Target cells":data["targetModuleCells"],"Selected leagues":data["selectedCompetitions"]})+form
    body+='<p><a class="button" href="'+link("/league-modules.csv",**{k:v for k,v in filters.items() if v})+'">Download filtered matrix CSV</a></p>'
    body+=section("Module states",cards(data["states"]))
    if filters["league_key"] and len(data["rows"])==1:
        r=data["rows"][0]
        body+=section("Selected league",table([{k:r[k] for k in ("key","priority","country","gender","league","bindingState","storedSeasons","storedFixtures","undatedFixtures")}]))
        for i,(key,name,route) in enumerate(MODULES,1):
            m=r["modules"][key]
            href=None
            if route=="/daily" and r["canonicalId"] is not None:href=link(route,competition_id=r["canonicalId"])
            elif route=="/canonical-audit":href=link(route,priority=r["priority"],country=r["country"],gender=r["gender"])
            elif route and route!="/daily":href=link(route,league_key=r["key"])
            body+=section(str(i)+". "+name,table([m])+('<p><a class="button" href="'+link("/daily-columns",league_key=r["key"])+'">Full daily columns</a></p>' if key=="daily" else "")+('<p><a class="button" href="'+href+'">Open module</a></p>' if href else "")+('<p><a class="button" href="'+link("/set-analysis",league_key=r["key"])+'">Set 1–5 analysis</a></p>' if key=="statistics" else ""))
    else:
        page=integer(p,"page",1)
        if not 1<=page<=100000:raise ValueError("Invalid page")
        size=25
        items=data["rows"][(page-1)*size:page*size]
        body+=section("League directory",table([{**{k:r[k] for k in ("key","priority","country","gender","league","bindingState","storedSeasons","storedFixtures")},
            **{name:r["modules"][key]["state"] for key,name,_ in MODULES}} for r in items]))
        body+='<p>'+ " · ".join('<a href="'+link("/league-modules",league_key=r["key"])+'">'+e(r["league"]+" ("+r["gender"]+")")+'</a>' for r in items)+'</p>'
        body+=pagination("/league-modules",p,page,len(data["rows"]),size)
    body+="<p>"+e(data["note"])+"</p>"
    return page_html("250 League Module Center",body)

def set_analysis_page(conn,p):
    from volleyball_set_analysis_v646 import build
    from volleyball_team_inventory_v637 import build as inventory
    from volleyball_team_comparison_v643 import BLOCKED
    now=datetime.now(timezone.utc).isoformat()
    data=inventory(conn,now)
    if data["state"]!="audited":
        return page_html("250 League Set Analysis","<p>Required database schema is missing.</p>"+table([{"missing_table":v} for v in data["missingTables"]]))
    key=p.get("league_key") or None
    country=p.get("country") or None
    gender=p.get("gender") or None
    priority=p.get("priority") or None
    side=p.get("side") or "overall"
    if side not in ("overall","home","away"):raise ValueError("Invalid side")
    sid=integer(p,"season_id",0) or None
    tid=integer(p,"team_id",0) or None
    oid=integer(p,"opponent_id",0) or None
    targets=data["rows"]
    leagues=[r for r in targets if (not country or r["country"]==country) and (not gender or r["gender"]==gender) and (not priority or r["priority"]==priority)]
    seasons=[(r,s) for r in leagues if not key or key==r["key"] for s in r["seasons"]]
    chosen=next((s for r,s in seasons if s["seasonId"]==sid),None)
    teams=[(t["teamId"],t["name"]) for t in chosen["teams"] if t["state"] not in BLOCKED] if chosen else []
    form='<form action="/set-analysis">'
    form+=select_field("priority",[(v,v) for v in "ABCD"],priority,"All priorities")
    form+=select_field("country",[(v,v) for v in sorted({r["country"] for r in targets})],country,"All countries")
    form+=select_field("gender",[("M","Men"),("W","Women")],gender,"All genders")
    form+=select_field("league_key",[(r["key"],r["league"]+" · "+r["country"]+" · "+r["gender"]) for r in leagues],key,"All leagues")
    form+=select_field("season_id",[(s["seasonId"],r["league"]+" · "+s["label"]) for r,s in seasons],sid,"Select season")
    form+=select_field("team_id",teams,tid,"Select team")
    form+=select_field("opponent_id",[(i,n) for i,n in teams if i!=tid],oid,"All opponents")
    form+=select_field("side",[(v,v.title()) for v in ("overall","home","away")],side)
    form+='<button>Apply / Analyze</button></form>'
    body=cards({"Targets":data["targetCompetitions"],"Selected seasons":len(seasons)})+form
    if chosen is None or tid not in dict(teams) or (oid is not None and (oid not in dict(teams) or oid==tid)):
        return page_html("250 League Set Analysis",body+"<p>Select a season, apply, then select team and optional opponent.</p>")
    result=build(conn,now,sid,tid,side=side,opponent_id=oid)
    body+=section("Selected team",table([{"league":result["league"]["league"],"season":result["season"],"team":result["team"],"opponent":result["opponent"],"side":side,"eligibleMatches":result["eligibleMatches"]}]))
    body+=section("Set 1–5 statistics",table(result["rows"]))
    body+=section("Observed score distribution",table(result["distribution"]))+"<p>"+e(result["note"])+"</p>"
    return page_html("250 League Set Analysis",body)

def league_odds_page(conn,p,history=False):
    route="/league-odds-history" if history else "/league-odds"
    title="250 League Odds History" if history else "250 League Odds"
    from volleyball_league_odds_v647 import build,load_archives,TH
    from volleyball_canonical_binding_audit_v635 import audit
    now=datetime.now(timezone.utc)
    day=p.get("start_day") or now.astimezone(TH).date().isoformat()
    days=integer(p,"days",1)
    filters={k:p.get(k) or None for k in ("priority","country","gender","league_key","season")}
    mid=integer(p,"match_id",0) or None
    page=integer(p,"page",1)
    source_id=integer(p,"source_id",0) or None
    bookmaker=p.get("bookmaker") or None
    phase=p.get("phase") or None
    series=p.get("series") or None
    docs,missing,invalid=load_archives(day,days)
    data=build(conn,now.isoformat(),docs,start_day=day,days=days,match_id=mid,page=page,history=history,source_id=source_id,bookmaker=bookmaker,phase_filter=phase,selected_series=series,**filters)
    if data["state"]!="audited":
        return page_html(title,"<p>Required database schema is missing.</p>"+table([{"missing_table":v} for v in data["missingTables"]]))
    targets=audit(conn)["rows"]
    form='<form action="'+route+'"><label>Start date <input type="date" name="start_day" value="'+e(day)+'"></label><label>Days <input type="number" min="1" max="31" name="days" value="'+e(days)+'"></label>'
    form+=select_field("priority",[(v,v) for v in "ABCD"],filters["priority"],"All priorities")
    form+=select_field("country",[(v,v) for v in sorted({r["country"] for r in targets})],filters["country"],"All countries")
    form+=select_field("gender",[("M","Men"),("W","Women")],filters["gender"],"All genders")
    options=[(r["key"],r["country"]+" · "+r["league"]+" · "+r["gender"]) for r in targets if all(not filters[k] or r[k]==filters[k] for k in ("priority","country","gender"))]
    form+=select_field("league_key",options,filters["league_key"],"All leagues")
    form+=select_field("season",[(v,v) for v in sorted({s["label"] for r in targets for s in r["seasons"]},reverse=True)],filters["season"],"All seasons")
    form+='<label>Match ID <input type="number" min="1" name="match_id" value="'+e(mid or "")+'"></label>'
    form+='<label>Source ID <input type="number" min="1" name="source_id" value="'+e(source_id or "")+'"></label><label>Bookmaker <input name="bookmaker" value="'+e(bookmaker or "")+'"></label>'
    form+=select_field("phase",[("prematch","Pre-match"),("live","Live")],phase,"All phases")
    form+='<button>Filter</button></form>'
    body=cards({"Targets":data["targetCompetitions"],"Stored matches":data["storedMatches"],"Matches with pairs":data["matchesWithPairs"],"Fresh matches":data["freshMatches"],"Quote pairs":data["total"]})+form
    body+=section("Archive files",table([{"loaded_days":len(data["archiveDays"]),"missing_days":", ".join(missing),"invalid_days":", ".join(invalid)}]))
    body+=section("Archive rejection reasons (all scanned rows)",cards(data["rejections"]))
    body+=section("Per-league stored match coverage",table(data["leagues"]))
    if history:
        body+=section("First and last observed prices (not official opening or closing)",table([{k:v for k,v in r.items() if k!="seriesId"} for r in data["series"]],detail="match"))
        if series:
            body+='<p><a href="'+link(route,**{k:v for k,v in p.items() if k not in ("series","page")})+'">Back to series list</a></p>'
        else:
            body+='<p>'+ " · ".join('<a href="'+link(route,**{**{k:v for k,v in p.items() if k not in ("page","series")},"start_day":day,"days":days,"series":r["seriesId"]})+'">'+e(str(r["id"])+" "+r["bookmaker"]+" "+r["phase"]+" "+r["seriesId"][:8])+'</a>' for r in data["series"])+'</p>'
        if not series:body+=pagination(route,p,page,data["seriesTotal"],data["pageSize"])
    if not history or series:
        body+=section("Reviewed canonical A/B pairs",table([{k:v for k,v in r.items() if k not in ("evidenceUrl","seriesId")} for r in data["rows"]],detail="match"))
        body+=pagination(route,p,page,data["total"],data["pageSize"])
    body+="<p>"+e(data["note"])+"</p>"
    return page_html(title,body)

def team_profile_page(conn,p):
    from volleyball_team_inventory_v637 import build as inventory
    from volleyball_team_comparison_v643 import BLOCKED
    from volleyball_team_profile_v651 import build
    now=datetime.now(timezone.utc).isoformat()
    data=inventory(conn,now)
    title="250 League Team Profile"
    if data["state"]!="audited":
        return page_html(title,table([{"missing_table":v} for v in data["missingTables"]]))
    key=p.get("league_key") or None
    sid=integer(p,"season_id",0) or None
    tid=integer(p,"team_id",0) or None
    side=p.get("side") or "overall"
    page=integer(p,"page",1)
    rows=data["rows"]
    seasons=[(r,s) for r in rows if r["key"]==key for s in r["seasons"]]
    chosen=next((s for r,s in seasons if s["seasonId"]==sid),None)
    teams=[(t["teamId"],t["name"]) for t in chosen["teams"] if t["state"] not in BLOCKED] if chosen else []
    form='<form action="/team-profile">'+select_field("league_key",[(r["key"],r["country"]+" · "+r["league"]+" · "+r["gender"]) for r in rows],key,"Select league")
    form+=select_field("season_id",[(s["seasonId"],s["label"]) for r,s in seasons],sid,"Select season")
    form+=select_field("team_id",teams,tid,"Select team")+select_field("side",[(v,v.title()) for v in ("overall","home","away")],side)
    form+='<button>Apply / Open profile</button></form>'
    body=cards({"Targets":data["targetCompetitions"],"Stored seasons in league":len(seasons)})+form
    if chosen is None or tid not in dict(teams):
        return page_html(title,body+"<p>Choose a league, apply, choose season, apply, then choose team.</p>")
    r=build(conn,now,league_key=key,season_id=sid,team_id=tid,side=side,page=page)
    body+=section("Team identity",table([r["team"]]))
    body+=cards({"Eligible results":r["eligibleMatches"],"Missing result evidence":r["missingResultEvidence"],"Upcoming stored":r["upcomingTotal"],"Reviewed roster players":r["reviewedRosterPlayers"]})
    common={"league_key":key,"season":r["season"],"team_id":tid}
    actions=[("Historical rankings","/opponent-rank",common),("Ranking graph","/ranking-graph",common),("Ranking and odds","/odds-graph",common),
             ("Set analysis","/set-analysis",{"league_key":key,"season_id":sid,"team_id":tid}),("Full upcoming fixtures","/upcoming-inventory",common),
             ("H2H comparison","/team-comparison",{"league_key":key,"season_id":sid,"team_a":tid})]
    body+=section("Team analysis links",'<div class="quick-links">'+" ".join('<a class="button" href="'+link(route,**args)+'">'+e(label)+'</a>' for label,route,args in actions)+"</div>")
    body+=section("Season standings (separate scopes)",table(r["standings"]))
    if r["standingsState"]!="audited":body+=table([{"missing_table":v} for v in r["missingStandingsTables"]])
    body+=section("Form overall / home / away",table([{k:v for k,v in row.items() if k!="matchIds"} for row in r["form"]]))
    body+=section("Observed match history",table(r["history"],detail="match"))+pagination("/team-profile",p,page,r["historyTotal"],r["pageSize"])
    body+=section("Upcoming fixtures",table(r["upcoming"],detail="match"))
    body+=section("Reviewed roster observations",table(r["roster"],detail="person"))
    body+=section("Season player profiles",'<p><a href="'+link("/player-profile",league_key=key,season_id=sid,team_id=tid)+'">Open player directory</a></p><p>'+" · ".join('<a href="'+link("/player-profile",league_key=key,season_id=sid,team_id=tid,person_id=p["id"],source_id=p["sourceId"])+'">'+e(p["player"])+'</a>' for p in r["roster"])+"</p>")
    body+=section("Roster data gaps",cards(r["gaps"]))
    return page_html(title,body+"<p>"+e(r["note"])+"</p>")

def player_profile_page(conn,p):
    from volleyball_team_inventory_v637 import build as inventory
    from volleyball_team_comparison_v643 import BLOCKED
    from volleyball_player_profile_v652 import build,svg
    now=datetime.now(timezone.utc).isoformat()
    base=inventory(conn,now)
    title="250 League Player Profile"
    if base["state"]!="audited":return page_html(title,table([{"missing_table":v} for v in base["missingTables"]]))
    key=p.get("league_key") or None
    sid=integer(p,"season_id",0) or None
    tid=integer(p,"team_id",0) or None
    pid=integer(p,"person_id",0) or None
    src=integer(p,"source_id",0) or None
    side=p.get("side") or "overall"
    raw=p.get("window","25")
    window="all" if raw=="all" else int(raw)
    page=integer(p,"page",1)
    seasons=[s for r in base["rows"] if r["key"]==key for s in r["seasons"]]
    chosen=next((s for s in seasons if s["seasonId"]==sid),None)
    teams=[(t["teamId"],t["name"]) for t in chosen["teams"] if t["state"] not in BLOCKED] if chosen else []
    data=None
    if chosen and tid in dict(teams):
        data=build(conn,now,league_key=key,season_id=sid,team_id=tid,person_id=pid,source_id=src,side=side,window=window,page=page)
    form='<form action="/player-profile">'+select_field("league_key",[(r["key"],r["country"]+" · "+r["league"]+" · "+r["gender"]) for r in base["rows"]],key,"Select league")
    form+=select_field("season_id",[(s["seasonId"],s["label"]) for s in seasons],sid,"Select season")
    form+=select_field("team_id",teams,tid,"Select team")
    directory=data["directory"] if data else []
    form+=select_field("person_id",[(r["id"],r["player"]) for r in directory],pid,"Select player")
    source_ids=next((r["sources"] for r in directory if r["id"]==pid),[])
    names=dict(conn.execute("SELECT id,name FROM vb2_sources"))
    form+=select_field("source_id",[(i,names[i]) for i in source_ids],src,"Select one source for chart")
    form+=select_field("side",[(v,v.title()) for v in ("overall","home","away")],side)
    form+=select_field("window",[(v,str(v)) for v in (5,10,15,20,25,"all")],window)
    form+='<button>Apply / Open profile</button></form>'
    body=cards({"Targets":base["targetCompetitions"],"Players with reviewed observations":len(directory)})+form
    if not data:return page_html(title,body+"<p>Select league, season and team in order.</p>")
    if not pid:return page_html(title,body+section("Player directory",table(directory))+"<p>Select a player to open the profile.</p>")
    body+=section("Player identity",table([{"player":data["player"],"season":data["season"],"team":data["team"]}]))
    body+=section("Public profile observations",table(data["profiles"]))
    body+=section("Observed roster history",table(data["rosterHistory"]))
    body+=section("Source-specific performance",table(data["forms"]))
    if src:
        body+=section("Points graph",svg(data["graph"]))
        body+=section("Observed match history",table(data["history"],detail="match"))+pagination("/player-profile",p,page,data["historyTotal"],25)
    else:body+="<p>Select one source for individual match history and graph.</p>"
    body+=section("Data gaps",cards(data["gaps"]))
    if data["missingOptionalTables"]:body+=table([{"missing_table":v} for v in data["missingOptionalTables"]])
    return page_html(title,body+"<p>"+e(data["note"])+"</p>")

def daily_columns_page(conn,p):
    from volleyball_daily_columns_v653 import build,TH
    from volleyball_canonical_binding_audit_v635 import audit
    now=datetime.now(timezone.utc)
    day=p.get("day") or now.astimezone(TH).date().isoformat()
    filters={k:p.get(k) or None for k in ("priority","country","gender","league_key","season","phase","pool","bookmaker")}
    window=integer(p,"window",5)
    side=p.get("side") or "overall"
    standing_source_id=integer(p,"standing_source_id",0) or None
    odds_source_id=integer(p,"odds_source_id",0) or None
    page=integer(p,"page",1)
    data=build(conn,now.isoformat(),day=day,window=window,side=side,standing_source_id=standing_source_id,odds_source_id=odds_source_id,page=page,**filters)
    title="250 League Daily Columns"
    if data["state"]!="audited":
        return page_html(title,table([{"missing_table":v} for v in data["missingTables"]]))
    targets=audit(conn)["rows"]
    form='<form action="/daily-columns"><label>Bangkok date <input type="date" name="day" value="'+e(day)+'"></label>'
    form+=select_field("priority",[(v,v) for v in "ABCD"],filters["priority"],"All priorities")
    form+=select_field("country",[(v,v) for v in sorted({r["country"] for r in targets})],filters["country"],"All countries")
    form+=select_field("gender",[("M","Men"),("W","Women")],filters["gender"],"All genders")
    leagues=[r for r in targets if all(not filters[k] or filters[k]==r[k] for k in ("priority","country","gender"))]
    form+=select_field("league_key",[(r["key"],r["country"]+" · "+r["league"]+" · "+r["gender"]) for r in leagues],filters["league_key"],"All leagues")
    form+=select_field("season",[(v,v) for v in sorted({s["label"] for r in leagues if not filters["league_key"] or filters["league_key"]==r["key"] for s in r["seasons"]},reverse=True)],filters["season"],"All seasons")
    form+=select_field("window",[(v,str(v)) for v in (5,10,15,20,25)],window)
    form+=select_field("side",[(v,v.title()) for v in ("overall","home","away")],side)
    sources=conn.execute("SELECT id,name FROM vb2_sources WHERE import_permission IN ('owned','licensed','open_license') AND trim(permission_note)<>'' ORDER BY name").fetchall()
    form+=select_field("standing_source_id",sources,standing_source_id,"Unambiguous reviewed source")
    form+=select_field("odds_source_id",sources,odds_source_id,"No odds source selected")
    for k in ("phase","pool","bookmaker"):
        form+='<label>'+e(k)+' <input name="'+k+'" value="'+e(filters[k] or "")+'"></label>'
    form+='<button>Filter</button></form>'
    body=cards({"Target leagues":data["targetCompetitions"],"Stored matches":data["total"],"Audit time UTC":data["asOf"]})+form
    body+=section("Daily matches",table(data["rows"],detail="match"))+pagination("/daily-columns",p,page,data["total"],data["pageSize"])
    body+=section("Column coverage — all selected matches",table(data["coverage"]))
    body+=section("Per-league coverage / first and last kickoff",table(data["leagues"]))
    body+=section("Scope and archive gaps",cards(data["gaps"])+table([{"missing_archive_days":", ".join(data["missingArchiveDays"]),"invalid_archive_days":", ".join(data["invalidArchiveDays"])}]))
    return page_html(title,body+"<p>"+e(data["note"])+"</p>")

def hourly_health_page(conn,p):
    from volleyball_hourly_health_v654 import build
    from volleyball_canonical_binding_audit_v635 import audit
    filters={k:p.get(k) or None for k in ("priority","country","gender","league_key")}
    page=integer(p,"page",1)
    data=build(conn,datetime.now(timezone.utc).isoformat(),page=page,**filters)
    title="250 League Hourly Health"
    if data["state"]!="audited":return page_html(title,table([{"missing_table":v} for v in data["missingTables"]]))
    targets=audit(conn)["rows"]
    form='<form action="/hourly-health">'
    form+=select_field("priority",[(v,v) for v in "ABCD"],filters["priority"],"All priorities")
    form+=select_field("country",[(v,v) for v in sorted({r["country"] for r in targets})],filters["country"],"All countries")
    form+=select_field("gender",[("M","Men"),("W","Women")],filters["gender"],"All genders")
    options=[(r["key"],r["country"]+" · "+r["league"]+" · "+r["gender"]) for r in targets if all(not filters[k] or filters[k]==r[k] for k in ("priority","country","gender"))]
    form+=select_field("league_key",options,filters["league_key"],"All leagues")
    form+='<button>Filter</button></form>'
    body=cards({"Target leagues":data["targetCompetitions"],"Scoped rows":data["total"],"Ledger available":data["ledgerAvailable"]})+form
    body+=section("Refresh states",cards(data["states"]))
    body+=section("Per-league season and source health",table(data["rows"]))+pagination("/hourly-health",p,page,data["total"],data["pageSize"])
    return page_html(title,body+"<p>"+e(data["note"])+"</p>")

def performance_page(conn,p):
    from volleyball_performance_v655 import build
    sid=integer(p,"season_id",0) or None
    key=p.get("league_key") or None
    data=build(conn)
    title="Volleyball Performance V6.55"
    if data["state"]!="audited":return page_html(title,table([{"missing_table":v} for v in data["missingTables"]]))
    seasons=[r for r in data["seasons"] if not key or r["key"]==key]
    if sid is not None:
        if sid not in {r["seasonId"] for r in seasons}:raise ValueError("Season outside selected league")
        data=build(conn,season_id=sid)
    form='<form action="/performance">'
    if key:form+='<input type="hidden" name="league_key" value="'+e(key)+'">'
    form+=select_field("season_id",[(r["seasonId"],r["league"]+" · "+r["season"]) for r in seasons],sid,"Index audit only")+'<button>Run local benchmark</button></form>'
    body=cards({"Target leagues":data["targetCompetitions"],"Stored seasons in filter":len(seasons)})+form
    body+=section("Index readiness",table(data["indexes"]))
    if data["benchmark"]:
        b=data["benchmark"]
        body+=section("Before / after query benchmark",table([{"scenario":k,**b[k]} for k in ("before","after")]))
        body+=cards({"Same results":b["sameResults"],"VM step reduction %":b["vmReductionPct"]})
    body+='<p>Optional migration: python scripts/volleyball_performance_v6.py DATABASE --apply</p>'
    return page_html(title,body+"<p>"+e(data["note"])+"</p>")

def export_params(p):
    from volleyball_export_v657 import DATASETS
    dataset=p.get("dataset","daily")
    fmt=p.get("format","xlsx")
    if dataset not in DATASETS or fmt not in ("csv","xlsx"):raise ValueError("Unknown export format or dataset")
    filters={}
    for k in ("priority","country","gender","league_key","season","continent","start_day","bookmaker","phase","pool","scope","side"):
        if p.get(k):filters[k]=p[k]
    for k in ("days","team_id","source_id","standing_source_id","season_id","person_id","match_id","window"):
        if p.get(k):filters[k]="all" if k=="window" and p[k]=="all" else int(p[k])
    return dataset,fmt,filters

def export_page(conn,p):
    from volleyball_export_v657 import DATASETS
    from volleyball_canonical_binding_audit_v635 import audit
    from volleyball_league_roadmap_v630 import QUOTAS
    dataset,fmt,filters=export_params(p)
    base=audit(conn)
    if base["state"]!="audited":return page_html("CSV / Excel Export",table([{"missing_table":v} for v in base["missingTables"]]))
    labels={"daily":"Daily matches","upcoming":"Upcoming fixtures","history":"Historical results","rankings":"Historical opponent ranks","standings":"Standings","odds":"A/B quote observations","odds_history":"A/B historical series","player":"Player match history","modules":"20-module readiness matrix"}
    choose='<form action="/export">'+select_field("dataset",[(k,labels[k]) for k in DATASETS],dataset)+'<input type="hidden" name="league_key" value="'+e(filters.get("league_key",""))+'"><button>Choose dataset</button></form>'
    rows=base["rows"]
    form='<form action="/export-file"><input type="hidden" name="dataset" value="'+e(dataset)+'">'
    form+=select_field("format",[("xlsx","Excel (.xlsx)"),("csv","CSV (UTF-8)")],fmt)
    form+=select_field("continent",[(v,v) for v in QUOTAS],filters.get("continent"),"All continents")
    if dataset!="player":
        form+=select_field("priority",[(v,v) for v in "ABCD"],filters.get("priority"),"All priorities")
        form+=select_field("country",[(v,v) for v in sorted({r["country"] for r in rows})],filters.get("country"),"All countries")
        form+=select_field("gender",[("M","Men"),("W","Women")],filters.get("gender"),"All genders")
    form+=select_field("league_key",[(r["key"],r["country"]+" · "+r["league"]+" · "+r["gender"]) for r in rows],filters.get("league_key"),"All leagues" if dataset!="player" else "Select league")
    if dataset not in ("modules","player"):
        form+=select_field("season",[(v,v) for v in sorted({s["label"] for r in rows for s in r["seasons"]},reverse=True)],filters.get("season"),"All seasons")
    if dataset in ("daily","history","upcoming","rankings","odds","odds_history"):
        form+='<label>Start date <input type="date" name="start_day" value="'+e(filters.get("start_day",""))+'"></label>'
        if dataset!="daily":form+='<label>Days <input type="number" name="days" min="1" max="'+("31" if dataset.startswith("odds") else "366")+'" value="'+e(filters.get("days",1 if dataset.startswith("odds") else 30))+'"></label>'
    fields=[]
    if dataset in ("upcoming","history","rankings","standings","player"):fields.append("team_id")
    if dataset in ("daily","rankings","standings","odds","odds_history","player"):fields.append("source_id")
    if dataset=="daily":fields.append("standing_source_id")
    if dataset=="player":fields.extend(("season_id","person_id"))
    if dataset.startswith("odds"):fields.append("match_id")
    for k in fields:form+='<label>'+e(k)+' <input type="number" min="1" name="'+k+'" value="'+e(filters.get(k,""))+'"></label>'
    if dataset in ("daily","odds","odds_history"):form+='<label>Bookmaker <input name="bookmaker" value="'+e(filters.get("bookmaker",""))+'"></label>'
    if dataset in ("rankings","standings"):
        for k in ("phase","pool"):form+='<label>'+k+' <input name="'+k+'" value="'+e(filters.get(k,""))+'"></label>'
    if dataset.startswith("odds"):form+=select_field("phase",[("prematch","Pre-match"),("live","Live")],filters.get("phase"),"All phases")
    if dataset=="standings":form+=select_field("scope",[(v,v.title()) for v in ("overall","home","away")],filters.get("scope"),"All scopes")
    if dataset in ("daily","player"):
        form+=select_field("side",[(v,v.title()) for v in ("overall","home","away")],filters.get("side","overall"))
        windows=(5,10,15,20,25,"all") if dataset=="player" else (5,10,15,20,25)
        form+=select_field("window",[(v,str(v)) for v in windows],filters.get("window","all" if dataset=="player" else 5))
    form+='<button>Download</button></form>'
    body=cards({"Target leagues":base["targetCompetitions"],"Dataset":labels[dataset]})+choose+form
    body+="<p>Exports all selected pages, up to 2,000 rows (5,000 for module matrix). Narrow the scope if the limit is exceeded. Excel includes a Metadata sheet. CSV contains data rows only. Player export requires explicit season, team, person and source IDs. No official completeness claim.</p>"
    return page_html("CSV / Excel Export",body)

def coverage_dashboard_page(conn,p):
    from volleyball_coverage_dashboard_v658 import build
    from volleyball_canonical_binding_audit_v635 import audit
    filters={k:p.get(k) or None for k in ("priority","country","gender","league_key","day","bookmaker")}
    page=integer(p,"page",1)
    days=integer(p,"history_days",90)
    source=integer(p,"odds_source_id",0) or None
    data=build(conn,datetime.now(timezone.utc).isoformat(),history_days=days,odds_source_id=source,page=page,**filters)
    title="250 League Coverage Dashboard"
    if data["state"]!="audited":return page_html(title,table([{"missing_table":v} for v in data["missingTables"]]))
    targets=audit(conn)["rows"]
    form='<form action="/coverage-dashboard"><label>Bangkok day <input type="date" name="day" value="'+e(data["day"])+'"></label>'
    form+='<label>Historical days <input type="number" min="1" max="366" name="history_days" value="'+e(days)+'"></label>'
    form+=select_field("priority",[(v,v) for v in "ABCD"],filters["priority"],"All priorities")
    form+=select_field("country",[(v,v) for v in sorted({r["country"] for r in targets})],filters["country"],"All countries")
    form+=select_field("gender",[("M","Men"),("W","Women")],filters["gender"],"All genders")
    options=[(r["key"],r["country"]+" · "+r["league"]+" · "+r["gender"]) for r in targets if all(not filters[k] or r[k]==filters[k] for k in ("priority","country","gender"))]
    form+=select_field("league_key",options,filters["league_key"],"All leagues")
    sources=conn.execute("SELECT id,name FROM vb2_sources WHERE import_permission IN ('owned','licensed','open_license') AND trim(permission_note)<>'' ORDER BY name").fetchall()
    form+=select_field("odds_source_id",sources,source,"No odds source selected")
    form+='<label>Bookmaker <input name="bookmaker" value="'+e(filters["bookmaker"] or "")+'"></label><button>Audit</button></form>'
    body=cards({"Target leagues":data["targetCompetitions"],"Target module cells":data["targetModuleCells"],"Selected leagues":data["selectedCompetitions"],"Leagues with stored fixtures":data["leaguesWithStoredFixtures"],"Leagues with reviewed seasons":data["leaguesWithReviewedSeasons"],"Official coverage":"Not verified","Recovery metrics below target":data["workTotal"]})+form
    body+=section("Module readiness states (not data coverage)",cards(data["moduleStates"]))
    body+=section("Measured metric states",cards(data["metricStates"]))
    body+=section("League coverage",table([{k:v for k,v in r.items() if k not in ("metrics","modules")} for r in data["rows"]]))
    if filters["league_key"] and data["rows"]:
        r=data["rows"][0]
        body+=section("Selected league measured metrics",table(r["metrics"]))
        body+=section("20 module readiness cells",table([{"module":k,**v} for k,v in r["modules"].items()]))
    else:
        body+='<p>'+" · ".join('<a href="'+link("/coverage-dashboard",**{**{k:v for k,v in filters.items() if v},"league_key":r["key"],"history_days":days,**({"odds_source_id":source} if source else {})})+'">'+e(r["league"]+" · "+r["gender"])+'</a>' for r in data["rows"])+"</p>"
    body+=pagination("/coverage-dashboard",p,page,data["total"],data["pageSize"])
    body+=section("Recovery priority queue (first 100 metrics)",table(data["worklist"]))
    return page_html(title,body+"<p>"+e(data["note"])+"</p>")

def native_adapter_page(conn,p):
    from volleyball_native_adapter_v660 import readiness
    data=readiness(conn,datetime.now(timezone.utc).isoformat())
    title="Priority A Provider Readiness"
    if data["state"]!="audited":return page_html(title,table([{"missing_table":v} for v in data["missingTables"]]))
    body=cards({"Priority A targets":data["targetLeagues"]})+cards(data["states"])
    body+=section("Reviewed Scores24 identity chains",table(data["rows"]))
    body+="<p>Local adapter supports explicitly reviewed retained results and sets. Apply only with authorized source and exact competition, season, team and match IDs; default dry-run. No imports from this read-only page.</p>"
    return page_html(title,body+"<p>"+e(data["note"])+"</p>")

def render(conn,path,params):
    if path=="/":
        return page_html("ภาพรวมฐานข้อมูล",cards(inventory(conn)))
    if path=="/leagues":return leagues(conn,params)
    if path=="/canonical-audit":return canonical_audit_page(conn,params)
    if path=="/season-inventory":return season_inventory_page(conn,params)
    if path=="/team-inventory":return team_inventory_page(conn,params)
    if path=="/team-profile":return team_profile_page(conn,params)
    if path=="/player-profile":return player_profile_page(conn,params)
    if path=="/upcoming-inventory":return upcoming_inventory_page(conn,params)
    if path=="/history-inventory":return history_inventory_page(conn,params)
    if path=="/standings-inventory":return standings_inventory_page(conn,params)
    if path=="/opponent-rank":return opponent_rank_page(conn,params)
    if path=="/ranking-graph":return opponent_rank_page(conn,params,graph=True)
    if path=="/odds-graph":return opponent_rank_page(conn,params,odds_graph=True)
    if path=="/form-inventory":return form_inventory_page(conn,params)
    if path=="/team-comparison":return team_comparison_page(conn,params)
    if path=="/stats-inventory":return stats_inventory_page(conn,params)
    if path=="/set-analysis":return set_analysis_page(conn,params)
    if path=="/league-odds":return league_odds_page(conn,params)
    if path=="/league-odds-history":return league_odds_page(conn,params,history=True)
    if path=="/league-modules":return league_modules_page(conn,params)
    if path=="/coverage-dashboard":return coverage_dashboard_page(conn,params)
    if path=="/native-adapter":return native_adapter_page(conn,params)
    if path=="/daily":return daily_page(conn,params)
    if path=="/daily-columns":return daily_columns_page(conn,params)
    if path=="/hourly-health":return hourly_health_page(conn,params)
    if path=="/performance":return performance_page(conn,params)
    if path=="/export":return export_page(conn,params)
    if path=="/season-center":return season_page(conn,params)
    if path=="/h2h":return h2h_page(conn,params)
    if path=="/coverage":return coverage_page(conn,params)
    if path=="/statistics-coverage":return statistics_coverage_page(conn,params)
    if path=="/browse":return browse(conn,params)
    if path=="/detail":return detail(conn,params)
    return None
def handler(database):
    uri=Path(database).resolve().as_uri()+"?mode=ro"
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            status=200
            csv_export=False
            download=None
            try:
                if len(self.path)>8192:raise ValueError("Request too long")
                u=urlsplit(self.path)
                p={k:v[-1] for k,v in parse_qs(u.query,keep_blank_values=True,max_num_fields=40).items()}
                with closing(sqlite3.connect(uri,uri=True,timeout=3)) as conn:
                    conn.execute("PRAGMA query_only=ON")
                    if u.path=="/league-modules.csv":
                        from volleyball_league_modules_v645 import build,csv_text
                        report=build(conn,datetime.now(timezone.utc).isoformat(),**{k:p.get(k) or None for k in ("priority","country","gender","league_key")})
                        if report["state"]!="audited":raise ValueError("Schema missing")
                        body="\ufeff"+csv_text(report)
                        csv_export=True
                    elif u.path=="/export-file":
                        from volleyball_export_v657 import collect,csv_bytes,xlsx_bytes
                        dataset,fmt,filters=export_params(p)
                        conn.execute("BEGIN")
                        report=collect(conn,datetime.now(timezone.utc).isoformat(),dataset,filters)
                        body=csv_bytes(report["rows"]) if fmt=="csv" else xlsx_bytes(report)
                        download=("volleyball-"+dataset+"."+fmt,"text/csv; charset=utf-8" if fmt=="csv" else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
                    else:body=render(conn,u.path,p)
                if body is None:
                    status=404;body=page_html("ไม่พบหน้า","<p>Not found</p>")
            except (ValueError,PermissionError):
                status=400;body=page_html("คำขอไม่ถูกต้อง","<p>Invalid filters or parameters</p>")
            except sqlite3.Error:
                status=503;body=page_html("ฐานข้อมูลยังไม่พร้อม","<p>Check V2 migrations and database file.</p>")
            raw=body if isinstance(body,bytes) else body.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type",download[1] if download else "text/csv; charset=utf-8" if csv_export else "text/html; charset=utf-8")
            if download:self.send_header("Content-Disposition",'attachment; filename="'+download[0]+'"')
            if csv_export:self.send_header("Content-Disposition",'attachment; filename="volleyball-league-modules.csv"')
            self.send_header("Content-Length",str(len(raw)))
            self.send_header("Cache-Control","no-store")
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("Content-Security-Policy","default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(raw)
    return Handler
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("database",type=Path)
    p.add_argument("--port",type=int,default=8765)
    a=p.parse_args()
    if not a.database.is_file():p.error("Existing migrated database required")
    with HTTPServer(("127.0.0.1",a.port),handler(a.database)) as server:
        print(f"Local preview: http://127.0.0.1:{server.server_port}",flush=True)
        server.serve_forever()
if __name__=="__main__":main()
