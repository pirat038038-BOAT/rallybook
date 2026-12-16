"""Local point-in-time rank export for Volleyball League Center V6.68.

Uses the reviewed V6.41 audit. No provider calls, database writes or public
publication. Export files outside the repository for local browser import.
"""
import argparse
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from volleyball_opponent_rank_v641 import build

def export(conn, now, *, league_key, season, team_id, start_day=None, days=366,
           source_id=None, phase=None, pool=None):
    if not league_key or not season or type(team_id) is not int or team_id<1:
        raise ValueError("Select league, season and team")
    report=build(conn,now,league_key=league_key,season=season,team_id=team_id,
                 start_day=start_day,days=days,source_id=source_id,phase=phase,pool=pool,
                 page_size=25)
    if report.get("state")!="audited":
        raise ValueError("Reviewed rank schema unavailable")
    if not report["rows"]:
        raise ValueError("No stored completed matches in selected scope")
    rows=[]
    for r in reversed(report["rows"]):
        home=r["homeId"]==team_id
        own,opp=(r["rankA"],r["rankB"]) if home else (r["rankB"],r["rankA"])
        rows.append({"id":r["id"],"date":r["date"],"time":r["time"],"startUtc":r["startUtc"],
                     "team":r["teamA"] if home else r["teamB"],"opponent":r["teamB"] if home else r["teamA"],
                     "side":"home" if home else "away","ownRank":own,"opponentRank":opp,
                     "rankDifference":opp-own if own is not None and opp is not None else None,
                     "result":r["resultA"] if home else r["resultB"],"rankState":r["rankState"],
                     "snapshotId":r["snapshotId"],"source":r["source"],"phase":r["phase"],"pool":r["pool"],
                     "effectiveAt":r["effectiveAt"],"observedAt":r["observedAt"]})
    return {"schema":"rallybook.volleyball.rank.local.v1","generatedAt":report["asOf"],
            "league":league_key,"season":season,"teamId":team_id,"team":rows[-1]["team"],
            "startDay":report["startDay"],"days":days,"storedMatches":report["total"],
            "rows":rows,"note":"Latest 25 stored completed matches in export scope. Rank pairs require reviewed pre-kickoff evidence. Missing ranks are not replaced."}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db",required=True,type=Path)
    p.add_argument("--league-key",required=True)
    p.add_argument("--season",required=True)
    p.add_argument("--team-id",required=True,type=int)
    p.add_argument("--start-day")
    p.add_argument("--days",type=int,default=366)
    p.add_argument("--source-id",type=int)
    p.add_argument("--phase")
    p.add_argument("--pool")
    p.add_argument("--out",required=True,type=Path)
    a=p.parse_args()
    db=a.db.resolve(strict=True);out=a.out.resolve()
    repo=Path(__file__).resolve().parents[1]
    if out==db or out==repo or repo in out.parents or out.suffix.lower()!=".json":
        p.error("Choose a new JSON file outside the repository and database")
    with closing(sqlite3.connect(db.as_uri()+"?mode=ro",uri=True)) as conn:
        conn.execute("PRAGMA query_only=ON")
        conn.execute("BEGIN")
        doc=export(conn,datetime.now(timezone.utc).isoformat(),league_key=a.league_key,
                   season=a.season,team_id=a.team_id,start_day=a.start_day,days=a.days,
                   source_id=a.source_id,phase=a.phase,pool=a.pool)
    payload=json.dumps(doc,ensure_ascii=False,allow_nan=False,indent=2)
    if len(payload.encode("utf-8"))>1024*1024:p.error("Export exceeds 1 MiB")
    with out.open("x",encoding="utf-8") as f:f.write(payload+"\n")
    print("Local rank export created:",out)
if __name__=="__main__":main()
