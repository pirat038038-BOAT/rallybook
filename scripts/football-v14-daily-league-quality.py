"""Daily football column coverage by observed country/competition, no provider calls."""
import argparse
import collections
import datetime as dt
import gzip
import json
import pathlib
import runpy
from zoneinfo import ZoneInfo

ROOT=pathlib.Path(__file__).resolve().parents[1]
TZ=ZoneInfo("Asia/Bangkok")
A=runpy.run_path(str(ROOT/"scripts/football-v913-column-audit.py"))
TARGET=90

def targets(columns):
    out={}
    for k,v in columns.items():
        n,a=v["eligible"],v["available"]
        required=(TARGET*n+99)//100
        out[k]={**v,"target":TARGET,"needed":max(0,required-a),"pass":a*100>=TARGET*n if n else None}
    return out

def freshness(rows,now):
    count=collections.Counter()
    for r in rows:
        t=A["stamp"](r.get("checkedAt"))
        count["unknown" if t is None else "future" if t>now else "fresh" if now-t<=dt.timedelta(hours=1) else "stale"]+=1
    return dict(count)

def measure_day(board,forms,day,now):
    if not isinstance(board,dict) or board.get("sport")!="football" or board.get("date")!=day or not isinstance(board.get("matches"),list):
        raise ValueError("board identity mismatch")
    rows=board["matches"]
    # Deduplicate before grouping: duplicates spanning two league labels are not evidence.
    ids=collections.Counter(r["id"] for r in rows if isinstance(r,dict) and A["text"](r.get("id")))
    valid=[r for r in rows if isinstance(r,dict) and A["text"](r.get("id")) and ids[r["id"]]==1 and r.get("date")==day and not r.get("supplemental")]
    total=A["measure"](rows,forms,day,now)
    if total["evaluatedRows"]!=len(valid):raise ValueError("audit eligibility mismatch")
    groups=collections.defaultdict(list)
    for r in valid:
        country=r.get("country") if A["text"](r.get("country")) else None
        league=r.get("competition") if A["text"](r.get("competition")) else None
        # Exact source labels only, not a canonical league mapping.
        groups[(country,league)].append(r)
    leagues=[]
    for (country,league),rs in groups.items():
        m=A["measure"](rs,forms,day,now)
        cols=targets(m["columns"])
        leagues.append({"country":country,"league":league,"rows":len(rs),"columns":cols,
                        "freshness":freshness(rs,now),"providers":dict(collections.Counter(r.get("provider") if A["text"](r.get("provider")) else "unknown" for r in rs))})
    leagues.sort(key=lambda l:(-sum(v["needed"] for v in l["columns"].values()),-l["rows"],l["country"] or "",l["league"] or ""))
    cols=targets(total["columns"])
    # Every eligible cell is assigned to exactly one group.
    for k,v in cols.items():
        for field in ("eligible","available"):
            if sum(l["columns"].get(k,{}).get(field,0) for l in leagues)!=v[field]:raise ValueError("group reconciliation failed")
    return {"date":day,"status":"observed","attemptedAt":board.get("attemptedAt"),"connectionStatus":board.get("connectionStatus"),
            "inputRows":len(rows),"evaluatedRows":len(valid),"excludedRows":len(rows)-len(valid),
            "freshness":freshness(valid,now),"columns":cols,"leagues":leagues}

def build(root,now):
    days=[]
    for offset in range(3):
        day=(now.astimezone(TZ).date()+dt.timedelta(days=offset)).isoformat()
        try:
            board=A["read"](root/"dist/sports-daily/football"/(day+".json.gz"))
            path=root/"dist/sports-detail/football/form"/(day+".json.gz")
            forms=A["read"](path).get("matches",{}) if path.exists() else {}
            result=measure_day(board,forms,day,now)
            result["formFilePresent"]=path.exists()
        except (OSError,EOFError,ValueError,TypeError,AttributeError,KeyError) as e:
            result={"date":day,"status":"unavailable","reason":type(e).__name__}
        days.append(result)
    return {"schema":1,"sport":"football","checkedAt":now.isoformat(),"target":TARGET,"days":days,
            "scope":"Canonical daily stored rows and exact observed country/competition labels; not official fixture universe. Eligibility and field rules from football-v913-column-audit. No network requests or canonical writes.","networkRequests":0}

def self_test():
    day="2026-12-16";now=dt.datetime.fromisoformat(day+"T12:00:00+07:00")
    def row(i,league="League A",**kw):
        return {"id":str(i),"date":day,"country":"England","competition":league,"a":"A","b":"B","status":"scheduled","start":day+"T13:00:00+07:00","time":"13:00","checkedAt":day+"T11:00:00+07:00","provider":"ESPN","source":"https://www.espn.com/",**kw}
    rows=[row(i) for i in range(1,11)]
    rows[0].pop("a")
    rows+= [row(11,"League B"),row(11,"League A"),row(12,"League B",supplemental=True),row(13,"League B",sourceConflicts=["x"]),row(14,None)]
    board={"sport":"football","date":day,"matches":rows}
    d=measure_day(board,{},day,now)
    assert d["inputRows"]==15 and d["evaluatedRows"]==12 and d["excludedRows"]==3
    a=next(x for x in d["leagues"] if x["league"]=="League A")
    assert a["columns"]["a"]["available"]==9 and a["columns"]["a"]["pass"] is True and a["columns"]["a"]["needed"]==0
    assert d["columns"]["a"]["available"]==10 and d["columns"]["a"]["needed"]==1
    assert d["freshness"]=={"fresh":12}
    assert any(x["league"] is None for x in d["leagues"])
    assert "score" not in d["columns"]
    assert measure_day({**board,"matches":[]},{},day,now)["columns"]=={}
    assert targets({"x":{"eligible":10000,"available":8999}})["x"]["pass"] is False
    assert freshness([{"checkedAt":day+"T12:01:00+07:00"},{"checkedAt":day+"T10:59:00+07:00"},{}],now)=={"future":1,"stale":1,"unknown":1}
    try:measure_day({**board,"sport":"tennis"},{},day,now)
    except ValueError:pass
    else:raise AssertionError("wrong board accepted")
    print("PASS: daily league grouping, global duplicates, exact 90% gate, freshness, unknown and empty scope")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--self-test",action="store_true")
    p.add_argument("--publish-report",action="store_true")
    args=p.parse_args()
    if args.self_test:self_test();return
    out=build(ROOT,dt.datetime.now(TZ))
    if args.publish_report:
        path=ROOT/"dist/sports-detail/football/daily-league-quality.json.gz"
        path.parent.mkdir(parents=True,exist_ok=True)
        tmp=path.with_suffix(".tmp")
        tmp.write_bytes(gzip.compress(json.dumps(out,ensure_ascii=False,separators=(",",":")).encode(),mtime=0))
        tmp.replace(path)
    for d in out["days"]:
        print("FOOTBALL_LEAGUE_QUALITY "+json.dumps({"date":d["date"],"status":d["status"],"rows":d.get("evaluatedRows"),"groups":len(d.get("leagues",[])),"columns":d.get("columns"),"freshness":d.get("freshness")},ensure_ascii=False))
if __name__=="__main__":main()
