"""Independent read-only tennis freshness watchdog (Python 3.9+).

Run outside GitHub Actions. No token, sports API, data writes or dispatch.
Exit 0: fresh; 2: stale or invalid evidence; 3: endpoint unavailable.
Optional JSONL log is local to the machine executing this script.
"""
import argparse
import gzip
import io
import zlib
import datetime as dt
import json
from pathlib import Path
import sys
import urllib.request
import urllib.error

ORIGIN = "https://rallybook-wta-th.primebead25.chatgpt.site"
UTC = dt.timezone.utc
# Thailand uses UTC+07:00 without DST; avoids a tzdata dependency on Windows.
BANGKOK = dt.timezone(dt.timedelta(hours=7), "Asia/Bangkok")
LIMIT = dt.timedelta(minutes=60)
MAX_BYTES = 4 * 1024 * 1024
MAX_SNAPSHOT_BYTES = 32 * 1024 * 1024

def timestamp(value):
    if not isinstance(value, str):
        return None
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed if parsed.tzinfo is not None else None
    except (ValueError, OverflowError):
        return None

def audit(index, now):
    today = now.astimezone(BANGKOK).date().isoformat()
    index = index if isinstance(index, dict) else {}
    observed = timestamp(index.get("lastSuccessAt"))
    dates = index.get("dates")
    row = dates.get(today) if isinstance(dates, dict) else None
    row = row if isinstance(row, dict) else {}
    count, priced = row.get("matches"), row.get("priced")
    valid_count = type(count) is int and count > 0
    valid_priced = valid_count and type(priced) is int and 0 <= priced <= count
    issues = []
    if observed is None or observed > now:
        issues.append("invalid_source_timestamp")
    else:
        if observed.astimezone(BANGKOK).date().isoformat() != today or index.get("verifiedThrough") != today:
            issues.append("current_bangkok_day_not_verified")
        if now - observed > LIMIT:
            issues.append("source_older_than_60_minutes")
    if not valid_count:
        issues.append("no_verified_today_fixtures")
    return {"checkedAt": now.isoformat(), "site": ORIGIN, "date": today,
            "status": "attention" if issues else "fresh", "problems": issues,
            "sourceUpdatedAt": index.get("lastSuccessAt") if observed else None,
            "ageMinutes": round((now-observed).total_seconds()/60, 2) if observed and observed <= now else None,
            "fixtureCount": count if valid_count else None,
            "pricedCount": priced if valid_priced else None,
            "coveragePct": round(100*priced/count, 2) if valid_priced else None}

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def fetch_bytes(path, limit=MAX_BYTES):
    url = ORIGIN + "/api/data/" + path + "?external_verify=" + str(int(dt.datetime.now(UTC).timestamp()))
    request = urllib.request.Request(url, headers={"Accept": "application/json", "Cache-Control": "no-cache"})
    opener = urllib.request.build_opener(NoRedirect())
    with opener.open(request, timeout=25) as response:
        raw = response.read(limit+1)
        if len(raw)>limit:
            raise ValueError("public asset exceeded size limit")
        return raw

def collect():
    return json.loads(fetch_bytes("daily/index.json"))

def decode_snapshot(raw):
    with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:
        decoded = stream.read(MAX_SNAPSHOT_BYTES+1)
    if len(decoded)>MAX_SNAPSHOT_BYTES:
        raise ValueError("expanded snapshot exceeded size limit")
    return json.loads(decoded)

def snapshot_issues(index, snapshot, today):
    if not isinstance(snapshot,dict) or snapshot.get("date")!=today:
        return ["snapshot_date_mismatch"]
    rows=snapshot.get("matches")
    events=snapshot.get("events")
    players=snapshot.get("players")
    if not isinstance(rows,list) or not isinstance(events,dict) or not isinstance(players,dict):
        return ["snapshot_schema_invalid"]
    issues=[]
    expected=index.get("dates",{}).get(today,{})
    if len(rows)!=expected.get("matches"):
        issues.append("snapshot_match_count_mismatch")
    if any(not isinstance(r,list) or len(r)<9 or not isinstance(r[0],str) or not r[0]
           or not isinstance(r[2],str) or r[2] not in events
           or not isinstance(r[3],str) or r[3] not in players
           or not isinstance(r[4],str) or r[4] not in players for r in rows):
        issues.append("snapshot_row_reference_invalid")
    else:
        if len({r[2] for r in rows})!=expected.get("tournaments"):
            issues.append("snapshot_tournament_count_mismatch")
    return issues

def verify_snapshot(index, report, load=fetch_bytes, load_index=collect, clock=lambda:dt.datetime.now(UTC)):
    if report["status"]!="fresh":
        report["snapshotStatus"]="not_checked"
        return report
    today=report["date"]
    for attempt in range(2):
        try:
            snapshot=decode_snapshot(load("daily/dates/"+today+".json.gz"))
            issues=snapshot_issues(index,snapshot,today)
            latest=load_index()
        except (OSError,EOFError,ValueError,UnicodeError,zlib.error) as exc:
            report.update(status="attention",snapshotStatus="unavailable",snapshotError=type(exc).__name__)
            report["problems"].append("daily_snapshot_unreachable_or_invalid")
            if isinstance(exc,urllib.error.HTTPError):
                report["snapshotHttpStatus"]=exc.code
            return report
        if not isinstance(latest,dict) or not isinstance(latest.get('dates'),dict):
            report.update(status="attention",snapshotStatus="unverified")
            report["problems"].append("snapshot_index_recheck_invalid")
            return report
        # Do not compare a snapshot against an index from another publication.
        if (latest.get("lastSuccessAt"),latest.get("updatedAt"),latest.get("dates",{}).get(today)) != (index.get("lastSuccessAt"),index.get("updatedAt"),index.get("dates",{}).get(today)):
            if attempt==0:
                index=latest
                report=audit(index,clock())
                if report["status"]!="fresh" or report["date"]!=today:
                    report["snapshotStatus"]="not_checked"
                    return report
                continue
            report.update(status="attention",snapshotStatus="unverified")
            report["problems"].append("publication_changed_during_snapshot_check")
            return report
        report["snapshotStatus"]="verified" if not issues else "attention"
        report["snapshotMatches"]=len(snapshot["matches"]) if isinstance(snapshot,dict) and isinstance(snapshot.get("matches"),list) else None
        report["problems"].extend(issues)
        if issues:report["status"]="attention"
        return report
    return report

def self_test():
    now = dt.datetime.fromisoformat("2026-12-15T09:00:00+07:00")
    idx = {"lastSuccessAt":"2026-12-15T08:00:00+07:00","verifiedThrough":"2026-12-15",
           "dates":{"2026-12-15":{"matches":340,"priced":285}}}
    assert audit(idx,now)["status"] == "fresh"
    assert audit(idx,now)["coveragePct"] == 83.82
    assert audit(idx,now+dt.timedelta(seconds=1))["status"] == "attention"
    assert audit(dict(idx,lastSuccessAt="2026-12-15T09:01:00+07:00"),now)["status"] == "attention"
    assert audit(dict(idx,lastSuccessAt="2026-12-15T08:00:00"),now)["status"] == "attention"
    assert audit(dict(idx,lastSuccessAt=None,updatedAt=idx["lastSuccessAt"]),now)["status"] == "attention"
    assert audit(dict(idx,verifiedThrough="2026-12-14"),now)["status"] == "attention"
    assert audit(dict(idx,dates={"2026-12-15":{"matches":True,"priced":1}}),now)["status"] == "attention"
    assert audit(dict(idx,dates={"2026-12-15":{"matches":5,"priced":6}}),now)["coveragePct"] is None
    assert audit(None,now)["status"] == "attention"
    midnight=dt.datetime.fromisoformat("2026-12-16T00:05:00+07:00")
    assert "current_bangkok_day_not_verified" in audit(dict(idx,lastSuccessAt="2026-12-15T23:55:00+07:00"),midnight)["problems"]
    sample_index={"dates":{"2026-12-15":{"matches":1,"tournaments":1}}}
    sample={"date":"2026-12-15","matches":[["te-1","12:00","e","a","b","scheduled",None,None,[2,2]]],"events":{"e":{}},"players":{"a":{},"b":{}}}
    packed=gzip.compress(json.dumps(sample).encode())
    assert decode_snapshot(packed)==sample
    assert snapshot_issues(sample_index,sample,"2026-12-15")==[]
    assert "snapshot_date_mismatch" in snapshot_issues(sample_index,dict(sample,date="2026-12-14"),"2026-12-15")
    assert "snapshot_match_count_mismatch" in snapshot_issues(sample_index,dict(sample,matches=[]),"2026-12-15")
    assert "snapshot_row_reference_invalid" in snapshot_issues(sample_index,dict(sample,players={}),"2026-12-15")
    assert "snapshot_tournament_count_mismatch" in snapshot_issues({"dates":{"2026-12-15":{"matches":1,"tournaments":2}}},sample,"2026-12-15")
    fresh_sample=dict(idx,dates=sample_index["dates"])
    result=verify_snapshot(fresh_sample,audit(fresh_sample,now),lambda _:packed,lambda:fresh_sample)
    assert result["snapshotStatus"]=="verified" and result["snapshotMatches"]==1
    result=verify_snapshot(fresh_sample,audit(fresh_sample,now),lambda _:b"bad gzip",lambda:fresh_sample)
    assert result["snapshotStatus"]=="unavailable" and result["status"]=="attention"
    newer=dict(fresh_sample,lastSuccessAt="2026-12-15T08:15:00+07:00")
    result=verify_snapshot(fresh_sample,audit(fresh_sample,now),lambda _:packed,lambda:newer,lambda:now)
    assert result["snapshotStatus"]=="verified" and result["sourceUpdatedAt"]==newer["lastSuccessAt"]
    result=verify_snapshot(fresh_sample,audit(fresh_sample,now),lambda _:packed,lambda:{"dates":None})
    assert result["snapshotStatus"]=="unverified"
    changing=iter([newer,dict(newer,lastSuccessAt="2026-12-15T08:30:00+07:00")])
    result=verify_snapshot(fresh_sample,audit(fresh_sample,now),lambda _:packed,lambda:next(changing),lambda:now)
    assert "publication_changed_during_snapshot_check" in result["problems"]
    print("PASS: external watchdog time boundary, Bangkok rollover, coverage, compressed Daily snapshot integrity and publication race")
    return 0

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test",action="store_true")
    parser.add_argument("--log",type=Path,help="Append JSON result to a local file")
    parser.add_argument("--verify-snapshot",action="store_true",help="Also verify the actual compressed daily match file")
    args=parser.parse_args()
    if args.self_test:
        return self_test()
    try:
        index=collect()
        report=audit(index,dt.datetime.now(UTC))
        if args.verify_snapshot:
            report=verify_snapshot(index,report)
        code=0 if report["status"]=="fresh" else 2
    except (OSError,ValueError,UnicodeError,urllib.error.URLError) as exc:
        report={"checkedAt":dt.datetime.now(UTC).isoformat(),"site":ORIGIN,
                "status":"unavailable","problems":["public_index_unreachable_or_invalid"],
                "error":type(exc).__name__}
        if isinstance(exc,urllib.error.HTTPError):
            report["httpStatus"]=exc.code
        code=3
    line=json.dumps(report,ensure_ascii=False)
    print(line)
    if args.log:
        try:
            with args.log.open("a",encoding="utf-8") as handle:
                handle.write(line+"\n")
        except OSError as exc:
            print("Local log unavailable: "+type(exc).__name__,file=sys.stderr)
            return 3
    return code

if __name__=="__main__":
    sys.exit(main())
