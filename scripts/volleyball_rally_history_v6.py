"""Source-scoped complete point sequences for completed indoor sets."""
from urllib.parse import urlsplit
from volleyball_source_integration_v2 import resolve,_source,_stamp,_id,_text,migrate as migrate_bindings
from volleyball_match_detail_v5 import migrate as migrate_detail
from volleyball_priority_mapping_v6 import mapping
from volleyball_archive_import_v3 import verified_sets
from volleyball_database_center import _rows

DDL="""
CREATE TABLE IF NOT EXISTS vb6_rally_snapshots (
 id INTEGER PRIMARY KEY,
 match_id INTEGER NOT NULL REFERENCES vb2_matches(id),
 source_id INTEGER NOT NULL REFERENCES vb2_sources(id),
 set_no INTEGER NOT NULL CHECK(set_no BETWEEN 1 AND 5),
 observed_at TEXT NOT NULL,
 evidence_url TEXT NOT NULL,
 UNIQUE(match_id,source_id,set_no,observed_at)
);
CREATE TABLE IF NOT EXISTS vb6_rally_points (
 snapshot_id INTEGER NOT NULL REFERENCES vb6_rally_snapshots(id),
 sequence INTEGER NOT NULL CHECK(sequence>0),
 home_points INTEGER NOT NULL CHECK(home_points>=0),
 away_points INTEGER NOT NULL CHECK(away_points>=0),
 PRIMARY KEY(snapshot_id,sequence)
);
"""
def migrate(conn):
    migrate_bindings(conn)
    migrate_detail(conn)
    try:
        conn.executescript("BEGIN;\n"+DDL+"\nCOMMIT;")
    except Exception:
        if conn.in_transaction:conn.rollback()
        raise

def stamp(v):
    return _stamp(v).isoformat(timespec="microseconds")

def validate_points(points,final,set_no):
    if type(set_no) is not int or not 1<=set_no<=5:raise ValueError("Invalid set")
    target=15 if set_no==5 else 25
    if not isinstance(points,list) or not 1<=len(points)<=1998:raise ValueError("Invalid point count")
    if len(final)!=2 or any(type(v) is not int or not 0<=v<=999 for v in final) or max(final)!=max(target,min(final)+2) or abs(final[0]-final[1])<2:
        raise ValueError("Nonregulation final set")
    prev=(0,0);clean=[]
    for i,r in enumerate(points,1):
        no,h,a=r["sequence"],r["home_points"],r["away_points"]
        if type(no) is not int or no!=i or any(type(v) is not int or not 0<=v<=999 for v in (h,a)):
            raise ValueError("Invalid sequence or score")
        if (h-prev[0],a-prev[1]) not in ((1,0),(0,1)):raise ValueError("Missing or inconsistent point")
        if h>final[0] or a>final[1]:raise ValueError("Score exceeds final")
        if max(h,a)>=target and abs(h-a)>=2 and i!=len(points):raise ValueError("Points after set ended")
        clean.append((i,h,a));prev=(h,a)
    if prev!=tuple(final):raise ValueError("Incomplete point history")
    return clean

def fixture(conn,mid,set_no):
    m=conn.execute("""SELECT m.season_id,m.home_id,m.away_id,m.start_utc,m.status,m.home_sets,m.away_sets,c.discipline
        FROM vb2_matches m JOIN vb2_seasons s ON s.id=m.season_id JOIN vb2_competitions c ON c.id=s.competition_id WHERE m.id=?""",(mid,)).fetchone()
    if not m or not m[3] or m[4]!="completed" or m[7]!="indoor":raise ValueError("Completed indoor fixture required")
    h,a=m[5:7]
    if type(h) is not int or type(a) is not int or max(h,a)!=3 or not 0<=min(h,a)<3 or set_no>h+a:raise ValueError("Invalid match result")
    sets=list(conn.execute("SELECT set_no,home_points,away_points FROM vb2_set_scores WHERE match_id=? ORDER BY set_no",(mid,)))
    if [r[0] for r in sets]!=list(range(1,h+a+1)):raise ValueError("Complete canonical set scores required")
    verified_sets([[r[1] for r in sets],[r[2] for r in sets]],h,a,"indoor")
    return m,tuple(sets[set_no-1][1:])

def import_history(conn,registry_key,source_id,external_season_id,external_match_id,*,set_no,points,observed_at,evidence_url,now,complete_confirmed,dry_run=True):
    if conn.in_transaction or type(dry_run) is not bool:raise ValueError("Clean connection required")
    if complete_confirmed is not True:raise ValueError("Complete observed point sequence required")
    if type(set_no) is not int or not 1<=set_no<=5:raise ValueError("Invalid set")
    seen=stamp(observed_at)
    if seen>stamp(now):raise ValueError("Future observation")
    u=urlsplit(_text(evidence_url,2048))
    if u.scheme!="https" or not u.hostname or u.username or u.password:raise ValueError("HTTPS evidence required")
    conn.execute("BEGIN IMMEDIATE")
    try:
        eligible=[r for r in mapping(conn)["rows"] if r["key"]==registry_key and r["state"]=="bound"]
        if len(eligible)!=1 or source_id not in {b["sourceId"] for b in eligible[0]["approved_bindings"]}:raise PermissionError("League/source not approved")
        sid=resolve(conn,source_id,"season",external_season_id)
        if sid not in {s["id"] for s in eligible[0]["seasons"]}:raise ValueError("Season mismatch")
        mid=resolve(conn,source_id,"match",external_match_id)
        m,final=fixture(conn,mid,set_no)
        if m[0]!=sid or stamp(m[3])>seen:raise ValueError("Fixture scope or time mismatch")
        clean=validate_points(points,final,set_no)
        key=(mid,source_id,set_no,seen)
        prior=conn.execute("SELECT id,evidence_url FROM vb6_rally_snapshots WHERE match_id=? AND source_id=? AND set_no=? AND observed_at=?",key).fetchone()
        if prior:
            snap=prior[0]
            old=[tuple(r) for r in conn.execute("SELECT sequence,home_points,away_points FROM vb6_rally_points WHERE snapshot_id=? ORDER BY sequence",(snap,))]
            if old!=clean or prior[1]!=evidence_url:raise ValueError("Conflicting snapshot")
        else:
            snap=conn.execute("INSERT INTO vb6_rally_snapshots(match_id,source_id,set_no,observed_at,evidence_url) VALUES(?,?,?,?,?)",key+(evidence_url,)).lastrowid
            conn.executemany("INSERT INTO vb6_rally_points VALUES(?,?,?,?)",((snap,*r) for r in clean))
        if dry_run:conn.rollback()
        else:conn.commit()
        return {"dry_run":dry_run,"snapshot_id":None if dry_run else snap,"points":len(clean),"created":prior is None}
    except Exception:
        conn.rollback()
        raise

def analyze(clean):
    prev=(0,0);last_leader=0;last_scorer=0;run=0
    ties=changes=0;max_lead=[0,0];max_run=[0,0];lead_counts=[0,0]
    rows=[]
    for n,h,a in clean:
        scorer=1 if h>prev[0] else -1
        run=run+1 if scorer==last_scorer else 1
        last_scorer=scorer
        ix=0 if scorer==1 else 1
        max_run[ix]=max(max_run[ix],run)
        diff=h-a
        leader=(diff>0)-(diff<0)
        if leader==0:ties+=1
        else:
            if last_leader and leader!=last_leader:changes+=1
            last_leader=leader
            ix=0 if leader==1 else 1
            lead_counts[ix]+=1
            max_lead[ix]=max(max_lead[ix],abs(diff))
        rows.append({"sequence":n,"home_points":h,"away_points":a,"difference":diff,"scoring_side":"A" if scorer==1 else "B","leading_side":"A" if leader==1 else "B" if leader==-1 else None})
        prev=(h,a)
    return {"rows":rows,"summary":{"points":len(rows),"ties":ties,"lead_changes":changes,"max_lead_a":max_lead[0],"max_lead_b":max_lead[1],"longest_run_a":max_run[0],"longest_run_b":max_run[1],"rallies_led_a":lead_counts[0],"rallies_led_b":lead_counts[1]},"note":"Ties exclude initial 0:0; lead changes count reversals ignoring ties."}

def history(conn,match_id,source_id,now,*,set_no=1):
    _id(match_id);_source(conn,source_id)
    if type(set_no) is not int or not 1<=set_no<=5:raise ValueError("Invalid set")
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='vb6_rally_snapshots'").fetchone():return None
    snaps=_rows(conn,"SELECT * FROM vb6_rally_snapshots WHERE match_id=? AND source_id=? AND set_no=? AND observed_at<? ORDER BY observed_at DESC",(match_id,source_id,set_no,stamp(now)))
    if not snaps:return None
    m,final=fixture(conn,match_id,set_no)
    sequences=[]
    for s in snaps:
        if s["observed_at"]<stamp(m[3]):continue
        rows=_rows(conn,"SELECT sequence,home_points,away_points FROM vb6_rally_points WHERE snapshot_id=? ORDER BY sequence",(s["id"],))
        sequences.append((s,validate_points(rows,final,set_no)))
    if not sequences:return None
    s,clean=sequences[0]
    if any(other!=clean for _,other in sequences[1:]):raise ValueError("Conflicting point histories require review")
    return {"version":"6.14","snapshot":s,"final_score":list(final),"team_a_id":m[1],"team_b_id":m[2],**analyze(clean)}
