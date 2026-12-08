"""Read-only football quote-coverage diagnostics for the retained quota report."""
import argparse
import datetime as dt
import json
import math
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
MARKETS=("1x2","doubleChance","handicap","totals")
def timestamp(v):
    try:
        t=dt.datetime.fromisoformat(v)
        return t if t.utcoffset() is not None else None
    except (ValueError,TypeError):return None
def count(v,total):
    return type(v) is int and 0<=v<=total
def audit(doc,day,now,target=90):
    if not isinstance(doc,dict) or not isinstance(now,dt.datetime) or now.utcoffset() is None:
        raise ValueError("Expected report and aware clock")
    dt.date.fromisoformat(day)
    if type(target) is not int or not 1<=target<=100:raise ValueError("Invalid target")
    result={"date":day,"targetPct":target,"apiRequests":0,"mode":"read_only_retained_report","markets":{}}
    generated=timestamp(doc.get("generatedAt"))
    if doc.get("coverageDate")!=day or not generated or generated>now:
        return {**result,"status":"wrong_date_or_timestamp"}
    result["reportGeneratedAt"]=generated.isoformat()
    result["reportAgeMinutes"]=round((now-generated).total_seconds()/60,1)
    result["status"]="retained_report" if now-generated<=dt.timedelta(hours=1) else "stale_report"
    coverage=doc.get("coverage")
    football=coverage.get("football") if isinstance(coverage,dict) else None
    if not isinstance(football,dict) or type(football.get("matches")) is not int or football["matches"]<0:
        return {**result,"status":"missing_denominator"}
    n=football["matches"]
    result["fixtureCount"]=n
    required=(n*target+99)//100
    result["targetMatchCount"]=required
    result["basis"]="Existing canonical full-match archive coverage; fresh values are as of report generation, not live verification. Target is separate from source report's configured 80%."
    markets=football.get("marketCoverage")
    if not isinstance(markets,dict):return {**result,"status":"missing_markets"}
    for market in MARKETS:
        q=markets.get(market)
        if not isinstance(q,dict) or q.get("measurement")!="complete_named_bookmaker_set":
            result["markets"][market]={"status":"unverified_measurement"};continue
        recorded=q.get("recordedFullMatchCount");fresh=q.get("freshFullMatchCount")
        if not count(recorded,n) or not count(fresh,n) or fresh>recorded:
            result["markets"][market]={"status":"inconsistent_counts"};continue
        item={"status":"measured","recordedComplete":recorded,"freshCompleteAtReport":fresh,
              "recordedCoveragePct":round(100*recorded/n,2) if n else None,
              "freshCoveragePctAtReport":round(100*fresh/n,2) if n else None,
              "completeNotFresh":recorded-fresh,"noCompleteSet":n-recorded,
              "recordedGapToTarget":max(0,required-recorded),"freshGapToTarget":max(0,required-fresh)}
        result["markets"][market]=item
    # Handicap coverage may include generic handicaps; separately report explicit Asian evidence.
    a=football.get("explicitAsianHandicap")
    if isinstance(a,dict) and count(a.get("recordedFullMatchCount"),n) and count(a.get("freshFullMatchCount"),n) and a["freshFullMatchCount"]<=a["recordedFullMatchCount"]:
        recorded=a["recordedFullMatchCount"];fresh=a["freshFullMatchCount"]
        result["explicitAsianHandicap"]={"recordedComplete":recorded,"freshCompleteAtReport":fresh,
             "recordedCoveragePct":round(100*recorded/n,2) if n else None,
             "freshCoveragePctAtReport":round(100*fresh/n,2) if n else None,
             "recordedGapToTarget":max(0,required-recorded),"freshGapToTarget":max(0,required-fresh)}
    return result
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--date",required=True)
    p.add_argument("--target",type=int,default=90)
    p.add_argument("--report",type=Path,default=ROOT/"dist/odds-history/free-quota-plan.json")
    a=p.parse_args()
    print(json.dumps(audit(json.loads(a.report.read_text(encoding="utf-8")),a.date,dt.datetime.now(dt.timezone.utc),a.target),ensure_ascii=False))
if __name__=="__main__":main()
