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
from volleyball_ranking_center_v2 import history as ranking_history, list_series, leaderboard
from volleyball_quality_v2 import quality_report
from volleyball_player_statistics_v2 import player_statistics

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
def page_html(title,body):
    nav='<a href="/">ภาพรวม</a>'+''.join('<a href="'+link("/browse",entity=k)+'">'+e(v)+'</a>' for k,v in TABS.items())
    return '<!doctype html><html lang="th"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'+e(title)+'</title><style>'+CSS+'</style><header><h1>Rallybook | Volleyball Database V3.0</h1></header><main><nav>'+nav+'</nav><p class="notice">Local preview · ข้อมูลภายในฐานข้อมูลเท่านั้น · ไม่ใช่ข้อมูลสดหรืออันดับทางการที่ยืนยันแล้ว</p><h1>'+e(title)+'</h1>'+body+'</main></html>'
def pagination(path,params,page,total,size):
    links=[]
    for n,label in ((page-1,"ก่อนหน้า"),(page+1,"ถัดไป")):
        if n>=1 and (n-1)*size<total:
            links.append('<a class="button" href="'+link(path,**{**params,"page":n})+'">'+label+'</a>')
    return "<p>Page "+e(page)+" · "+e(total)+" records</p>"+" ".join(links)

def ranking_trend(rows):
    window = rows[-36:]
    ranks = [row["rank"] for row in window if row["rank"] is not None]
    if not ranks:
        return "<p>ไม่มีอันดับที่ยืนยันในช่วงนี้ / No recorded rank in this period</p>"
    lo, hi = min(ranks), max(ranks)
    width = max(420, len(window) * 65)
    step = (width - 84) / max(1, len(window) - 1)
    out = [f'<div class="scroll"><svg role="img" aria-label="Ranking trend" width="{width}" height="148" viewBox="0 0 {width} 148">']
    prior = None
    for i, row in enumerate(window):
        if row["rank"] is None:
            prior = None
            continue
        x, y = 42 + i * step, 30 + 88 * (row["rank"] - lo) / max(1, hi - lo)
        if prior:
            out.append(f'<line x1="{prior[0]:.2f}" y1="{prior[1]:.2f}" x2="{x:.2f}" y2="{y:.2f}" stroke="#176852"/>')
        out.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="4" fill="#176852"><title>{e(row["period"])}</title></circle>')
        out.append(f'<text x="{x:.2f}" y="{y-9:.2f}" text-anchor="middle">#{e(row["rank"])}</text>')
        out.append(f'<text x="{x:.2f}" y="140" text-anchor="middle" font-size="9">{e(row["period"])}</text>')
        prior = (x, y)
    return "".join(out) + "</svg></div>"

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
            freq = p.get("frequency", "all")
            periods = ''.join('<option value="'+v+'"'+(' selected' if v==freq else '')+'>'+v+'</option>' for v in ('all','weekly','monthly','yearly'))
            body+='<form><input type="hidden" name="entity" value="ranking-center"><label>Series<select name="series_id">'+options+'</select></label><label>As of<input type="date" name="as_of" value="'+e(p.get("as_of",""))+'"></label><label>Entity ID<input type="number" min="1" name="entity_id" value="'+e(p.get('entity_id',''))+'"></label><label>Frequency<select name="frequency">'+periods+'</select></label><button>แสดง</button></form>'
            page=integer(p,"page",1)
            r=leaderboard(conn,sid,p.get("as_of") or None,page,50)
            body+=section("Leaderboard",table(r["rows"]))+pagination("/browse",p,page,r["total"],50)
            if p.get("entity_id"):
                rows=ranking_history(conn,sid,integer(p,"entity_id"),freq,date_to=p.get("as_of") or None)
                body+=section("Ranking trend",ranking_trend(rows)+table(rows[-36:]))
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
        total=max(data["roster_history"]["total"],data["transfer_history"]["total"])
        sources=conn.execute("SELECT DISTINCT p.source_id,s.name FROM vb2_player_match_stats p JOIN vb2_sources s ON s.id=p.source_id WHERE p.person_id=? ORDER BY s.name",(ident,)).fetchall()
        if sources:
            sid=integer(p,"source_id",sources[0][0])
            if sid not in {s[0] for s in sources}:raise ValueError("Unknown player statistics source")
            stats=player_statistics(conn,ident,sid)
            options=" ".join('<a class="button" href="'+link("/detail",kind=kind,id=ident,source_id=s[0])+'">'+e(s[1])+'</a>' for s in sources)
            body+=section("สถิติการลงแข่งขัน (แยกแหล่งข้อมูล)",options+cards({"Appearances":stats["observed_appearances"],"Points/match":stats["points_per_observed_match"],"Points/set":stats["points_per_set"]})+table([{"metric":k,**v} for k,v in stats["metrics"].items()]))
        else:body+=section("สถิติการลงแข่งขัน","<p>ยังไม่มีข้อมูลที่มีหลักฐานรองรับ</p>")
    elif kind=="team":
        data=team_profile(conn,ident,page,50)
        if data is None:return None
        body=cards(data["team"])+section("รายชื่อและฤดูกาล",table(data["roster_history"]["rows"]))+section("ประวัติการแข่งขัน",table(data["match_history"]["rows"],"match"))+section("อันดับย้อนหลัง",table(data["ranking_history_all_seasons"]["rows"]))
        total=max(data[k]["total"] for k in ("roster_history","match_history","ranking_history_all_seasons"))
    elif kind=="competition":
        data=competition_profile(conn,ident)
        if data is None:return None
        body=cards(data["competition"])+section("ฤดูกาล",table(data["seasons"],"season"))
        total=0
    elif kind=="season":
        data=season_center(conn,ident)
        if data is None:return None
        body=cards(data["season"])+section("สถิติทีมจากผลที่มีในฐานข้อมูล",table(data["observed_team_results"]))+section("ปฏิทินตามเวลาไทย",table(data["daily_counts_bangkok"]))+"<p>"+e(data["result_note"])+"</p>"
        total=0
    elif kind=="match":
        data=match_detail(conn,ident)
        if data is None:return None
        body=cards({k:v for k,v in data.items() if k!="sets"})+section("คะแนนรายเซต",table(data["sets"]))
        total=0
    else:raise ValueError("Unknown detail")
    return page_html(kind,body+pagination("/detail",p,page,total,50))
def render(conn,path,params):
    if path=="/":
        return page_html("ภาพรวมฐานข้อมูล",cards(inventory(conn)))
    if path=="/browse":return browse(conn,params)
    if path=="/detail":return detail(conn,params)
    return None
def handler(database):
    uri=Path(database).resolve().as_uri()+"?mode=ro"
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            status=200
            try:
                if len(self.path)>8192:raise ValueError("Request too long")
                u=urlsplit(self.path)
                p={k:v[-1] for k,v in parse_qs(u.query,keep_blank_values=True,max_num_fields=40).items()}
                with closing(sqlite3.connect(uri,uri=True,timeout=3)) as conn:
                    conn.execute("PRAGMA query_only=ON")
                    body=render(conn,u.path,p)
                if body is None:
                    status=404;body=page_html("ไม่พบหน้า","<p>Not found</p>")
            except ValueError:
                status=400;body=page_html("คำขอไม่ถูกต้อง","<p>Invalid filters or parameters</p>")
            except sqlite3.Error:
                status=503;body=page_html("ฐานข้อมูลยังไม่พร้อม","<p>Check V2 migrations and database file.</p>")
            raw=body.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type","text/html; charset=utf-8")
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
