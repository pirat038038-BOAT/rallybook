"""Read-only recent form from the verified basketball SQLite index."""
import argparse
from contextlib import closing
import datetime as dt
import json
from pathlib import Path
import sqlite3

WINDOWS=(5,10,15,20,25)
SEGMENTS=('Q1','Q2','Q3','Q4','1H','2H','OT')
APP_ID=0x52424231

def summarize(rows, n):
    sample=rows[:n]
    count=len(sample)
    wins=sum(r["won"] for r in sample)
    return {"requested":n,"sampleSize":count,"wins":wins,"losses":count-wins,
            "winPct":round(100*wins/count,2) if count else None,
            "avgPointsFor":round(sum(r["points_for"] for r in sample)/count,2) if count else None,
            "avgPointsAgainst":round(sum(r["points_against"] for r in sample)/count,2) if count else None}

def query(path, team, competition, country, gender, before, opponent=None, season_feed=None, season_year=None):
    if (season_feed is None)!=(season_year is None):
        raise ValueError("provide both season feed and season year")
    if season_year is not None and (type(season_year) is not int or not 1900<=season_year<=2100 or not isinstance(season_feed,str) or not season_feed.startswith("basketball/")):
        raise ValueError("invalid season scope")
    if not all(isinstance(v,str) and v.strip() for v in (team,competition,country,gender)):
        raise ValueError("explicit team, competition, country and gender required")
    t=dt.datetime.fromisoformat(before.replace("Z","+00:00"))
    if t.tzinfo is None:
        raise ValueError("before must include a timezone")
    cutoff=t.astimezone(dt.timezone.utc).isoformat(timespec='microseconds')
    with closing(sqlite3.connect(Path(path).resolve().as_uri()+"?mode=ro",uri=True)) as db:
        if db.execute("PRAGMA application_id").fetchone()[0]!=APP_ID or db.execute("PRAGMA user_version").fetchone()[0]!=4:
            raise ValueError("rebuild basketball index using schema 4")
        db.row_factory=sqlite3.Row
        rows=list(db.execute("""SELECT * FROM verified_team_results
          WHERE team=? AND competition=? AND country=? AND gender=?
          AND start_utc IS NOT NULL AND start_utc<?
          ORDER BY start_utc DESC, day DESC, match_id DESC""",
          (team,competition,country,gender,cutoff)))
        season_keys={(s["day"],s["match_id"]) for s in db.execute("SELECT day,match_id FROM match_season WHERE feed=? AND season_year=?",(season_feed,season_year))} if season_feed is not None else None
        identity=db.execute("SELECT team_id FROM scoped_team WHERE name=? AND competition=? AND country=? AND gender=?", (team,competition,country,gender)).fetchone()
        periods=list(db.execute("""SELECT p.* FROM verified_team_periods p
          JOIN verified_result v USING(day,match_id)
          WHERE p.team_id=? AND v.start_utc<?""", (identity[0],cutoff))) if identity else []
    # Do not interpret side A/B as venue or home/away.
    # Ambiguous identical start times for the same team are excluded.
    from collections import Counter
    times=Counter(r["start_utc"] for r in rows)
    ids=Counter(r["match_id"] for r in rows)
    eligible=[r for r in rows if times[r["start_utc"]]==1 and ids[r["match_id"]]==1]
    eligible=[r for r in eligible if season_keys is None or (r["day"],r["match_id"]) in season_keys]
    by_match={(p["day"],p["match_id"],p["side"],p["segment"]):p for p in periods}
    def segment_windows(data):
        result={}
        for n in WINDOWS:
            sample=data[:n]
            segments={}
            for segment in SEGMENTS:
                scored=[by_match[k] for r in sample if (k:=(r["day"],r["match_id"],r["side"],segment)) in by_match]
                count=len(scored)
                segments[segment]={"sampleSize":count,"windowMatches":len(sample),
                    "avgPointsFor":round(sum(p["points_for"] for p in scored)/count,2) if count else None,
                    "avgPointsAgainst":round(sum(p["points_against"] for p in scored)/count,2) if count else None,
                    "won":sum(p["points_for"]>p["points_against"] for p in scored),
                    "tied":sum(p["points_for"]==p["points_against"] for p in scored),
                    "lost":sum(p["points_for"]<p["points_against"] for p in scored)}
            result[str(n)]=segments
        return result
    h2h=[r for r in eligible if r["opponent"]==opponent] if opponent else []
    def windows(data):return {str(n):summarize(data,n) for n in WINDOWS}
    return {"scope":{"team":team,"competition":competition,"country":country,
                     "gender":gender,"beforeUtc":cutoff,"identityBasis":"exact_scoped_name",
                     "seasonFeed":season_feed,"seasonYear":season_year},
            "eligibleResults":len(eligible),"ambiguousTimeRowsExcluded":sum(times[r["start_utc"]]!=1 for r in rows),
            "duplicateMatchIdRowsExcluded":sum(ids[r["match_id"]]!=1 for r in rows),
            "scopedTeamId":identity[0] if identity else None,
            "overall":windows(eligible),
            "h2h":windows(h2h) if opponent else None,
            "periods":segment_windows(eligible),
            "h2hPeriods":segment_windows(h2h) if opponent else None,
            "opponent":opponent}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--database",required=True)
    for name in ("team","competition","country","gender","before"):
        p.add_argument("--"+name,required=True)
    p.add_argument("--opponent")
    p.add_argument("--season-feed")
    p.add_argument("--season-year",type=int)
    a=p.parse_args()
    print(json.dumps(query(a.database,a.team,a.competition,a.country,a.gender,a.before,a.opponent,a.season_feed,a.season_year),ensure_ascii=False))
