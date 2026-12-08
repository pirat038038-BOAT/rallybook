"""V2.6: evidence-backed player match statistics; no network access."""
from datetime import datetime
from urllib.parse import urlsplit
from volleyball_database_center import _rows
from volleybox_database_v2 import initialize

METRICS = ("sets_played","total_points","attack_points","block_points","serve_aces",
           "attack_attempts","attack_errors","reception_attempts","reception_positive")
DDL = """
CREATE TABLE IF NOT EXISTS vb2_player_match_stats (
 match_id INTEGER NOT NULL REFERENCES vb2_matches(id),
 person_id INTEGER NOT NULL REFERENCES vb2_people(id),
 team_id INTEGER NOT NULL REFERENCES vb2_teams(id),
 source_id INTEGER NOT NULL REFERENCES vb2_sources(id),
 evidence_url TEXT NOT NULL,
 observed_at TEXT NOT NULL,
 sets_played INTEGER CHECK(sets_played BETWEEN 1 AND 5),
 total_points INTEGER CHECK(total_points>=0),
 attack_points INTEGER CHECK(attack_points>=0),
 block_points INTEGER CHECK(block_points>=0),
 serve_aces INTEGER CHECK(serve_aces>=0),
 attack_attempts INTEGER CHECK(attack_attempts>=0),
 attack_errors INTEGER CHECK(attack_errors>=0),
 reception_attempts INTEGER CHECK(reception_attempts>=0),
 reception_positive INTEGER CHECK(reception_positive>=0),
 PRIMARY KEY(match_id,person_id,source_id)
);
CREATE INDEX IF NOT EXISTS vb2_player_stats_history
 ON vb2_player_match_stats(person_id,source_id,match_id);
"""

def migrate(conn):
    initialize(conn)
    try:
        conn.executescript("BEGIN;\n"+DDL+"\nCOMMIT;")
    except Exception:
        if conn.in_transaction:
            conn.rollback()
        raise

def _id(value):
    if type(value) is not int or value<1:
        raise ValueError("Positive integer ID required")
    return value

def _time(value):
    if not isinstance(value,str):
        raise ValueError("Timestamp required")
    dt=datetime.fromisoformat(value.replace("Z","+00:00"))
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError("Timestamp offset required")
    return dt

def import_appearance(conn, *, match_id, person_id, team_id, source_id,
                      evidence_url, observed_at, metrics, appearance_confirmed):
    """Only import an explicitly verified appearance from an authorized source.

    Caller must verify identity and source rights, evidence and metric definitions.
    Identical retries are safe. Corrections require review, never silent overwrite.
    """
    for value in (match_id,person_id,team_id,source_id):
        _id(value)
    if appearance_confirmed is not True:
        raise ValueError("Explicit appearance evidence required")
    _time(observed_at)
    if not isinstance(evidence_url,str) or len(evidence_url)>2048:
        raise ValueError("HTTPS evidence URL required")
    url=urlsplit(evidence_url)
    if url.scheme!="https" or not url.hostname or url.username or url.password:
        raise ValueError("HTTPS evidence URL required")
    if not isinstance(metrics,dict) or set(metrics)-set(METRICS):
        raise ValueError("Unsupported metrics")
    m={k:metrics.get(k) for k in METRICS}
    for value in m.values():
        if value is not None and (type(value) is not int or value<0 or value>100000):
            raise ValueError("Invalid metric")
    if m["sets_played"] is not None and not 1<=m["sets_played"]<=5:
        raise ValueError("Invalid sets played")
    if all(m[k] is not None for k in ("attack_points","attack_errors","attack_attempts")):
        if m["attack_points"]+m["attack_errors"]>m["attack_attempts"]:
            raise ValueError("Attack counts conflict")
    for numerator,denominator in (("attack_points","attack_attempts"),("attack_errors","attack_attempts"),("reception_positive","reception_attempts")):
        if m[numerator] is not None and m[denominator] is not None and m[numerator]>m[denominator]:
            raise ValueError("Metric exceeds attempts")
    if all(m[k] is not None for k in ("total_points","attack_points","block_points","serve_aces")):
        if m["total_points"]!=m["attack_points"]+m["block_points"]+m["serve_aces"]:
            raise ValueError("Total points conflict")
    conn.execute("SAVEPOINT vb2_appearance")
    try:
        rights=conn.execute("SELECT import_permission,permission_note FROM vb2_sources WHERE id=?",(source_id,)).fetchone()
        if not rights or rights[0] not in ("owned","licensed","open_license") or not rights[1].strip():
            raise PermissionError("Source not approved for durable import")
        row=conn.execute("SELECT home_id,away_id,status,home_sets,away_sets FROM vb2_matches WHERE id=?",(match_id,)).fetchone()
        if not row or team_id not in row[:2] or row[2]!="completed":
            raise ValueError("Completed match and participating team required")
        if not conn.execute("SELECT 1 FROM vb2_people WHERE id=? AND role='player'",(person_id,)).fetchone():
            raise ValueError("Player identity required")
        if m["sets_played"] is not None and row[3] is not None and row[4] is not None and m["sets_played"]>row[3]+row[4]:
            raise ValueError("Sets played exceeds match sets")
        values=(team_id,evidence_url,observed_at,*(m[k] for k in METRICS))
        columns="team_id,evidence_url,observed_at,"+",".join(METRICS)
        existing=conn.execute("SELECT "+columns+" FROM vb2_player_match_stats WHERE match_id=? AND person_id=? AND source_id=?",(match_id,person_id,source_id)).fetchone()
        if existing is not None:
            if tuple(existing)!=values:
                raise ValueError("Conflicting appearance: manual review required")
        else:
            all_values=(match_id,person_id,source_id,*values)
            conn.execute("INSERT INTO vb2_player_match_stats(match_id,person_id,source_id,"+columns+") VALUES("+",".join("?" for _ in all_values)+")",all_values)
        conn.execute("RELEASE vb2_appearance")
    except Exception:
        conn.execute("ROLLBACK TO vb2_appearance")
        conn.execute("RELEASE vb2_appearance")
        raise

def player_statistics(conn, person_id, source_id, season_id=None):
    """One source only; null metrics excluded, counts disclose partial coverage."""
    _id(person_id)
    _id(source_id)
    params=[person_id,source_id]
    where="p.person_id=? AND p.source_id=? AND m.status='completed'"
    if season_id is not None:
        where+=" AND m.season_id=?"
        params.append(_id(season_id))
    rows=_rows(conn,"SELECT p.*,m.season_id,m.start_utc,t.name AS team FROM vb2_player_match_stats p JOIN vb2_matches m ON m.id=p.match_id JOIN vb2_teams t ON t.id=p.team_id WHERE "+where+" ORDER BY m.start_utc,m.id",params)
    totals={}
    for k in METRICS:
        observed=[r[k] for r in rows if r[k] is not None]
        totals[k]={"sum":sum(observed) if observed else None,"observed_matches":len(observed)}
    def ratio(num_keys,den,signs):
        valid=[r for r in rows if all(r[k] is not None for k in (*num_keys,den))]
        denominator=sum(r[den] for r in valid)
        numerator=sum(sum(r[k]*sign for k,sign in zip(num_keys,signs)) for r in valid)
        return {"percent":round(numerator*100/denominator,2) if denominator else None,
                "paired_matches":len(valid),"attempts":denominator}
    paired=[r for r in rows if r["total_points"] is not None and r["sets_played"] is not None]
    sets=sum(r["sets_played"] for r in paired)
    points=totals["total_points"]
    return {"person_id":person_id,"source_id":source_id,"season_id":season_id,
            "observed_appearances":len(rows),"metrics":totals,
            "points_per_observed_match":round(points["sum"]/points["observed_matches"],2) if points["observed_matches"] else None,
            "points_per_set":round(sum(r["total_points"] for r in paired)/sets,2) if sets else None,
            "points_per_set_paired_matches":len(paired),
            "attack_efficiency":ratio(("attack_points","attack_errors"),"attack_attempts",(1,-1)),
            "positive_reception_rate":ratio(("reception_positive",),"reception_attempts",(1,)),
            "coverage_percent":None,"match_history":rows}
