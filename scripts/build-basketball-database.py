"""Build a local SQLite read model from canonical basketball daily boards.

No network, provider payloads, API quota or writes to canonical boards.
The generated database is disposable; canonical gzip JSON remains authoritative.
"""
import argparse
from collections import Counter, defaultdict
from contextlib import closing
import datetime as dt
import json
import hashlib
import copy
import re
import os
from pathlib import Path
import runpy
import sqlite3
import tempfile

ROOT = Path(__file__).resolve().parents[1]
APP_ID = 0x52424231
F = runpy.run_path(str(ROOT/'scripts/basketball-field-recovery.py'))
SCHEMA = """
CREATE TABLE board (
  day TEXT PRIMARY KEY, status TEXT NOT NULL,
  fixture_count INTEGER, completed_count INTEGER, complete_count INTEGER,
  gap_counts TEXT, indexed_count INTEGER
);
CREATE TABLE match (
  day TEXT NOT NULL REFERENCES board(day), match_id TEXT NOT NULL,
  start TEXT, local_time TEXT, competition TEXT, country TEXT, gender TEXT,
  team_a TEXT, team_b TEXT, status TEXT, score_json TEXT,
  period_scores_json TEXT, half_scores_json TEXT, winner_json TEXT,
  PRIMARY KEY(day, match_id)
);
CREATE INDEX match_league_day ON match(competition, day);
CREATE INDEX match_team_a_day ON match(team_a, day);
CREATE INDEX match_team_b_day ON match(team_b, day);
CREATE TABLE league_coverage (
  day TEXT NOT NULL REFERENCES board(day), competition TEXT NOT NULL,
  country TEXT NOT NULL, gender TEXT NOT NULL, completed_count INTEGER NOT NULL,
  complete_count INTEGER NOT NULL, gap_counts TEXT NOT NULL,
  PRIMARY KEY(day, competition, country, gender)
);
CREATE TABLE verified_result (
  day TEXT NOT NULL, match_id TEXT NOT NULL, start_utc TEXT,
  points_a INTEGER NOT NULL, points_b INTEGER NOT NULL,
  winner INTEGER NOT NULL CHECK(winner IN (1,2)),
  PRIMARY KEY(day,match_id),
  FOREIGN KEY(day,match_id) REFERENCES match(day,match_id)
);
CREATE TABLE scoped_team (
  team_id TEXT PRIMARY KEY, name TEXT NOT NULL, competition TEXT NOT NULL,
  country TEXT NOT NULL, gender TEXT NOT NULL,
  UNIQUE(name,competition,country,gender)
);
CREATE TABLE match_team (
  day TEXT NOT NULL, match_id TEXT NOT NULL, side TEXT NOT NULL CHECK(side IN ('A','B')),
  team_id TEXT NOT NULL REFERENCES scoped_team(team_id),
  PRIMARY KEY(day,match_id,side),
  FOREIGN KEY(day,match_id) REFERENCES match(day,match_id)
);
CREATE TABLE match_season (
  day TEXT NOT NULL, match_id TEXT NOT NULL, feed TEXT NOT NULL,
  season_year INTEGER NOT NULL, source TEXT NOT NULL,
  PRIMARY KEY(day,match_id),
  FOREIGN KEY(day,match_id) REFERENCES match(day,match_id)
);
CREATE INDEX season_feed_year ON match_season(feed,season_year);
CREATE VIEW season_directory AS
SELECT s.feed,s.season_year,m.competition,m.country,m.gender,
       MIN(s.day) AS first_seen,MAX(s.day) AS last_seen,COUNT(*) AS fixture_count
FROM match_season s JOIN match m USING(day,match_id)
GROUP BY s.feed,s.season_year,m.competition,m.country,m.gender;
CREATE VIEW observed_season_results AS
WITH eligible AS (
 SELECT r.*,s.feed,s.season_year,
        COUNT(*) OVER (PARTITION BY r.match_id) AS id_count,
        COUNT(*) OVER (PARTITION BY r.team,r.competition,r.country,r.gender,r.start_utc) AS time_count
 FROM verified_team_results r JOIN match_season s USING(day,match_id)
 WHERE r.start_utc IS NOT NULL
)
SELECT feed,season_year,competition,country,gender,team,
       COUNT(*) AS played,SUM(won) AS wins,COUNT(*)-SUM(won) AS losses,
       ROUND(100.0*SUM(won)/COUNT(*),2) AS win_pct,
       SUM(points_for) AS points_for,SUM(points_against) AS points_against
FROM eligible WHERE id_count=2 AND time_count=1
GROUP BY feed,season_year,competition,country,gender,team;
CREATE TABLE verified_period (
  day TEXT NOT NULL, match_id TEXT NOT NULL, segment TEXT NOT NULL,
  points_a INTEGER NOT NULL, points_b INTEGER NOT NULL,
  PRIMARY KEY(day,match_id,segment),
  FOREIGN KEY(day,match_id) REFERENCES verified_result(day,match_id)
);
CREATE VIEW verified_team_periods AS
SELECT p.day,p.match_id,p.segment,t.team_id,t.side,
       CASE WHEN t.side='A' THEN p.points_a ELSE p.points_b END AS points_for,
       CASE WHEN t.side='A' THEN p.points_b ELSE p.points_a END AS points_against
FROM verified_period p JOIN match_team t USING(day,match_id);
CREATE VIEW verified_team_results AS
SELECT m.day,m.match_id,v.start_utc,m.competition,m.country,m.gender,
       m.team_a AS team,m.team_b AS opponent,'A' AS side,
       v.points_a AS points_for,v.points_b AS points_against,
       CASE WHEN v.winner=1 THEN 1 ELSE 0 END AS won
FROM verified_result v JOIN match m USING(day,match_id)
UNION ALL
SELECT m.day,m.match_id,v.start_utc,m.competition,m.country,m.gender,
       m.team_b AS team,m.team_a AS opponent,'B' AS side,
       v.points_b AS points_for,v.points_a AS points_against,
       CASE WHEN v.winner=2 THEN 1 ELSE 0 END AS won
FROM verified_result v JOIN match m USING(day,match_id);
CREATE INDEX result_time ON verified_result(start_utc);
CREATE VIEW team_matches AS
SELECT day, match_id, competition, country, gender, team_a AS team,
       team_b AS opponent, 'A' AS side, status, score_json, winner_json
FROM match WHERE team_a IS NOT NULL AND TRIM(team_a) <> ''
UNION ALL
SELECT day, match_id, competition, country, gender, team_b AS team,
       team_a AS opponent, 'B' AS side, status, score_json, winner_json
FROM match WHERE team_b IS NOT NULL AND TRIM(team_b) <> '';
CREATE VIEW team_directory AS
SELECT team, competition, country, gender, MIN(day) AS first_seen,
       MAX(day) AS last_seen, COUNT(*) AS appearances,
       SUM(CASE WHEN status='completed' THEN 1 ELSE 0 END) AS completed_appearances
FROM team_matches GROUP BY team, competition, country, gender;
CREATE VIEW league_directory AS
SELECT competition, country, gender, MIN(day) AS first_seen,
       MAX(day) AS last_seen, COUNT(*) AS fixture_count
FROM match GROUP BY competition, country, gender;
CREATE VIEW daily_coverage AS
SELECT *, ROUND(100.0*complete_count/NULLIF(completed_count,0),2) AS complete_pct
FROM board;
CREATE VIEW league_totals AS
SELECT competition,country,gender,SUM(completed_count) AS completed_count,
SUM(complete_count) AS complete_count,
ROUND(100.0*SUM(complete_count)/NULLIF(SUM(completed_count),0),2) AS complete_pct
FROM league_coverage GROUP BY competition,country,gender;
"""

def iso_day(value):
    if dt.date.fromisoformat(value).isoformat() != value:
        raise ValueError("expected YYYY-MM-DD")
    return value

def days_to_index(directory, start=None, end=None):
    if (start is None) != (end is None):
        raise ValueError("provide both --from and --to, or neither")
    if start is None:
        days = []
        for path in directory.glob("*.json.gz"):
            try:
                days.append(iso_day(path.name[:-8]))
            except ValueError:
                continue
        return sorted(set(days))
    first, last = map(dt.date.fromisoformat, (iso_day(start), iso_day(end)))
    span = (last-first).days
    if not 0 <= span <= 3660:
        raise ValueError("invalid range or more than 3661 days")
    return [(first+dt.timedelta(days=i)).isoformat() for i in range(span+1)]

def string(value):
    return value if isinstance(value, str) else None

def encoded(value):
    return None if value is None else json.dumps(value, ensure_ascii=False, allow_nan=False,
                                                  separators=(",", ":"))

def counts(result):
    n, c, reasons = result["completedRows"], result["completeRows"], result["counts"]
    if (type(n) is not int or type(c) is not int or not 0 <= c <= n
            or not isinstance(reasons, dict)
            or any(type(v) is not int or v < 0 for v in reasons.values())
            or sum(reasons.values()) != n or reasons.get("complete", 0) != c):
        raise ValueError("inconsistent completeness")
    return n, c, reasons

def scoped_team_id(name, competition, country, gender):
    scope=(name,competition,country,gender)
    if not all(isinstance(v,str) and v.strip() for v in scope):
        return None
    return "rb-basketball-scoped-"+hashlib.sha256(encoded(scope).encode("utf-8")).hexdigest()

def period_segments(row, total):
    """Only index explicitly verified regulation formats; never label halves as quarters."""
    breakdown=F["periods"](row,total)
    if not breakdown:
        return {}
    # Reuse ESPN's explicit feed/format verifier, including multiple overtime.
    probe=copy.deepcopy(row)
    probe["halfScores"]=None
    if probe.get("fieldEvidence") is None:
        probe["fieldEvidence"]={}
    if (isinstance(probe.get("sourceContexts"),list) and isinstance(probe.get("fieldEvidence"),(dict,type(None)))
            and F["espn_regulation_halves"](probe)):
        if row.get("halfScores") not in (None,[],[[],[]],probe["halfScores"]):
            return {}
        regular=2 if probe["halfScoreBasis"]=="reported_halves" else 4
    else:
        # The existing verified API recovery explicitly supplies quarter sums.
        proof=(row.get("fieldEvidence") or {}).get("halfScores") if isinstance(row.get("fieldEvidence"),dict) else None
        if not isinstance(proof,dict) or proof.get("provider")!="API-Basketball" or proof.get("basis")!="authorized_exact_fixture" or proof.get("periodBasis")!="verified_quarter_sum" or proof.get("overtimeExcluded") is not True or row.get("halfScoreBasis")!="verified_quarter_sum":
            return {}
        if (proof.get("source")!="https://api-sports.io/sports/basketball"
                or not F["instant"](proof.get("checkedAt"))
                or not isinstance(proof.get("sourceMatchId"),str) or not proof["sourceMatchId"].isdigit()):
            return {}
        if len(breakdown[0]) not in (4,5):
            return {}
        regular=4
        expected=[[sum(s[:2]) for s in breakdown],[sum(s[2:4]) for s in breakdown]]
        if row.get("halfScores")!=expected:
            return {}
        regulation=[sum(s[:4]) for s in breakdown]
        if len(breakdown[0])==4 and regulation[0]==regulation[1]:
            return {}
        if len(breakdown[0])==5 and (regulation[0]!=regulation[1] or not any(s[4] for s in breakdown)):
            return {}
    result={}
    if regular==4:
        for i in range(4):
            result["Q"+str(i+1)]=[s[i] for s in breakdown]
    half=regular//2
    result["1H"]=[sum(s[:half]) for s in breakdown]
    result["2H"]=[sum(s[half:regular]) for s in breakdown]
    if len(breakdown[0])>regular:
        result["OT"]=[sum(s[regular:]) for s in breakdown]
    return result

def season_context(row):
    """Accept only an explicitly bound ESPN basketball season, not calendar year."""
    if row.get("provider")!="ESPN" or row.get("sourceConflicts"):
        return None
    mid=re.fullmatch(r"espn-basketball-([0-9]+)",str(row.get("id","")))
    if not mid or not F["instant"](row.get("checkedAt")):
        return None
    ids=[row.get("aId"),row.get("bId")]
    if any(type(v) not in (str,int) or not str(v).strip() for v in ids) or str(ids[0])==str(ids[1]):
        return None
    contexts=row.get("sourceContexts")
    if not isinstance(contexts,list):
        return None
    found=set()
    for ctx in contexts:
        if not isinstance(ctx,dict) or ctx.get("provider")!="ESPN":
            continue
        slug=ctx.get("leagueSlug")
        year=ctx.get("seasonYear")
        if not isinstance(slug,str) or not re.fullmatch(r"[a-z0-9-]+",slug):
            continue
        if type(year) is not int or not 1900<=year<=2100:
            continue
        feed="basketball/"+slug
        source=ctx.get("source")
        if (ctx.get("feed")!=feed or ctx.get("tableKey")!=f"ESPN|{feed}|{year}"
                or ctx.get("teamIds")!=[str(v) for v in ids] or source!=row.get("source")
                or not isinstance(source,str)
                or not re.fullmatch(r"https://www\.espn\.com/"+re.escape(slug)+r"/game/_/gameId/"+mid[1]+r"(?:/[^?#]*)?",source)):
            continue
        found.add((feed,year,source))
    return next(iter(found)) if len(found)==1 else None

def index_day(db, day, board, status, classify):
    if status != "ok":
        db.execute("INSERT INTO board(day,status) VALUES (?,?)", (day,status))
        return
    rows = board["matches"]
    if not isinstance(rows,list) or any(not isinstance(row,dict) for row in rows):
        raise ValueError("invalid canonical match list")
    # Reject ambiguous identities from the match read model; still count them
    # in the original completeness denominator and per-league review totals.
    ids = Counter(row["id"] for row in rows if isinstance(row.get("id"),str))
    normalized = [row if isinstance(row.get("id"),str) and row["id"] and ids[row["id"]]==1
                  else {**row,"id":None} for row in rows]
    n,c,reasons = counts(classify(normalized,day))
    selected = [r for r in normalized if r.get("id") and r.get("date")==day]
    db.execute("INSERT INTO board VALUES (?,?,?,?,?,?,?)",
               (day,status,len(rows),n,c,encoded(reasons),len(selected)))
    groups = defaultdict(list)
    for row in normalized:
        key = tuple(string(row.get(k)) or "" for k in ("competition","country","gender"))
        groups[key].append(row)
    total_n=total_c=0
    all_reasons=Counter()
    for key, group in groups.items():
        gn,gc,gr = counts(classify(group,day))
        total_n += gn
        total_c += gc
        all_reasons.update(gr)
        db.execute("INSERT INTO league_coverage VALUES (?,?,?,?,?,?,?)",
                   (day,*key,gn,gc,encoded(gr)))
    if (total_n,total_c)!=(n,c) or all_reasons != Counter(reasons):
        raise ValueError("league totals do not reconcile")
    for row in selected:
        db.execute("INSERT INTO match VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (
            day,row["id"],string(row.get("start")),string(row.get("time")),
            string(row.get("competition")),string(row.get("country")),string(row.get("gender")),
            string(row.get("a")),string(row.get("b")),string(row.get("status")),
            encoded(row.get("score")),encoded(row.get("periodScores")),
            encoded(row.get("halfScores")),encoded(row.get("winner"))))
        season=season_context(row)
        if season:
            db.execute("INSERT INTO match_season VALUES (?,?,?,?,?)",(day,row["id"],*season))
        for side,key in (("A","a"),("B","b")):
            scope=(row.get(key),row.get("competition"),row.get("country"),row.get("gender"))
            team_id=scoped_team_id(*scope)
            if team_id:
                db.execute("INSERT OR IGNORE INTO scoped_team VALUES (?,?,?,?,?)",(team_id,*scope))
                db.execute("INSERT INTO match_team VALUES (?,?,?,?)",(day,row["id"],side,team_id))
        final=F["final"](row)
        a,b=(string(row.get(k)) for k in ("a","b"))
        if (final is not None and a and b and F["identity"](a)
                and F["identity"](b) and F["identity"](a)!=F["identity"](b)
                and not row.get("periodScoreConflict") and not row.get("halfScoreConflict")):
            start=F["instant"](row.get("start"))
            db.execute("INSERT INTO verified_result VALUES (?,?,?,?,?,?)",(
                day,row["id"],start.astimezone(dt.timezone.utc).isoformat(timespec="microseconds") if start else None,
                *final,row["winner"]))
            for segment,points in period_segments(row,final).items():
                db.execute("INSERT INTO verified_period VALUES (?,?,?,?,?)",(day,row["id"],segment,*points))

def build(dist, output, start=None, end=None, replace=False, *, reader=None, classify=None):
    dist, output = Path(dist).resolve(), Path(output).resolve()
    if output.is_relative_to(dist) or output.is_relative_to(ROOT/"data"):
        raise ValueError("output must not be inside canonical/source data")
    if output.suffix not in (".sqlite", ".sqlite3", ".db"):
        raise ValueError("output must be a SQLite filename")
    previous_days=set()
    if output.exists():
        if not replace:
            raise FileExistsError("use --replace for a generated index")
        with closing(sqlite3.connect(output.as_uri()+"?mode=ro",uri=True)) as old:
            if old.execute("PRAGMA application_id").fetchone()[0]!=APP_ID:
                raise ValueError("refusing to replace an unrelated database")
            previous_days={r[0] for r in old.execute("SELECT day FROM board WHERE status='ok'")}
    if reader is None or classify is None:
        source=runpy.run_path(str(ROOT/"scripts/api-basketball-source-board.py"))
        if reader is None:
            reader=lambda path,day: source["P"]["read_input"](source["M"]["read"],path,day,"matches")
        if classify is None:
            classify=source["result_completeness"]
    directory=dist/"sports-daily"/"basketball"
    days=days_to_index(directory,start,end)
    if not days:
        raise ValueError("no canonical dates discovered")
    output.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix=".basketball-index-",suffix=".sqlite",dir=output.parent)
    os.close(fd)
    db=None
    try:
        db=sqlite3.connect(tmp)
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA application_id="+str(APP_ID))
        db.execute("PRAGMA user_version=4")
        db.executescript(SCHEMA)
        with db:
            for day in days:
                board,status=reader(directory/(day+".json.gz"),day)
                index_day(db,day,board,status,classify)
        measured,fixtures,completed,complete,indexed=db.execute(
            "SELECT COUNT(*),SUM(fixture_count),SUM(completed_count),SUM(complete_count),SUM(indexed_count) FROM board WHERE status='ok'"
        ).fetchone()
        current_days={r[0] for r in db.execute("SELECT day FROM board WHERE status='ok'")}
        if previous_days-current_days:
            raise ValueError("previous readable dates would disappear; previous index preserved")
        if not measured:
            raise ValueError("no readable canonical boards; previous index preserved")
        if db.execute("PRAGMA integrity_check").fetchone()[0]!="ok" or db.execute("PRAGMA foreign_key_check").fetchone():
            raise ValueError("database integrity check failed")
        db.close()
        db=None
        os.replace(tmp,output)
        return {"requestedDays":len(days),"measuredDays":measured,"fixtureRows":fixtures,
                "indexedRows":indexed,"completedRows":completed,"completeRows":complete,
                "completePct":round(100*complete/completed,2) if completed else None,
                "scope":"canonical_retained_boards_only"}
    finally:
        if db is not None:
            db.close()
        if os.path.exists(tmp):
            os.unlink(tmp)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dist",type=Path,default=ROOT/"dist")
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--from",dest="start")
    p.add_argument("--to",dest="end")
    p.add_argument("--replace",action="store_true")
    a=p.parse_args()
    print(json.dumps(build(a.dist,a.output,a.start,a.end,a.replace),ensure_ascii=False))
