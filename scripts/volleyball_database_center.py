"""Read-only query layer for Volleyball Database V2 (no provider requests)."""
from datetime import date
import sqlite3
import unicodedata

# SQL fragments are fixed, never supplied by callers.
VIEWS = {
    "teams": (
        "vb2_teams t", "t.*", "t.id", "t.name COLLATE NOCASE, t.id",
        ("t.name", "t.country"), {"gender":"t.gender","discipline":"t.discipline","country":"t.country","kind":"t.kind"}),
    "people": (
        "vb2_people p", "p.*", "p.id", "p.name COLLATE NOCASE, p.id",
        ("p.name","p.nationality","p.position"), {"role":"p.role","country":"p.nationality","position":"p.position"}),
    "competitions": (
        "vb2_competitions c", "c.*", "c.id", "c.name COLLATE NOCASE, c.id",
        ("c.name","c.country"), {"gender":"c.gender","discipline":"c.discipline","country":"c.country","level":"c.level"}),
    "seasons": (
        "vb2_seasons s JOIN vb2_competitions c ON c.id=s.competition_id",
        "s.id,s.competition_id,s.label,c.name AS competition,c.country,c.gender,c.discipline",
        "s.id","c.name COLLATE NOCASE,s.label DESC,s.id",
        ("c.name","s.label"), {"gender":"c.gender","discipline":"c.discipline","country":"c.country","competition_id":"s.competition_id","season":"s.label"}),
    "matches": (
        "vb2_matches m JOIN vb2_seasons s ON s.id=m.season_id JOIN vb2_competitions c ON c.id=s.competition_id JOIN vb2_teams h ON h.id=m.home_id JOIN vb2_teams a ON a.id=m.away_id",
        "m.*,s.label AS season,c.name AS competition,c.gender,c.discipline,c.country,h.name AS home_team,a.name AS away_team",
        "m.id","m.start_utc IS NULL,m.start_utc DESC,m.id",
        ("h.name","a.name","c.name"), {"gender":"c.gender","discipline":"c.discipline","country":"c.country","competition_id":"c.id","season":"s.label","status":"m.status"}),
    "transfers": (
        "vb2_transfers x JOIN vb2_people p ON p.id=x.person_id LEFT JOIN vb2_teams f ON f.id=x.from_team_id LEFT JOIN vb2_teams t ON t.id=x.to_team_id",
        "x.*,p.name AS person,f.name AS from_team,t.name AS to_team",
        "x.id","x.announced_on IS NULL,x.announced_on DESC,x.id",
        ("p.name","f.name","t.name"), {"person_id":"x.person_id","season":"x.season_label","status":"x.status"}),
    "rankings": (
        "vb2_rankings r JOIN vb2_teams t ON t.id=r.team_id JOIN vb2_sources z ON z.id=r.source_id",
        "r.*,t.name AS team,t.gender,t.discipline,t.country,z.name AS source",
        "r.id","r.as_of DESC,r.ranking_type,r.source_id,r.rank,r.id",
        ("t.name","z.name","r.ranking_type"), {"gender":"t.gender","discipline":"t.discipline","country":"t.country","ranking_type":"r.ranking_type","source_id":"r.source_id","as_of":"r.as_of"}),
}

def _norm(value):
    return unicodedata.normalize("NFKC", str(value or "")).casefold()

def _rows(conn, sql, params=()):
    cur = conn.execute(sql, params)
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, row)) for row in cur]

def _day(value):
    if not isinstance(value, str) or date.fromisoformat(value).isoformat() != value:
        raise ValueError("Use YYYY-MM-DD")
    return value

def search(conn, entity, query="", filters=None, page=1, page_size=50):
    """Return a stable, paginated result. Dates for matches are UTC calendar days."""
    if entity not in VIEWS:
        raise ValueError("Unknown entity")
    if type(page) is not int or page < 1 or page > 100000:
        raise ValueError("Invalid page")
    if type(page_size) is not int or not 1 <= page_size <= 200:
        raise ValueError("Invalid page_size")
    if not isinstance(query, str) or len(query) > 200:
        raise ValueError("Invalid search query")
    source, select, key, order, columns, allowed = VIEWS[entity]
    conn.create_function("vb2_norm", 1, _norm, deterministic=True)
    clauses, args = [], []
    if query.strip():
        clauses.append("(" + " OR ".join("instr(vb2_norm("+c+"), ?) > 0" for c in columns) + ")")
        args.extend([_norm(query.strip())] * len(columns))
    filters = dict(filters or {})
    for name, value in filters.items():
        if value is None or value == "":
            continue
        if entity == "matches" and name in ("date_from","date_to"):
            clauses.append("substr(m.start_utc,1,10) " + (">=" if name == "date_from" else "<=") + " ?")
            args.append(_day(value))
        elif entity == "matches" and name == "team_id":
            if type(value) is not int or value < 1:
                raise ValueError("Invalid team_id")
            clauses.append("(m.home_id=? OR m.away_id=?)")
            args.extend([value,value])
        elif name in allowed:
            if name.endswith("_id") and (type(value) is not int or value < 1):
                raise ValueError("Invalid ID")
            if not isinstance(value, (str,int)):
                raise ValueError("Invalid filter value")
            clauses.append(allowed[name] + " = ?")
            args.append(value)
        else:
            raise ValueError("Unsupported filter: " + name)
    if entity == "matches" and filters.get("date_from") and filters.get("date_to"):
        if filters["date_from"] > filters["date_to"]:
            raise ValueError("date_from must not exceed date_to")
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    total = conn.execute("SELECT count(*) FROM "+source+where,args).fetchone()[0]
    rows = _rows(conn,"SELECT "+select+" FROM "+source+where+" ORDER BY "+order+" LIMIT ? OFFSET ?",[*args,page_size,(page-1)*page_size])
    return {"entity":entity,"page":page,"page_size":page_size,"total":total,"rows":rows}

def match_detail(conn, match_id):
    if type(match_id) is not int or match_id < 1:
        raise ValueError("Invalid match ID")
    source, select, *_ = VIEWS["matches"]
    rows = _rows(conn,"SELECT "+select+" FROM "+source+" WHERE m.id=?",(match_id,))
    if not rows:
        return None
    result = rows[0]
    result["sets"] = _rows(conn,"SELECT set_no,home_points,away_points FROM vb2_set_scores WHERE match_id=? ORDER BY set_no",(match_id,))
    return result

def inventory(conn):
    """Counts are local records, not percentages of the world's volleyball data."""
    counts = {name:conn.execute("SELECT count(*) FROM "+table).fetchone()[0]
              for name,table in (("teams","vb2_teams"),("people","vb2_people"),
                ("competitions","vb2_competitions"),("seasons","vb2_seasons"),
                ("matches","vb2_matches"),("transfers","vb2_transfers"),
                ("rankings","vb2_rankings"),("rosters","vb2_rosters"),
                ("set_scores","vb2_set_scores"))}
    counts["completed_matches"] = conn.execute("SELECT count(*) FROM vb2_matches WHERE status='completed'").fetchone()[0]
    counts["completed_with_any_set_scores"] = conn.execute("SELECT count(*) FROM vb2_matches m WHERE status='completed' AND EXISTS(SELECT 1 FROM vb2_set_scores s WHERE s.match_id=m.id)").fetchone()[0]
    counts["coverage_percent"] = None
    return counts
