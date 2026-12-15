"""Read-only hourly tennis schedule decision; no network or provider calls."""
import argparse
import datetime as dt
import json
import os
from pathlib import Path
from zoneinfo import ZoneInfo

UTC=dt.timezone.utc
BANGKOK=ZoneInfo("Asia/Bangkok")
FRESH_MINUTES=45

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
        if (receipt.get("sourceUpdatedAt")!=source or receipt.get("verifiedThrough")!=today
            or receipt.get("currentDayPublicationVerified") is not True):
            return True,"publication_not_verified"
        if now-observed>=dt.timedelta(minutes=FRESH_MINUTES):
            return True,"source_age_due"
        return False,"recent_verified_publication"
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError):
        return True,"missing_or_invalid_evidence"

def self_test():
    import copy
    now=dt.datetime.fromisoformat("2026-12-15T08:45:00+07:00")
    source="2026-12-15T08:15:00+07:00"
    i={"lastSuccessAt":source,"verifiedThrough":"2026-12-15"}
    a={"startedAt":source,"status":"updated","freshMatches":100}
    r={"sourceUpdatedAt":source,"verifiedThrough":"2026-12-15","activatedAt":"2026-12-15T01:25:00Z","currentDayPublicationVerified":True}
    assert decide(i,a,r,now)==(False,"recent_verified_publication")
    assert decide(i,a,r,now+dt.timedelta(minutes=15))==(True,"source_age_due")
    assert decide(i,a,r,now+dt.timedelta(minutes=15,seconds=-1))[0] is False
    assert decide(i,a,r,now-dt.timedelta(minutes=21))[0] is True
    for pos,key,value in [
        (0,"verifiedThrough","2026-12-14"),(0,"lastSuccessAt","2026-12-15T08:15:00"),
        (0,"lastSuccessAt",None),(1,"status","failed"),(1,"startedAt","other"),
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
    print("PASS: tennis hourly schedule gate freshness boundary, Bangkok midnight and invalid evidence")

def read(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError,ValueError,UnicodeError):
        return None

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--self-test",action="store_true")
    parser.add_argument("--event",default="schedule")
    args=parser.parse_args()
    if args.self_test:
        self_test()
        return
    now=dt.datetime.now(UTC)
    if args.event=="schedule":
        due,reason=decide(read("dist/daily/index.json"),read("dist/daily/last-attempt.json"),read("data/github-readback.json"),now)
    else:
        due,reason=True,"manual_or_code_trigger"
    print(json.dumps({"due":due,"reason":reason,"checkedAt":now.isoformat(),"freshMinutes":FRESH_MINUTES}))
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"],"a",encoding="utf-8") as f:
            f.write("due="+str(due).lower()+"\n")
            f.write("reason="+reason+"\n")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"],"a",encoding="utf-8") as f:
            f.write("### Tennis hourly gate: "+("refresh due" if due else "recent verified snapshot retained")+"\n")
            f.write("Reason: "+reason+"\n")

if __name__=="__main__":
    main()
