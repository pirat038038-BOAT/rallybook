"""Local, read-only export for Volleyball League Center V6.66.

Export one reviewed league/season/team directory, optionally one player and
one source. The JSON is intended for a local browser file picker, not public
deployment. Do not commit exported files or publish without separate rights.
"""
import argparse
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from volleyball_player_profile_v652 import build

def export(conn, now, *, league_key, season_id, team_id, person_id=None, source_id=None):
    if (person_id is None) != (source_id is None):
        raise ValueError("Specify both player and source, or neither")
    report=build(conn,now,league_key=league_key,season_id=season_id,team_id=team_id,
                 person_id=person_id,source_id=source_id,window=25,side="overall")
    if report.get("state")!="audited":
        raise ValueError("Reviewed database schema unavailable")
    directory=report["directory"]
    if len(directory)>250:
        raise ValueError("Directory exceeds 250 players; review team scope")
    detail=None
    if person_id is not None:
        player=next((p for p in directory if p["id"]==person_id and source_id in p["sources"]),None)
        if player is None:
            raise ValueError("Player/source outside reviewed scope")
        source=conn.execute("SELECT name FROM vb2_sources WHERE id=?",(source_id,)).fetchone()
        if not source:
            raise ValueError("Source unavailable")
        profiles=[{k:v for k,v in p.items() if k!="photoUrl"} for p in report["profiles"] if p["sourceId"]==source_id]
        detail={"personId":person_id,"sourceId":source_id,"source":source[0],
                "profiles":profiles,"history":report["history"],
                "forms":[f for f in report["forms"] if f["sourceId"]==source_id],
                "historyTotal":report["historyTotal"]}
    return {"schema":"rallybook.volleyball.player.local.v1","generatedAt":now,
            "league":league_key,"seasonId":season_id,"season":report["season"],
            "teamId":team_id,"team":report["team"],"directory":directory,
            "detail":detail,"note":"Reviewed stored observations only; history limited to latest 25 eligible appearances. No complete roster or appearance denominator."}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db",required=True,type=Path)
    p.add_argument("--league-key",required=True)
    p.add_argument("--season-id",required=True,type=int)
    p.add_argument("--team-id",required=True,type=int)
    p.add_argument("--person-id",type=int)
    p.add_argument("--source-id",type=int)
    p.add_argument("--out",required=True,type=Path)
    a=p.parse_args()
    db=a.db.resolve(strict=True)
    out=a.out.resolve()
    repo=Path(__file__).resolve().parents[1]
    if out==db or out==repo or repo in out.parents:
        p.error("Output must be outside the repository and database")
    if out.suffix.lower()!=".json":
        p.error("Output must be a JSON file")
    now=datetime.now(timezone.utc).isoformat()
    with closing(sqlite3.connect(db.as_uri()+"?mode=ro",uri=True)) as conn:
        conn.execute("PRAGMA query_only=ON")
        conn.execute("BEGIN")
        doc=export(conn,now,league_key=a.league_key,season_id=a.season_id,
                   team_id=a.team_id,person_id=a.person_id,source_id=a.source_id)
    payload=json.dumps(doc,ensure_ascii=False,allow_nan=False,indent=2)
    if len(payload.encode("utf-8"))>2*1024*1024:
        p.error("Export exceeds 2 MiB")
    with out.open("x",encoding="utf-8") as f:
        f.write(payload+"\n")
    print("Local export created:",out)
if __name__=="__main__":
    main()
