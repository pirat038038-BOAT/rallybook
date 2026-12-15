"""External tennis recovery launcher, Python 3.9+ and authenticated GitHub CLI.

Read-only by default. Run with --dispatch from an independent scheduler every
15 minutes. The host must be awake and online. No sports API calls or secrets
in this script; the existing monitor retains its own provider cooldown.
"""
import argparse
import datetime as dt
import json
from pathlib import Path
import runpy
import subprocess

WATCH = runpy.run_path(str(Path(__file__).with_name("tennis-external-watchdog.py")))
REPO = "pirat038038-BOAT/rallybook"
WORKFLOW = "tennis-hourly-public-monitor.yml"
HOURLY_WORKFLOW = "hourly-tennis-data.yml"
COOLDOWN = dt.timedelta(minutes=30)
UTC = dt.timezone.utc

def decision(index, runs, now):
    observed = WATCH["timestamp"](index.get("lastSuccessAt")) if isinstance(index, dict) else None
    if observed is None or observed > now:
        return "skip", "public_timestamp_unverified"
    audit = WATCH["audit"](index, now)
    if not any(p in audit["problems"] for p in
               ("source_older_than_60_minutes", "current_bangkok_day_not_verified")):
        return "skip", "no_verified_staleness"
    if not isinstance(runs, list):
        return "skip", "monitor_history_unverified"
    for run in runs:
        if not isinstance(run, dict):
            return "skip", "monitor_history_unverified"
        created = WATCH["timestamp"](run.get("created_at"))
        if created is None or created > now or not isinstance(run.get("status"), str):
            return "skip", "monitor_history_unverified"
        if run["status"] != "completed":
            return "skip", "monitor_already_active"
        if run.get("event") == "workflow_dispatch":
            # Completion, not creation, bounds repeat manual monitor dispatches.
            finished = WATCH["timestamp"](run.get("updated_at"))
            if finished is None or not created <= finished <= now:
                return "skip", "monitor_history_unverified"
            if now-finished < COOLDOWN:
                return "skip", "manual_monitor_cooldown"
    if len(runs) >= 100 and all(now-WATCH["timestamp"](r["created_at"]) < COOLDOWN for r in runs):
        return "skip", "monitor_history_incomplete"
    return "dispatch", "verified_stale_public_source"

def hourly_guard(runs, now):
    """Do not add monitor work while an hourly refresh is already active."""
    if not isinstance(runs, list):
        return "skip", "hourly_history_unverified"
    for run in runs:
        if not isinstance(run, dict):
            return "skip", "hourly_history_unverified"
        created = WATCH["timestamp"](run.get("created_at"))
        if created is None or created > now or not isinstance(run.get("status"), str):
            return "skip", "hourly_history_unverified"
        if run["status"] != "completed":
            return "skip", "hourly_refresh_already_active"
    if len(runs) >= 100 and all(now-WATCH["timestamp"](r["created_at"]) < COOLDOWN for r in runs):
        return "skip", "hourly_history_incomplete"
    return "dispatch", "no_active_hourly_refresh"

def read_runs(workflow):
    payload = json.loads(gh("api",f"repos/{REPO}/actions/workflows/{workflow}/runs?branch=main&per_page=100"))
    return payload.get("workflow_runs") if isinstance(payload, dict) else None

def gh(*args):
    return subprocess.run(["gh", *args], check=True, capture_output=True,
                          text=True, timeout=45).stdout

def self_test():
    now = dt.datetime.fromisoformat("2026-12-15T12:00:00+07:00")
    idx = {"lastSuccessAt":"2026-12-15T10:30:00+07:00","verifiedThrough":"2026-12-15",
           "dates":{"2026-12-15":{"matches":340,"priced":292}}}
    assert decision(idx, [], now)[0] == "dispatch"
    assert decision(dict(idx,lastSuccessAt="2026-12-15T11:00:00+07:00"),[],now)[0] == "skip"
    assert decision(dict(idx,lastSuccessAt="2026-12-15T13:00:00+07:00"),[],now)[0] == "skip"
    assert decision(None,[],now)[0] == "skip"
    assert decision(idx,None,now)[0] == "skip"
    r={"created_at":"2026-12-15T11:45:00+07:00","updated_at":"2026-12-15T11:46:00+07:00","status":"completed","event":"workflow_dispatch"}
    assert decision(idx,[r],now)[1] == "manual_monitor_cooldown"
    assert decision(idx,[dict(r,status="queued")],now)[1] == "monitor_already_active"
    assert decision(idx,[dict(r,created_at="2026-12-15T11:25:00+07:00",updated_at="2026-12-15T11:30:00+07:00")],now)[0] == "dispatch"
    assert decision(idx,[dict(r,created_at="invalid")],now)[0] == "skip"
    assert decision(idx,[dict(r,event="push")],now)[0] == "dispatch"
    assert decision(idx,[dict(r,created_at="2026-12-15T10:45:00+07:00")],now)[1] == "manual_monitor_cooldown"
    assert decision(idx,[dict(r,updated_at=None)],now)[1] == "monitor_history_unverified"
    assert decision(idx,[dict(r,updated_at="2026-12-15T13:00:00+07:00")],now)[1] == "monitor_history_unverified"
    assert hourly_guard([],now)[0] == "dispatch"
    assert hourly_guard([r],now)[0] == "dispatch"
    for status in ("queued","pending","in_progress","waiting"):
        assert hourly_guard([dict(r,status=status)],now)[1] == "hourly_refresh_already_active"
    assert hourly_guard(None,now)[1] == "hourly_history_unverified"
    assert hourly_guard([dict(r,created_at="invalid")],now)[1] == "hourly_history_unverified"
    assert hourly_guard([r]*100,now)[1] == "hourly_history_incomplete"
    print("PASS external recovery: completion cooldown, active monitor/hourly jobs, invalid history and dry-run policy")

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test",action="store_true")
    parser.add_argument("--dispatch",action="store_true",help="Explicitly authorize dispatch to the main monitor")
    args=parser.parse_args()
    if args.self_test:
        self_test()
        return 0
    try:
        index=WATCH["collect"]()
        now=dt.datetime.now(UTC)
        # No GitHub authentication needed for ordinary read-only monitoring.
        audit=WATCH["audit"](index,now)
        if not args.dispatch:
            print(json.dumps({"mode":"read_only","audit":audit}))
            return 0 if audit["status"]=="fresh" else 2
        action,reason=decision(index,[],now)
        if action=="dispatch":
            action,reason=decision(index,read_runs(WORKFLOW),dt.datetime.now(UTC))
            if action=="dispatch":
                action,reason=hourly_guard(read_runs(HOURLY_WORKFLOW),dt.datetime.now(UTC))
            if action=="dispatch":
                # Reconfirm the public source and both run histories before
                # dispatch. The remote monitor retains its own safety gate.
                index=WATCH["collect"]()
                action,reason=decision(index,read_runs(WORKFLOW),dt.datetime.now(UTC))
                if action=="dispatch":
                    action,reason=hourly_guard(read_runs(HOURLY_WORKFLOW),dt.datetime.now(UTC))
                if action=="dispatch":
                    gh("workflow","run",WORKFLOW,"--repo",REPO,"--ref","main")
                    reason="verified_stale_public_source"
        print(json.dumps({"action":action,"reason":reason,"monitorDispatchAccepted":action=="dispatch",
                          "publicationVerified":False}))
        return 0
    except (OSError,ValueError,subprocess.SubprocessError) as exc:
        print(json.dumps({"action":"skip","reason":"external_check_or_dispatch_failed","error":type(exc).__name__}))
        return 3

if __name__=="__main__":
    raise SystemExit(main())
