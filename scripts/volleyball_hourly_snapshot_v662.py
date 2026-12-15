"""Hourly retained-data monitor and guarded website snapshot refresh (V6.62H).
No live provider calls. Health of a stored report is not provider success.
"""
import argparse,json,os,tempfile
from datetime import datetime,timedelta,timezone
from pathlib import Path
from zoneinfo import ZoneInfo
from volleyball_website_snapshot_v661 import ROOT,build as snapshot,render,PATTERN
TH=ZoneInfo("Asia/Bangkok")

def stamp(value):
    try:
        t=datetime.fromisoformat(value.replace("Z","+00:00"))
        return t.astimezone(timezone.utc) if t.utcoffset() is not None else None
    except (ValueError,TypeError,AttributeError,OverflowError):return None

def age(value,clock):
    t=stamp(value)
    if t is None:return {"state":"missing_or_invalid","observedAt":None,"ageMinutes":None}
    seconds=(clock-t).total_seconds()
    return {"state":"future_timestamp" if seconds<0 else "stale" if seconds>3600 else "within_hour",
            "observedAt":t.isoformat(),"ageMinutes":round(seconds/60,2)}

def assess(index,report,embedded,now):
    clock=stamp(now)
    if clock is None:raise ValueError("Timezone-aware clock required")
    day=clock.astimezone(TH).date().isoformat()
    row=index.get("sports",{}).get("volleyball",{}).get("dates",{}).get(day,{})
    d=report.get("days",{}).get(day,{})
    board=age(row.get("checkedAt"),clock)
    cov=age(report.get("generatedAt"),clock)
    source=age(report.get("sourceGeneratedAt"),clock)
    site=age(embedded.get("reportGeneratedAt"),clock)
    board.update(matches=row.get("matches"),connectionStatus=row.get("connectionStatus"))
    cov.update(matches=d.get("matches"),additionalFieldsTo90=d.get("additionalFieldsTo90"))
    same_count=type(row.get("matches")) is int and row["matches"]>=0 and type(d.get("matches")) is int and row["matches"]==d["matches"]
    rtime,stime,btime=map(stamp,(report.get("generatedAt"),report.get("sourceGeneratedAt"),row.get("checkedAt")))
    old=stamp(embedded.get("reportGeneratedAt"))
    reasons=[]
    if not d:reasons.append("today_report_missing")
    if any(x["state"]!="within_hour" for x in (board,cov,source)):reasons.append("upstream_stale_or_missing")
    if not same_count:reasons.append("board_report_count_mismatch")
    if not (rtime and stime and btime and btime<=stime<=rtime):reasons.append("report_source_order_unverified")
    if row.get("connectionStatus") not in ("partial","connected","ok","success"):reasons.append("board_connection_unverified")
    if old and rtime and old>rtime:reasons.append("snapshot_newer_than_report")
    # These figures are stored-report counts, NOT fresh quotes or verified ranks at audit time.
    fields={}
    for name in ("score","periodScores","rankA","rankB","previousRankA","previousRankB","priceA","priceB","freshPrice"):
        c=d.get("columns",{}).get(name,{})
        fields[name]={k:c.get(k) for k in ("available","applicable","coveragePct","additionalNeeded")}
    return {"version":"6.62H","day":day,"auditAt":clock.isoformat(),"board":board,"coverageReport":cov,
        "coverageSource":source,"websiteSnapshot":site,"sameStoredCount":same_count,"storedColumnCounts":fields,
        "canRefreshSnapshot":not reasons,"blockers":reasons,"providerFetchPerformed":False,
        "note":"Checks retained index and coverage timestamps only. A recent report is not verified hourly provider success. Results, ranks and odds counts are as of the stored report; live freshness is not inferred. No database imports."}

def run(root,now,apply=False):
    path=root/"dist/volleyball-league-center.html"
    before=path.read_text(encoding="utf-8")
    m=PATTERN.search(before)
    if not m:raise ValueError("Missing embedded snapshot")
    embedded=json.loads(m[2])
    index=json.loads((root/"dist/sports-daily/index.json").read_text(encoding="utf-8"))
    report=json.loads((root/"data/volleyball-coverage-target-v412.json").read_text(encoding="utf-8"))
    health=assess(index,report,embedded,now)
    health["snapshotApplied"]=False
    if health["canRefreshSnapshot"]:
        proposed=snapshot(root)
        # Protect against a changed input between assessment and generation.
        if proposed["reportGeneratedAt"]!=report.get("generatedAt") or proposed["sourceGeneratedAt"]!=report.get("sourceGeneratedAt"):
            raise ValueError("Report changed during snapshot generation")
        # Semantic equality avoids whitespace-only changes and empty hourly commits.
        changed=proposed!=embedded
        health["snapshotChanged"]=changed
        if changed and apply:
            after=render(before,proposed)
            with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=path.parent,delete=False) as f:
                tmp=Path(f.name);f.write(after)
            try:os.replace(tmp,path)
            finally:tmp.unlink(missing_ok=True)
            health["snapshotApplied"]=True
    else:health["snapshotChanged"]=False
    return health

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--now",default=datetime.now(timezone.utc).isoformat())
    p.add_argument("--apply",action="store_true")
    p.add_argument("--report",type=Path)
    a=p.parse_args()
    result=run(ROOT,a.now,a.apply)
    raw=json.dumps(result,ensure_ascii=False,indent=2)
    if a.report:
        # CLI writes only the requested report; workflow stores it outside dist.
        a.report.write_text(raw+"\n",encoding="utf-8")
    print(raw)
if __name__=="__main__":main()
