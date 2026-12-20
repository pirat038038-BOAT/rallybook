"""Read-only hourly tennis schedule decision; no network or provider calls."""
import argparse
import datetime as dt
import json
import os
from pathlib import Path
from zoneinfo import ZoneInfo

UTC=dt.timezone.utc
BANGKOK=ZoneInfo("Asia/Bangkok")
# With 20-minute trigger spacing, 40 minutes leaves a nominal 60-minute maximum.
# Queue and collection delays remain outside this bound.
FRESH_MINUTES=40

def stamp(value):
    if not isinstance(value,str):
        raise ValueError("missing timestamp")
    result=dt.datetime.fromisoformat(value.replace("Z","+00:00"))
    if result.tzinfo is None:
        raise ValueError("timezone required")
    return result

def decide(index,attempt,receipt,now):
    """Fail open for missing, stale, mismatched or unverified evidence."""
    today=now.astimezone(BANGKOK).date().isoformat()
    try:
        source=index["lastSuccessAt"]
        observed=stamp(source)
        activated=stamp(receipt["activatedAt"])
        if not observed<=activated<=now:
            return True,"invalid_timestamp_order"
        if observed.astimezone(BANGKOK).date().isoformat()!=today or index.get("verifiedThrough")!=today:
            return True,"current_bangkok_day_not_verified"
        if (attempt.get("startedAt")!=source or attempt.get("status")!="updated"
            or type(attempt.get("freshMatches")) is not int or attempt["freshMatches"]<=0):
            return True,"source_attempt_not_verified"
        if not observed<=stamp(attempt.get("finishedAt"))<=activated:
            return True,"invalid_timestamp_order"
        if (receipt.get("sourceUpdatedAt")!=source or receipt.get("verifiedThrough")!=today
            or receipt.get("currentDayPublicationVerified") is not True):
            return True,"publication_not_verified"
        if now-observed>=dt.timedelta(minutes=FRESH_MINUTES):
            return True,"source_age_due"
        return False,"recent_verified_publication"
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError):
        return True,"missing_or_invalid_evidence"

def saved_for_publication(index,attempt,report,now):
    """Require the same source evidence as the publication-only workflow."""
    try:
        today=now.astimezone(BANGKOK).date().isoformat()
        source=index["lastSuccessAt"]
        observed=stamp(source)
        finished=stamp(attempt.get("finishedAt"))
        reconciled=stamp(report.get("finishedAt"))
        count=report.get("freshMatches")
        pages=report.get("sourcePages")
        return (observed<=reconciled<=finished<=now
                and dt.timedelta(0)<=now-observed<dt.timedelta(minutes=FRESH_MINUTES)
                and observed.astimezone(BANGKOK).date().isoformat()==today
                and index.get("verifiedThrough")==today
                and attempt.get("startedAt")==source and attempt.get("status")=="updated"
                and report.get("startedAt")==source and type(count) is int and count>0
                and type(attempt.get("freshMatches")) is int and attempt["freshMatches"]==count
                and isinstance(report.get("sourceFailures"),list)
                and type(attempt.get("sourceFailures")) is int
                and attempt["sourceFailures"]==len(report["sourceFailures"])
                and isinstance(pages,list) and any(isinstance(p,dict) and p.get("sourceDate")==today
                    and not p.get("error") and type(p.get("matches")) is int and p["matches"]>0 for p in pages))
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError):
        return False

def plan(index,attempt,receipt,report,now):
    due,reason=decide(index,attempt,receipt,now)
    if not due:
        # A fresh receipt alone does not establish that the saved source and
        # its reconciliation still agree. Never suppress refresh on that basis.
        if not saved_for_publication(index,attempt,report,now):
            return True,"recent_publication_source_evidence_invalid","hourly"
        return False,reason,"hourly"
    # A current saved snapshot with a failed or mismatched publication can
    # be republished without calling all five sports providers again.
    if reason in ("publication_not_verified","missing_or_invalid_evidence","invalid_timestamp_order") and saved_for_publication(index,attempt,report,now):
        return True,"verified_saved_snapshot_publication_retry","publish_only"
    return True,reason,"hourly"

OTHER_SPORTS=("football","basketball","volleyball","badminton")

def board_freshness(board,now,day_offset=0):
    """Check cadence, not worldwide completeness. Partial sources are visible,
    and zero matches are allowed only with a dated successful source receipt."""
    today=now.astimezone(BANGKOK).date().isoformat()
    target=(now.astimezone(BANGKOK).date()+dt.timedelta(days=day_offset)).isoformat()
    result={}
    sports=board.get("sports",{}) if isinstance(board,dict) else {}
    for sport in OTHER_SPORTS:
        try:
            meta=sports[sport]
            entry=meta["dates"][target]
            observed=stamp(entry["checkedAt"])
            count=entry["matches"]
            if not observed<=now or observed.astimezone(BANGKOK).date().isoformat()!=today:
                result[sport]="invalid_or_wrong_day_timestamp"
            elif now-observed>=dt.timedelta(minutes=FRESH_MINUTES):
                result[sport]="source_age_due"
            elif type(count) is not int or count<0:
                result[sport]="invalid_match_count"
            elif entry.get("connectionStatus") not in ("ok","partial"):
                result[sport]="connection_unverified"
            elif not any(isinstance(x,dict) and x.get("date")==target and x.get("status")=="ok"
                         for x in meta.get("sources",[])):
                result[sport]="no_dated_successful_source"
            else:
                result[sport]="recent_check_partial" if entry["connectionStatus"]=="partial" else "recent_check"
        except (ValueError,TypeError,KeyError,AttributeError,OverflowError):
            result[sport]="missing_or_invalid_evidence"
    return result

def five_sport_plan(event,requested_scope,index,attempt,receipt,report,board,now):
    # A failed scheduled public watchdog is a backup opportunity, not a forced refresh.
    event="schedule" if event=="workflow_run" else event
    due,reason,scope=trigger_plan(event,requested_scope,index,attempt,receipt,report,now)
    states=board_freshness(board,now)
    needs=[sport for sport,state in states.items() if state not in ("recent_check","recent_check_partial")]
    # Explicit manual publish_only remains explicit. Never silently convert it
    # to provider collection. Scheduled/push reuse must cover all five boards.
    if event in ("schedule","push") and needs and (not due or scope=="publish_only"):
        return True,"four_sport_cadence_due:"+",".join(needs),"hourly",states
    return due,reason,scope,states

def trigger_plan(event,requested_scope,index,attempt,receipt,report,now):
    if event=="schedule":
        return plan(index,attempt,receipt,report,now)
    if event=="push":
        # Code pushes still need publication. Reuse strictly verified fresh
        # source evidence instead of collecting all five sports again.
        # Do not mark source timestamps as newly observed.
        if saved_for_publication(index,attempt,report,now):
            return True,"code_push_verified_snapshot_reuse","publish_only"
        return True,"code_push_source_refresh_required","hourly"
    return True,"manual_or_code_trigger",requested_scope

def archive_only_plan(event, requested_scope, board, health, now):
    """The retired tennis clock can no longer trigger other sport requests."""
    states=board_freshness(board,now)
    states.update({sport+"_tomorrow":state for sport,state in board_freshness(board,now,1).items()})
    if event=="workflow_dispatch":
        return True,"explicit_manual_scope",requested_scope,states
    try:
        recorded=stamp(health["checkedAt"])
        if (health.get("mode")=="independent_hourly_recovery"
            and health.get("tennis",{}).get("state")=="retired_archive_only"
            and recorded.astimezone(BANGKOK).date()==now.astimezone(BANGKOK).date()
            and dt.timedelta(0)<=now-recorded<dt.timedelta(minutes=50)):
            return False,"recent_independent_four_sport_attempt","hourly",states
    except (KeyError,AttributeError,ValueError,TypeError,OverflowError):
        pass
    return True,"independent_four_sport_attempt_due","hourly",states


def self_test():
    import copy
    now=dt.datetime.fromisoformat("2026-12-15T08:45:00+07:00")
    receipt={"checkedAt":now.isoformat(),"mode":"independent_hourly_recovery","tennis":{"state":"retired_archive_only"}}
    midnight=dt.datetime.fromisoformat("2027-01-01T00:01:00+07:00")
    prior=dict(receipt,checkedAt="2026-12-31T23:57:00+07:00")
    assert archive_only_plan("schedule","hourly",{},prior,midnight)[0]
    next_board={"sports":{"football":{"dates":{"2027-01-02":{"matches":1,"checkedAt":midnight.isoformat(),
                "connectionStatus":"ok"}},"sources":[{"date":"2027-01-02","status":"ok"}]}}}
    both=archive_only_plan("schedule","hourly",next_board,prior,midnight)[3]
    assert both['football_tomorrow']=='recent_check' and both['football']=='missing_or_invalid_evidence'
    assert not archive_only_plan("schedule","hourly",{},receipt,now+dt.timedelta(minutes=49))[0]
    assert archive_only_plan("schedule","hourly",{},receipt,now+dt.timedelta(minutes=50))[0]
    assert archive_only_plan("workflow_run","hourly",{},receipt,now-dt.timedelta(seconds=1))[0]
    assert archive_only_plan("workflow_dispatch","publish_only",{},receipt,now)[2]=="publish_only"

    source="2026-12-15T08:15:00+07:00"
    i={"lastSuccessAt":source,"verifiedThrough":"2026-12-15"}
    a={"startedAt":source,"finishedAt":"2026-12-15T08:16:00+07:00","status":"updated","freshMatches":100,"sourceFailures":0}
    r={"sourceUpdatedAt":source,"verifiedThrough":"2026-12-15","activatedAt":"2026-12-15T01:25:00Z","currentDayPublicationVerified":True}
    assert decide(i,a,r,now)==(False,"recent_verified_publication")
    assert decide(i,a,r,now+dt.timedelta(minutes=10))==(True,"source_age_due")
    assert decide(i,a,r,now+dt.timedelta(minutes=10,seconds=-1))[0] is False
    assert decide(i,a,r,now-dt.timedelta(minutes=21))[0] is True
    for pos,key,value in [
        (0,"verifiedThrough","2026-12-14"),(0,"lastSuccessAt","2026-12-15T08:15:00"),
        (0,"lastSuccessAt",None),(1,"status","failed"),(1,"startedAt","other"),
        (1,"finishedAt",None),(1,"finishedAt","2026-12-15T08:14:59+07:00"),
        (1,"finishedAt","2026-12-15T08:26:00+07:00"),(1,"finishedAt","2026-12-15T08:16:00"),
        (1,"freshMatches",0),(1,"freshMatches",True),(1,"freshMatches","100"),
        (2,"currentDayPublicationVerified",False),(2,"currentDayPublicationVerified","true"),
        (2,"sourceUpdatedAt","other"),(2,"verifiedThrough","2026-12-14"),
        (2,"activatedAt","2026-12-15T01:00:00Z"),(2,"activatedAt","2026-12-15T02:00:00Z"),
    ]:
        items=copy.deepcopy([i,a,r])
        items[pos][key]=value
        assert decide(*items,now)[0] is True,(pos,key,value)
    for pos in range(3):
        items=[i,a,r]
        items[pos]=None
        assert decide(*items,now)[0] is True
    # At Bangkok midnight even a recent previous-day publication is not current-day evidence.
    prev="2026-12-14T23:55:00+07:00"
    midnight=dt.datetime.fromisoformat("2026-12-15T00:05:00+07:00")
    assert decide({"lastSuccessAt":prev,"verifiedThrough":"2026-12-14"},
                  {"startedAt":prev,"status":"updated","freshMatches":1},
                  {"sourceUpdatedAt":prev,"verifiedThrough":"2026-12-14","activatedAt":"2026-12-14T17:00:00Z","currentDayPublicationVerified":True},
                  midnight)==(True,"current_bangkok_day_not_verified")
    report={"startedAt":source,"finishedAt":"2026-12-15T08:15:30+07:00","freshMatches":100,"sourceFailures":[],"sourcePages":[{"sourceDate":"2026-12-15","matches":100}]}
    assert plan(i,a,r,report,now)==(False,"recent_verified_publication","hourly")
    assert plan(i,a,None,report,now)==(True,"verified_saved_snapshot_publication_retry","publish_only")
    assert plan(i,a,dict(r,currentDayPublicationVerified=False),report,now)[2]=="publish_only"
    assert plan(i,a,dict(r,sourceUpdatedAt="older"),report,now)[2]=="publish_only"
    assert plan(i,a,None,report,now+dt.timedelta(minutes=10))[2]=="hourly"
    for bad in (None,{},dict(report,freshMatches=True),dict(report,freshMatches=99),
                dict(report,startedAt="other"),dict(report,sourcePages=[]),
                dict(report,sourcePages=[{"sourceDate":"2026-12-15","matches":True}]),
                dict(report,sourcePages=[{"sourceDate":"2026-12-14","matches":100}]),
                dict(report,sourcePages=[{"sourceDate":"2026-12-15","matches":100,"error":"failed"}])):
        assert plan(i,a,None,bad,now)[2]=="hourly"
        assert plan(i,a,r,bad,now)==(True,"recent_publication_source_evidence_invalid","hourly")
    assert plan(i,dict(a,status="failed"),None,report,now)[2]=="hourly"
    for bad_finish in (None,"2026-12-15T08:14:59+07:00","2026-12-15T08:46:00+07:00","2026-12-15T08:16:00"):
        assert plan(i,dict(a,finishedAt=bad_finish),None,report,now)[2]=="hourly"
    assert plan(i,a,None,dict(report,sourceFailures=None),now)[2]=="hourly"
    for bad_finish in (None,"2026-12-15T08:14:59+07:00","2026-12-15T08:16:01+07:00","2026-12-15T08:15:30"):
        assert not saved_for_publication(i,a,dict(report,finishedAt=bad_finish),now)
        assert plan(i,a,r,dict(report,finishedAt=bad_finish),now)[0] is True
    for count in (None,True,-1,1,"0"):
        assert not saved_for_publication(i,dict(a,sourceFailures=count),report,now)
    partial_report=dict(report,sourceFailures=[{"error":"source unavailable"}])
    assert saved_for_publication(i,dict(a,sourceFailures=1),partial_report,now)
    assert not saved_for_publication(i,a,partial_report,now)
    # Code-only pushes use verified fresh data; manual scopes remain explicit.
    assert trigger_plan("push","hourly",i,a,r,report,now)==(True,"code_push_verified_snapshot_reuse","publish_only")
    assert trigger_plan("push","hourly",i,a,None,report,now)[2]=="publish_only"
    assert trigger_plan("push","hourly",i,a,r,report,now+dt.timedelta(minutes=10))[2]=="hourly"
    assert trigger_plan("push","hourly",i,a,r,None,now)[2]=="hourly"
    assert trigger_plan("push","hourly",i,dict(a,status="failed"),r,report,now)[2]=="hourly"
    assert trigger_plan("push","hourly",i,a,r,dict(report,freshMatches=99),now)[2]=="hourly"
    assert trigger_plan("push","hourly",i,a,r,report,midnight+dt.timedelta(days=1))[2]=="hourly"
    assert trigger_plan("schedule","hourly",i,a,r,report,now)==(False,"recent_verified_publication","hourly")
    for scope in ("hourly","full","publish_only"):
        assert trigger_plan("workflow_dispatch",scope,i,a,r,report,now)==(True,"manual_or_code_trigger",scope)
    # Verify all nominal 20-minute schedule phases against the hourly bound.
    for phase in range(1200):
        first=dt.datetime.fromisoformat(source)+dt.timedelta(seconds=phase)
        trigger=first+dt.timedelta(minutes=20)
        while not decide(i,a,r,trigger)[0]:
            trigger+=dt.timedelta(minutes=20)
        assert trigger-dt.datetime.fromisoformat(source)<=dt.timedelta(minutes=60),phase
    board={"sports":{sport:{"dates":{"2026-12-15":{"checkedAt":source,"matches":0,"connectionStatus":"partial"}},
             "sources":[{"date":"2026-12-15","status":"ok"}]} for sport in OTHER_SPORTS}}
    assert five_sport_plan("schedule","hourly",i,a,r,report,board,now)[:3]==(False,"recent_verified_publication","hourly")
    assert five_sport_plan("workflow_run","hourly",i,a,r,report,board,now)[0] is False
    assert five_sport_plan("workflow_run","hourly",i,a,r,report,None,now)[2]=="hourly"
    assert five_sport_plan("push","hourly",i,a,r,report,board,now)[2]=="publish_only"
    for sport in OTHER_SPORTS:
        for key,value in (("checkedAt","2026-12-15T07:00:00+07:00"),("checkedAt","2026-12-15T09:00:00+07:00"),
                          ("checkedAt","2026-12-15T08:15:00"),("matches",True),("matches",-1),("connectionStatus","failed")):
            bad=copy.deepcopy(board)
            bad["sports"][sport]["dates"]["2026-12-15"][key]=value
            result=five_sport_plan("schedule","hourly",i,a,r,report,bad,now)
            assert result[0] and result[2]=="hourly" and sport in result[1],(sport,key,value)
            assert five_sport_plan("push","hourly",i,a,r,report,bad,now)[2]=="hourly"
        bad=copy.deepcopy(board);bad["sports"][sport]["sources"]=[{"date":"2026-12-14","status":"ok"}]
        assert five_sport_plan("schedule","hourly",i,a,r,report,bad,now)[2]=="hourly"
    assert five_sport_plan("schedule","hourly",i,a,r,report,None,now)[0]
    assert five_sport_plan("schedule","hourly",i,a,None,report,None,now)[2]=="hourly"
    assert five_sport_plan("workflow_dispatch","publish_only",i,a,r,report,None,now)[2]=="publish_only"
    assert board_freshness(board,now+dt.timedelta(minutes=10))["football"]=="source_age_due"
    print("PASS: five-sport cadence, stale/missing boards, partial evidence, manual scope and publication-only recovery")

def read(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError,ValueError,UnicodeError):
        return None

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--self-test",action="store_true")
    parser.add_argument("--tennis-archive-only",action="store_true")
    parser.add_argument("--event",default="schedule")
    parser.add_argument("--requested-scope",choices=("hourly","full","publish_only"),default="hourly")
    args=parser.parse_args()
    if args.self_test:
        self_test()
        return
    now=dt.datetime.now(UTC)
    if args.tennis_archive_only:
        due,reason,scope,boards=archive_only_plan(args.event,args.requested_scope,read("dist/sports-daily/index.json"),
            read("dist/sports-daily/hourly-recovery.json"),now)
    else:
        due,reason,scope,boards=five_sport_plan(args.event,args.requested_scope,read("dist/daily/index.json"),
            read("dist/daily/last-attempt.json"),read("data/github-readback.json"),
            read("dist/daily/reconciliation-report.json"),read("dist/sports-daily/index.json"),now)
    print(json.dumps({"due":due,"reason":reason,"scope":scope,"checkedAt":now.isoformat(),"freshMinutes":FRESH_MINUTES,"otherSportCadence":boards}))
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"],"a",encoding="utf-8") as f:
            f.write("due="+str(due).lower()+"\n")
            f.write("reason="+reason+"\n")
            f.write("scope="+scope+"\n")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"],"a",encoding="utf-8") as f:
            f.write("### Tennis hourly gate: "+("refresh due" if due else "recent verified snapshot retained")+"\n")
            f.write("Reason: "+reason+"\n")
            f.write("Scope: "+scope+"\n")
            for sport,state in boards.items():
                f.write("- "+sport+": "+state+"\n")

if __name__=="__main__":
    main()
