"""Read-only comparison with an independently reviewed full-season schedule.

The supplied manifest is an administrator-attested denominator, not a source
permission grant or a claim that Rallybook has independently audited its truth.
No network calls, fixture edits, automatic mappings, or inferred schedule totals.
"""
import argparse
import json
import sqlite3
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path
from urllib.parse import urlsplit
from volleyball_canonical_binding_audit_v635 import audit
from volleyball_hourly_health_v654 import scopes
from volleyball_source_integration_v2 import _stamp,_id,_text,_source

STATUSES={"scheduled","live","completed","postponed","cancelled","unknown"}

def https(value):
    u=urlsplit(_text(value,2048))
    if u.scheme!="https" or not u.hostname or u.username or u.password:
        raise ValueError("HTTPS evidence required")
    return value

def ratio(n,total):
    return round(100*n/total,2) if total else None

def compare(conn,manifest,now):
    clock=_stamp(now)
    if not isinstance(manifest,dict) or manifest.get("schema")!=1:
        raise ValueError("Versioned schedule manifest required")
    key=_text(manifest["league_key"],100)
    sid,src=map(_id,(manifest["season_id"],manifest["source_id"]))
    competition=_text(manifest["competition_external_id"],250)
    season=_text(manifest["season_external_id"],250)
    _source(conn,src)
    base=audit(conn)
    if base["state"]!="audited":raise ValueError("Canonical schema unavailable")
    eligible,links,bindings=scopes(conn,clock,base)
    league=eligible.get((key,sid,src))
    if not league or league["state"]=="configured_binding_invalid":
        raise PermissionError("Reviewed competition and season required")
    if bindings.get((src,"competition",competition))!=league["canonicalId"] or bindings.get((src,"season",season))!=sid:
        raise PermissionError("Exact reviewed competition and season IDs required")
    att=manifest["review"]
    if not isinstance(att,dict) or att.get("complete_full_season") is not True:
        raise ValueError("Independent full-season schedule review required")
    _text(att["reviewer"],120)
    _text(att["review_note"],2000)
    https(att["official_schedule_url"])
    seen,reviewed=_stamp(att["observed_at"]),_stamp(att["reviewed_at"])
    if not seen<=reviewed<=clock:raise ValueError("Invalid review chronology")
    start,end=_stamp(manifest["season_start"]),_stamp(manifest["season_end"])
    if start>=end:raise ValueError("Invalid season bounds")
    fixtures=manifest["fixtures"]
    if not isinstance(fixtures,list) or not 1<=len(fixtures)<=20000:
        raise ValueError("Supply 1–20000 complete official fixtures")
    declared=manifest["official_fixture_total"]
    if type(declared) is not int or declared!=len(fixtures):
        raise ValueError("Declared total does not reconcile with schedule rows")
    stored={r[0]:tuple(r[1:]) for r in conn.execute(
        "SELECT id,home_id,away_id,start_utc,status FROM vb2_matches WHERE season_id=?",(sid,))}
    result=[];external=set();mapped=set();matched=set()
    for f in fixtures:
        ext=_text(f["external_id"],250)
        h,a=(_text(f[k],250) for k in ("home_external_id","away_external_id"))
        kickoff=_stamp(f["start_utc"])
        status=f["status"]
        https(f["evidence_url"])
        if ext in external or h==a or not start<=kickoff<end or status not in STATUSES:
            raise ValueError("Duplicate or invalid official fixture")
        external.add(ext)
        mid=bindings.get((src,"match",ext))
        home=bindings.get((src,"team",h));away=bindings.get((src,"team",a))
        if mid is not None:
            if mid in mapped:raise ValueError("Official IDs resolve to duplicate canonical fixture")
            mapped.add(mid)
        if mid is None:
            state="unresolved_match_binding"
        elif mid not in stored:
            state="wrong_canonical_season"
        elif home is None or away is None:
            state="unresolved_team_binding"
        elif home==away or stored[mid][:2]!=(home,away):
            state="team_orientation_conflict"
        else:
            try: local_start=_stamp(stored[mid][2])
            except (ValueError,TypeError,AttributeError,OverflowError):local_start=None
            if local_start!=kickoff:
                state="kickoff_conflict_or_missing"
            else:
                state="matched"
                matched.add(mid)
        result.append({"externalId":ext,"canonicalId":mid,"startUtc":kickoff.isoformat(),
            "officialStatus":status,"storedStatus":stored[mid][3] if mid in stored else None,
            "state":state,"statusAgrees":stored[mid][3]==status if state=="matched" else None})
    counts=Counter(r["state"] for r in result)
    status_agrees=sum(r["statusAgrees"] is True for r in result)
    # Keep cancellations and postponements in the declared schedule denominator.
    # They are fixtures, not completed results. Do not silently change that basis.
    return {"version":"6.62","state":"reviewed_manifest_compared","leagueKey":key,
        "seasonId":sid,"sourceId":src,"asOf":clock.isoformat(),"officialScheduleObservedAt":seen.isoformat(),
        "officialScheduleUrl":att["official_schedule_url"],"denominatorBasis":"operator_attested_full_season_fixture_list_including_cancelled_and_postponed",
        "officialFixtureTotal":declared,"storedFixtures":len(stored),"matchedFixtures":len(matched),
        "fixtureCoveragePct":ratio(len(matched),declared),"additionalMatchesTo90":max(0,(9*declared+9)//10-len(matched)),
        "targetMet":10*len(matched)>=9*declared,"matchedStatusAgrees":status_agrees,
        "statusCoveragePct":ratio(status_agrees,declared),"states":dict(counts),
        "unmatchedStoredCanonicalIds":sorted(set(stored)-matched),"rows":result,
        "note":"Coverage is relative to the supplied independently reviewed manifest only; it is not worldwide coverage or proof of every statistical column. Unresolved binding does not prove a fixture is absent. No writes."}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db",type=Path,required=True)
    p.add_argument("--manifest",type=Path,required=True)
    p.add_argument("--now",default=datetime.now(timezone.utc).isoformat())
    a=p.parse_args()
    if not a.db.is_file() or not a.manifest.is_file():p.error("Existing DB and reviewed manifest required")
    if a.manifest.stat().st_size>32*1024*1024:p.error("Manifest too large")
    manifest=json.loads(a.manifest.read_text(encoding="utf-8"))
    conn=sqlite3.connect(a.db.resolve().as_uri()+"?mode=ro",uri=True)
    try:
        conn.execute("PRAGMA query_only=ON")
        conn.execute("BEGIN")
        print(json.dumps(compare(conn,manifest,a.now),ensure_ascii=False,indent=2))
    finally:conn.close()
if __name__=="__main__":main()
