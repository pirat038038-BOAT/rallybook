"""Read-only health monitor for football daily data and odds planning snapshots."""
import argparse,datetime as dt,json,pathlib
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1]
TZ=ZoneInfo('Asia/Bangkok')
MARKETS=('1x2','doubleChance','explicitAsianHandicap','totals','oddEven','correctScore')
def stamp(v):
    try:
        t=dt.datetime.fromisoformat(v)
        return t if t.utcoffset() is not None else None
    except (TypeError,ValueError):return None
def count(v):return type(v) is int and v>=0
def monitor(health,plan,now):
    day=now.astimezone(TZ).date().isoformat()
    issues=[];ages={}
    def age(label,value):
        t=stamp(value)
        if not t or t>now:
            issues.append({'code':'invalid_timestamp','field':label});return
        minutes=round((now-t).total_seconds()/60,2);ages[label]=minutes
        if now-t>dt.timedelta(hours=1):issues.append({'code':'older_than_one_hour','field':label,'minutes':minutes})
    row=health.get('dates',{}).get('football',{}).get(day)
    age('enrichmentHealth',health.get('checkedAt'));age('oddsPlan',plan.get('generatedAt'))
    if not isinstance(row,dict):
        issues.append({'code':'daily_fixture_snapshot_missing'})
        row={}
    else:
        age('fixtureSource',row.get('sourceUpdatedAt'));age('enrichment',row.get('enrichedAt'))
    n=row.get('matches');rank=row.get('rankedSides');priced=row.get('pricedMatches')
    if not all(count(v) for v in (n,rank,priced)) or rank>2*n or priced>n:
        issues.append({'code':'invalid_fixture_counts'});n=rank=priced=None
    market={}
    q=plan.get('coverage',{}).get('football',{})
    if plan.get('coverageDate')!=day:
        issues.append({'code':'odds_date_mismatch'})
    elif n is None or q.get('matches')!=n:
        issues.append({'code':'snapshot_denominator_mismatch'})
    elif n:
        for k in MARKETS:
            m=q.get('explicitAsianHandicap',{}) if k=='explicitAsianHandicap' else q.get('marketCoverage',{}).get(k,{})
            r,f=m.get('recordedFullMatchCount'),m.get('freshFullMatchCount')
            if not count(r) or not count(f) or not 0<=f<=r<=n:
                issues.append({'code':'invalid_market_counts','field':k});continue
            market[k]={'recorded':r,'fresh':f,'recordedPct':round(r*100/n,2),'freshPct':round(f*100/n,2),'measurement':'presence_only' if k=='correctScore' else 'complete_named_bookmaker_set'}
            if r*100<90*n:issues.append({'code':'below_planning_target','field':k})
    readiness=plan.get('footballApiReadiness') or {}
    return {'date':day,'checkedAt':now.isoformat(),'fixtures':n,'rankedSides':rank,'pricedMatches':priced,'agesMinutes':ages,'markets':market,'apiFootballPublicationApproved':readiness.get('publicationApproved') is True,'issues':issues,'networkRequests':0,'basis':'Read-only comparison of retained snapshots. 90% is a planning target; freshness warnings are not proof of provider outage or live-site failure.'}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--snapshot-time',action='store_true');a=p.parse_args()
    h=json.loads((ROOT/'dist/sports-daily/enrichment-health.json').read_text())
    q=json.loads((ROOT/'dist/odds-history/free-quota-plan.json').read_text())
    now=dt.datetime.now(dt.timezone.utc)
    if a.snapshot_time:
        ts=[stamp(x) for x in (h.get('checkedAt'),q.get('generatedAt'))]
        if not all(ts):raise ValueError('missing snapshot times')
        now=max(ts)
    print(json.dumps(monitor(h,q,now),ensure_ascii=False))
if __name__=='__main__':main()
