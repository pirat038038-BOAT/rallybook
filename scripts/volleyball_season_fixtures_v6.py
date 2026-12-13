"""Import a normalized full-season schedule from an approved source, without network calls."""
from collections import Counter
from urllib.parse import urlsplit
from volleyball_priority_mapping_v6 import mapping
from volleyball_source_integration_v2 import resolve, bind_reviewed_batch, _stamp, _text
from volleyball_season_round_v6 import record

def import_fixtures(conn, registry_key, source_id, external_season_id, fixtures, *, reviewer, reviewed_at, dry_run=True):
    if conn.in_transaction or type(dry_run) is not bool:
        raise ValueError("Require clean connection and explicit boolean dry_run")
    now=_stamp(reviewed_at)
    rows=list(fixtures)
    if not 1<=len(rows)<=5000:
        raise ValueError("Batch size must be 1–5000")
    keys=Counter(_text(r["external_match_id"],250) for r in rows)
    if any(n!=1 for n in keys.values()):
        raise ValueError("Duplicate fixture ID")
    conn.execute("BEGIN IMMEDIATE")
    try:
        eligible=[r for r in mapping(conn)["rows"] if r["key"]==registry_key and r["state"]=="bound"]
        if len(eligible)!=1 or source_id not in {b["sourceId"] for b in eligible[0]["approved_bindings"]}:
            raise PermissionError("Priority league/source mapping not approved")
        sid=resolve(conn,source_id,"season",external_season_id)
        if sid not in {s["id"] for s in eligible[0]["seasons"]}:
            raise ValueError("Reviewed season not in priority league")
        scope=conn.execute("SELECT c.gender,c.discipline FROM vb2_seasons s JOIN vb2_competitions c ON c.id=s.competition_id WHERE s.id=?",(sid,)).fetchone()
        created=retained=observations=0
        for r in rows:
            external=r["external_match_id"]
            if r.get("status")!="scheduled" or r.get("sourceConflicts"):
                raise ValueError("Only unconflicted scheduled fixtures accepted")
            start=_stamp(r["start_utc"])
            seen=_stamp(r["observed_at"])
            if not seen<=now<=start:
                raise ValueError("Invalid future fixture observation")
            evidence=_text(r["evidence_url"],2048)
            url=urlsplit(evidence)
            if url.scheme!="https" or not url.hostname or url.username or url.password:
                raise ValueError("HTTPS evidence required")
            home=resolve(conn,source_id,"team",r["external_home_id"])
            away=resolve(conn,source_id,"team",r["external_away_id"])
            if home is None or away is None or home==away:
                raise ValueError("Reviewed distinct teams required")
            for tid in (home,away):
                t=conn.execute("SELECT gender,discipline FROM vb2_teams WHERE id=?",(tid,)).fetchone()
                if not t or tuple(t)!=tuple(scope):raise ValueError("Team scope mismatch")
            mid=resolve(conn,source_id,"match",external)
            if mid is not None:
                old=conn.execute("SELECT season_id,home_id,away_id,start_utc,status FROM vb2_matches WHERE id=?",(mid,)).fetchone()
                if not old or tuple(old[:3])!=(sid,home,away) or not old[3] or _stamp(old[3])!=start or old[4]!="scheduled":
                    raise ValueError("Existing fixture changed; review required")
                retained+=1
            else:
                for other in conn.execute("SELECT start_utc FROM vb2_matches WHERE season_id=? AND ((home_id=? AND away_id=?) OR (home_id=? AND away_id=?))",(sid,home,away,away,home)):
                    if not other[0] or abs((_stamp(other[0])-start).total_seconds())<=21600:
                        raise ValueError("Potential duplicate requires reviewed binding")
                mid=conn.execute("INSERT INTO vb2_matches(season_id,home_id,away_id,start_utc,status) VALUES(?,?,?,?,?)",(sid,home,away,start.isoformat(),"scheduled")).lastrowid
                bind_reviewed_batch(conn,source_id,[dict(entity_type="match",external_id=external,canonical_id=mid,source_url=evidence,observed_at=r["observed_at"])],reviewer=reviewer,review_note="Explicitly reviewed full season schedule",reviewed_at=reviewed_at)
                created+=1
            observations+=int(record(conn,source_id,external,external_season_id,r,reviewed_at))
        if dry_run:conn.rollback()
        else:conn.commit()
        return {"version":"6.4","dry_run":dry_run,"selected":len(rows),"created":created,"retained":retained,"observations":observations}
    except Exception:
        conn.rollback()
        raise
