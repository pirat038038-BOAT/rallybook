"""Read-only recent form from the verified basketball SQLite index."""
import argparse
from contextlib import closing
import datetime as dt
import json
from pathlib import Path
import sqlite3

WINDOWS=(5,10,15,20,25)
APP_ID=0x52424231

def summarize(rows, n):
    sample=rows[:n]
    count=len(sample)
    wins=sum(r["won"] for r in sample)
    return {"requested":n,"sampleSize":count,"wins":wins,"losses":count-wins,
            "winPct":round(100*wins/count,2) if count else None,
            "avgPointsFor":round(sum(r["points_for"] for r in sample)/count,2) if count else None,
            "avgPointsAgainst":round(sum(r["points_against"] for r in sample)/count,2) if count else None}

def query(path, team, competition, country, gender, before, opponent=None):
    if not all(isinstance(v,str) and v.strip() for v in (team,competition,country,gender)):
        raise ValueError("explicit team, competition, country and gender required")
    t=dt.datetime.fromisoformat(before.replace("Z","+00:00"))
    if t.tzinfo is None:
        raise ValueError("before must include a timezone")
    cutoff=t.astimezone(dt.timezone.utc).isoformat()
    with closing(sqlite3.connect(Path(path).resolve().as_uri()+"?mode=ro",uri=True)) as db:
        if db.execute("PRAGMA application_id").fetchone()[0]!=APP_ID or db.execute("PRAGMA user_version").fetchone()[0]!=2:
            raise ValueError("rebuild basketball index using schema 2")
        db.row_factory=sqlite3.Row
        rows=list(db.execute("""SELECT * FROM verified_team_results
          WHERE team=? AND competition=? AND country=? AND gender=?
          AND start_utc IS NOT NULL AND start_utc<?
          ORDER BY start_utc DESC, day DESC, match_id DESC""",
          (team,competition,country,gender,cutoff)))
    # Do not interpret side A/B as venue or home/away.
    # Ambiguous identical start times for the same team are excluded.
    from collections import Counter
    times=Counter(r["start_utc"] for r in rows)
    eligible=[r for r in rows if times[r["start_utc"]]==1]
    def windows(data):return {str(n):summarize(data,n) for n in WINDOWS}
    return {"scope":{"team":team,"competition":competition,"country":country,
                     "gender":gender,"beforeUtc":cutoff,"identityBasis":"exact_scoped_name"},
            "eligibleResults":len(eligible),"ambiguousTimeRowsExcluded":len(rows)-len(eligible),
            "overall":windows(eligible),
            "h2h":windows([r for r in eligible if r["opponent"]==opponent]) if opponent else None,
            "opponent":opponent}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--database",required=True)
    for name in ("team","competition","country","gender","before"):
        p.add_argument("--"+name,required=True)
    p.add_argument("--opponent")
    a=p.parse_args()
    print(json.dumps(query(a.database,a.team,a.competition,a.country,a.gender,a.before,a.opponent),ensure_ascii=False))
