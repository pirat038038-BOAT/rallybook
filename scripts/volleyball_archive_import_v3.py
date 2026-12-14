"""V3.1: import reviewed Rallybook archive fixtures without modifying archive files.
No network access. Operator must verify rights and identity mappings first.
"""
import gzip
import json
from pathlib import Path
from datetime import timedelta
from urllib.parse import urlsplit
from volleyball_source_integration_v2 import migrate, resolve, bind_reviewed_batch, _source, _stamp, _id
from volleyball_refresh_v2 import _utc

MAX_BYTES=32*1024*1024

def read_archive(path):
    path=Path(path)
    opener=gzip.open if path.suffix==".gz" else open
    with opener(path,"rb") as f:
        raw=f.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES:
        raise ValueError("Archive too large")
    data=json.loads(raw)
    if not isinstance(data,dict) or data.get("sport")!="volleyball" or not isinstance(data.get("matches"),list):
        raise ValueError("Expected volleyball daily archive")
    return data

def _external(value):
    if type(value) not in (str,int) or not str(value).strip() or len(str(value))>250:
        raise ValueError("Missing external ID")
    return str(value)

def _number(value):
    if type(value) is int and 0<=value<=3:
        return value
    if isinstance(value,str) and value in ("0","1","2","3"):
        return int(value)
    raise ValueError("Invalid set total")

def verified_sets(parts, home, away, discipline):
    """Return full regulation sequence only; missing or conflicting data stays missing."""
    if parts in (None, [], [[], []]):
        return []
    target=3 if discipline=="indoor" else 2
    if not isinstance(parts,list) or len(parts)!=2 or any(not isinstance(side,list) or len(side)!=home+away for side in parts):
        raise ValueError("Incomplete set score sequence")
    wins=[0,0]; result=[]
    for no,(a,b) in enumerate(zip(*parts),1):
        scores=[]
        for v in (a,b):
            if type(v) is int and 0<=v<=999:
                scores.append(v)
            elif isinstance(v,str) and 1<=len(v)<=3 and v.isascii() and v.isdecimal():
                scores.append(int(v))
            else:
                raise ValueError("Invalid set points")
        a,b=scores
        threshold=15 if no==2*target-1 else (25 if discipline=="indoor" else 21)
        if max(wins)>=target or max(a,b)!=max(threshold,min(a,b)+2) or abs(a-b)<2:
            raise ValueError("Nonregulation set result")
        wins[0 if a>b else 1]+=1
        result.append((no,a,b))
    if wins!=[home,away]:
        raise ValueError("Set sequence contradicts final result")
    return result

def fill_sets(conn,mid,parts):
    if not parts:return 0
    old=[tuple(r) for r in conn.execute("SELECT set_no,home_points,away_points FROM vb2_set_scores WHERE match_id=?",(mid,))]
    if not all(tuple(r) in parts for r in old):
        raise ValueError("Existing set score conflict")
    missing=[(mid,*p) for p in parts if p not in old]
    conn.executemany("INSERT INTO vb2_set_scores VALUES(?,?,?,?)",missing)
    return len(missing)

def import_archive(conn, document, source_id, approved_seasons, *, reviewer, reviewed_at, dry_run=True):
    """Explicit per-fixture review manifest: archive ID -> canonical season ID.
    Only the selected provider's own rows are eligible. New match IDs are created
    when team IDs are already reviewed, season scope matches, and timestamps agree.
    Existing match identities and results are never changed; only missing,
    consistent set scores may be appended. Entire batch rolls back on any error.
    """
    if conn.in_transaction:
        raise ValueError("Connection must not have an open transaction")
    if type(dry_run) is not bool:
        raise ValueError("dry_run must be boolean")
    if document.get("sport")!="volleyball" or not isinstance(document.get("matches"),list):
        raise ValueError("Expected volleyball archive")
    if not isinstance(approved_seasons,dict) or not 1<=len(approved_seasons)<=5000:
        raise ValueError("Require explicit review manifest of 1–5000 fixtures")
    review_time=_stamp(reviewed_at)
    _source(conn,source_id)
    provider=conn.execute("SELECT name FROM vb2_sources WHERE id=?",(source_id,)).fetchone()[0]
    selected={}
    for row in document["matches"]:
        if not isinstance(row,dict) or row.get("provider")!=provider:
            continue
        external=row.get("id")
        if not isinstance(external,str) or external not in approved_seasons:
            continue
        if external in selected:
            raise ValueError("Duplicate selected archive ID")
        selected[external]=row
    if set(selected)!=set(approved_seasons):
        raise ValueError("Missing approved fixture or provider mismatch")
    created=retained=set_scores_imported=0
    conn.execute("BEGIN IMMEDIATE")
    try:
        for external,row in selected.items():
            season_id=_id(approved_seasons[external])
            if row.get("sourceConflicts"):
                raise ValueError("Archive fixture has source conflicts")
            if row.get("status") not in ("scheduled","completed"):
                raise ValueError("Unsupported archive status")
            start=_stamp(row.get("start"))
            observed=_stamp(row.get("checkedAt"))
            if observed>review_time:
                raise ValueError("Future observation")
            if (start+timedelta(hours=7)).date().isoformat()!=document.get("date") or row.get("date")!=document.get("date"):
                raise ValueError("Bangkok date mismatch")
            evidence=row.get("source")
            if not isinstance(evidence,str) or len(evidence)>2048:
                raise ValueError("Evidence required")
            url=urlsplit(evidence)
            if url.scheme!="https" or not url.hostname or url.username or url.password:
                raise ValueError("HTTPS evidence required")
            home=resolve(conn,source_id,"team",_external(row.get("aId")))
            away=resolve(conn,source_id,"team",_external(row.get("bId")))
            if home is None or away is None or home==away:
                raise ValueError("Reviewed distinct team IDs required")
            scope=conn.execute("""SELECT c.gender,c.discipline FROM vb2_seasons s
                JOIN vb2_competitions c ON c.id=s.competition_id WHERE s.id=?""",(season_id,)).fetchone()
            if not scope:
                raise ValueError("Unknown season")
            gender,discipline=scope
            if row.get("gender")!={"M":"men","W":"women"}[gender] or row.get("discipline")!=("teams" if discipline=="indoor" else "beach"):
                raise ValueError("Archive scope mismatch")
            for tid in (home,away):
                t=conn.execute("SELECT gender,discipline FROM vb2_teams WHERE id=?",(tid,)).fetchone()
                if t is None or tuple(t)!=tuple(scope):
                    raise ValueError("Team scope mismatch")
            hs=as_=None
            parts=[]
            if row["status"]=="completed":
                if start>observed:
                    raise ValueError("Result observed before match")
                score=row.get("score")
                if not isinstance(score,list) or len(score)!=2:
                    raise ValueError("Missing set total")
                hs,as_=map(_number,score)
                target=3 if discipline=="indoor" else 2
                if max(hs,as_)!=target or not 0<=min(hs,as_)<target:
                    raise ValueError("Unsupported final score")
                if row.get("winner") not in (None,1 if hs>as_ else 2):
                    raise ValueError("Winner conflict")
                parts=verified_sets(row.get("periodScores"),hs,as_,discipline)
            prior=resolve(conn,source_id,"match",external)
            start_text=_utc(row["start"])
            if prior is not None:
                old=conn.execute("SELECT season_id,home_id,away_id,start_utc,status,home_sets,away_sets FROM vb2_matches WHERE id=?",(prior,)).fetchone()
                if tuple(old[:3])!=(season_id,home,away) or _utc(old[3])!=start_text:
                    raise ValueError("Existing match identity conflict")
                if row["status"]=="completed" and (old[4]!="completed" or tuple(old[5:])!=(hs,as_)):
                    raise ValueError("Existing match result needs refresh or review")
                set_scores_imported+=fill_sets(conn,prior,parts)
                retained+=1
                continue
            # Reject any possible duplicate rather than joining from a name/time alone.
            for other in conn.execute("SELECT start_utc FROM vb2_matches WHERE season_id=? AND ((home_id=? AND away_id=?) OR (home_id=? AND away_id=?))",(season_id,home,away,away,home)):
                if other[0] is None or abs((_stamp(other[0])-start).total_seconds())<=6*3600:
                    raise ValueError("Possible duplicate fixture needs explicit binding")
            mid=conn.execute("INSERT INTO vb2_matches(season_id,home_id,away_id,start_utc,status,home_sets,away_sets) VALUES(?,?,?,?,?,?,?)",(season_id,home,away,start_text,row["status"],hs,as_)).lastrowid
            bind_reviewed_batch(conn,source_id,[dict(entity_type="match",external_id=external,canonical_id=mid,source_url=evidence,observed_at=row["checkedAt"])],
                reviewer=reviewer,review_note="Explicit archive fixture/season review",reviewed_at=reviewed_at)
            set_scores_imported+=fill_sets(conn,mid,parts)
            created+=1
        if dry_run:
            conn.rollback()
        else:
            conn.commit()
        return {"dry_run":dry_run,"selected":len(selected),"created":created,"retained":retained,
                "set_scores_imported":set_scores_imported}
    except Exception:
        conn.rollback()
        raise
