"""Reviewed identity bindings for V2.7. No automatic fuzzy merging or network I/O."""
from datetime import datetime, timezone
from urllib.parse import urlsplit
from volleyball_database_center import _rows
from volleybox_database_v2 import initialize

TABLES={"team":"vb2_teams","person":"vb2_people","competition":"vb2_competitions",
        "season":"vb2_seasons","match":"vb2_matches"}
DDL="""
CREATE TABLE IF NOT EXISTS vb2_binding_reviews (
 source_id INTEGER NOT NULL,
 entity_type TEXT NOT NULL,
 external_id TEXT NOT NULL,
 reviewer TEXT NOT NULL,
 review_note TEXT NOT NULL,
 reviewed_at TEXT NOT NULL,
 PRIMARY KEY(source_id,entity_type,external_id),
 FOREIGN KEY(source_id,entity_type,external_id)
 REFERENCES vb2_source_records(source_id,entity_type,external_id)
);
CREATE INDEX IF NOT EXISTS vb2_source_canonical
 ON vb2_source_records(entity_type,canonical_id,source_id);
"""

def migrate(conn):
    initialize(conn)
    try:
        conn.executescript("BEGIN;\n"+DDL+"\nCOMMIT;")
    except Exception:
        if conn.in_transaction:
            conn.rollback()
        raise

def _id(v):
    if type(v) is not int or v<1:
        raise ValueError("Positive integer ID required")
    return v

def _text(v,limit):
    if not isinstance(v,str) or not v.strip() or len(v)>limit or v!=v.strip():
        raise ValueError("Nonempty bounded text required")
    return v

def _stamp(v):
    _text(v,80)
    dt=datetime.fromisoformat(v.replace("Z","+00:00"))
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError("Timezone offset required")
    return dt.astimezone(timezone.utc)

def _source(conn,source_id):
    _id(source_id)
    row=conn.execute("SELECT import_permission,permission_note FROM vb2_sources WHERE id=?",(source_id,)).fetchone()
    if not row or row[0] not in ("owned","licensed","open_license") or not row[1].strip():
        raise PermissionError("Source not approved for durable import")

def _entity(conn,kind,canonical_id):
    if kind not in TABLES:
        raise ValueError("Unknown entity type")
    _id(canonical_id)
    if not conn.execute("SELECT 1 FROM "+TABLES[kind]+" WHERE id=?",(canonical_id,)).fetchone():
        raise ValueError("Unknown canonical entity")

def bind_reviewed_batch(conn,source_id,records,*,reviewer,review_note,reviewed_at):
    """Bind already reviewed external IDs. Entire batch rolls back on conflict.
    A trusted administrator must independently verify identity and permission.
    Existing bindings are immutable; corrections require separate review.
    """
    _text(reviewer,120)
    _text(review_note,2000)
    review_time=_stamp(reviewed_at)
    rows=list(records)
    if not 1<=len(rows)<=5000:
        raise ValueError("Batch size must be 1–5000")
    seen=set()
    inserted=unchanged=0
    conn.execute("SAVEPOINT vb2_bindings")
    try:
        _source(conn,source_id)
        for r in rows:
            kind=r["entity_type"]
            external=_text(r["external_id"],250)
            canonical=_id(r["canonical_id"])
            _entity(conn,kind,canonical)
            key=(kind,external)
            if key in seen:
                raise ValueError("Duplicate external ID in batch")
            seen.add(key)
            evidence=_text(r["source_url"],2048)
            parsed=urlsplit(evidence)
            if parsed.scheme!="https" or not parsed.hostname or parsed.username or parsed.password:
                raise ValueError("HTTPS evidence URL required")
            observed=_stamp(r["observed_at"])
            if observed>review_time:
                raise ValueError("Observation is later than review")
            old=conn.execute("""SELECT a.canonical_id,a.source_url,a.observed_at,b.reviewer
                FROM vb2_source_records a LEFT JOIN vb2_binding_reviews b
                USING(source_id,entity_type,external_id)
                WHERE a.source_id=? AND a.entity_type=? AND a.external_id=?""",
                (source_id,kind,external)).fetchone()
            if old is not None:
                if old[0]!=canonical:
                    raise ValueError("Conflicting canonical ID; manual correction required")
                if old[3] is not None:
                    unchanged+=1
                    continue
                if old[1]!=evidence or _stamp(old[2])!=observed:
                    raise ValueError("Unreviewed legacy binding evidence differs")
            else:
                conn.execute("INSERT INTO vb2_source_records VALUES(?,?,?,?,?,?)",
                    (source_id,kind,external,canonical,evidence,r["observed_at"]))
            conn.execute("INSERT INTO vb2_binding_reviews VALUES(?,?,?,?,?,?)",
                (source_id,kind,external,reviewer,review_note,reviewed_at))
            inserted+=1
        conn.execute("RELEASE vb2_bindings")
        return {"reviewed":inserted,"unchanged":unchanged}
    except Exception:
        conn.execute("ROLLBACK TO vb2_bindings")
        conn.execute("RELEASE vb2_bindings")
        raise

def resolve(conn,source_id,entity_type,external_id):
    """Resolve only reviewed, still authorized, existing canonical entities."""
    _source(conn,source_id)
    if entity_type not in TABLES:
        raise ValueError("Unknown entity type")
    _text(external_id,250)
    row=conn.execute("""SELECT a.canonical_id FROM vb2_source_records a
        JOIN vb2_binding_reviews b USING(source_id,entity_type,external_id)
        WHERE a.source_id=? AND a.entity_type=? AND a.external_id=?""",
        (source_id,entity_type,external_id)).fetchone()
    if row is None:
        return None
    _entity(conn,entity_type,row[0])
    return row[0]

def source_inventory(conn):
    """Counts by source and entity type; not global coverage."""
    return _rows(conn,"""SELECT s.id AS source_id,s.name AS source,
        s.import_permission,a.entity_type,count(a.external_id) AS bindings,
        count(b.external_id) AS reviewed_bindings,
        count(DISTINCT CASE WHEN b.external_id IS NOT NULL THEN a.canonical_id END)
          AS distinct_reviewed_entities
        FROM vb2_sources s LEFT JOIN vb2_source_records a ON a.source_id=s.id
        LEFT JOIN vb2_binding_reviews b USING(source_id,entity_type,external_id)
        GROUP BY s.id,s.name,s.import_permission,a.entity_type
        ORDER BY s.name,a.entity_type""")
