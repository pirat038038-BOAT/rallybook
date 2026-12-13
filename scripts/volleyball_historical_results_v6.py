"""Import reviewed historical results for previously bound Priority A fixtures.
Uses the existing result observation schema. No network requests.
"""
from itertools import islice
from volleyball_priority_mapping_v6 import mapping
from volleyball_source_integration_v2 import resolve, _stamp
from volleyball_refresh_v2 import _apply, _utc, migrate as migrate_results
from volleyball_archive_import_v3 import verified_sets, fill_sets
from volleyball_season_round_v6 import migrate as migrate_rounds, record

def migrate(conn):
    migrate_results(conn)
    migrate_rounds(conn)
    with conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS vb6_set_score_observations (
            source_id INTEGER NOT NULL REFERENCES vb2_sources(id),
            match_id INTEGER NOT NULL REFERENCES vb2_matches(id),
            observed_at TEXT NOT NULL,
            evidence_url TEXT NOT NULL,
            set_no INTEGER NOT NULL CHECK(set_no BETWEEN 1 AND 5),
            home_points INTEGER NOT NULL CHECK(home_points>=0),
            away_points INTEGER NOT NULL CHECK(away_points>=0),
            PRIMARY KEY(source_id,match_id,observed_at,set_no))""")

def import_results(conn, registry_key, source_id, external_season_id, records, *, now, dry_run=True):
    if conn.in_transaction or type(dry_run) is not bool:
        raise ValueError("Clean connection and explicit dry_run required")
    clock=_stamp(now)
    rows=list(islice(records,5001))
    if not 1<=len(rows)<=5000:
        raise ValueError("Batch size must be 1–5000")
    conn.execute("BEGIN IMMEDIATE")
    try:
        eligible=[r for r in mapping(conn)["rows"] if r["key"]==registry_key and r["state"]=="bound"]
        if len(eligible)!=1 or source_id not in {b["sourceId"] for b in eligible[0]["approved_bindings"]}:
            raise PermissionError("Priority league/source mapping not approved")
        sid=resolve(conn,source_id,"season",external_season_id)
        if sid not in {s["id"] for s in eligible[0]["seasons"]}:
            raise ValueError("Reviewed season not in priority league")
        checked=[]
        for r in rows:
            if r.get("status")!="completed" or r.get("sourceConflicts") or r.get("periodScoreConflict"):
                raise ValueError("Unconflicted completed result required")
            mid=resolve(conn,source_id,"match",r["external_id"])
            m=conn.execute("""SELECT m.season_id,m.start_utc,c.discipline FROM vb2_matches m
                JOIN vb2_seasons s ON s.id=m.season_id JOIN vb2_competitions c ON c.id=s.competition_id WHERE m.id=?""",(mid,)).fetchone()
            if not m or m[0]!=sid or not m[1] or _stamp(m[1])!=_stamp(r["start_utc"]):
                raise ValueError("Fixture season or start mismatch")
            if not _stamp(m[1])<=_stamp(r["observed_at"])<=clock:
                raise ValueError("Observation time invalid")
            h,a=r["home_sets"],r["away_sets"]
            if type(h) is not int or type(a) is not int:
                raise ValueError("Integer totals required")
            if r.get("winner") is not None and (type(r["winner"]) is not int or r["winner"]!=(1 if h>a else 2)):
                raise ValueError("Winner conflict")
            parts=verified_sets(r.get("period_scores"),h,a,m[2])
            checked.append((mid,r,parts))
        result=_apply(conn,source_id,rows,_utc(now))
        sets=observations=0
        for mid,r,parts in checked:
            sets+=fill_sets(conn,mid,parts)
            for no,hp,ap in parts:
                key=(source_id,mid,_utc(r["observed_at"]),no)
                previous=conn.execute("""SELECT home_points,away_points,evidence_url FROM vb6_set_score_observations
                    WHERE source_id=? AND match_id=? AND observed_at=? AND set_no=?""",key).fetchone()
                if previous is not None and tuple(previous)!=(hp,ap,r["evidence_url"]):
                    raise ValueError("Set score observation conflict")
                if previous is None:
                    conn.execute("""INSERT INTO vb6_set_score_observations
                        (source_id,match_id,observed_at,set_no,home_points,away_points,evidence_url)
                        VALUES(?,?,?,?,?,?,?)""",(*key,hp,ap,r["evidence_url"]))
            observations+=int(record(conn,source_id,r["external_id"],external_season_id,r,now))
        if dry_run:conn.rollback()
        else:conn.commit()
        return {"version":"6.5","dry_run":dry_run,"selected":len(rows),**result,
                "set_scores_added":sets,"fixture_observations_added":observations}
    except Exception:
        conn.rollback()
        raise
