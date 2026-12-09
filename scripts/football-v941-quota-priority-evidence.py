"""Offline football quota decision evidence: never reserve or request a provider."""
import argparse,datetime as dt,json,pathlib
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1]
TZ=ZoneInfo('Asia/Bangkok')
MARKETS=('1x2','doubleChance','explicitAsianHandicap','totals','oddEven','correctScore')
def integer(v):return type(v) is int and v>=0
def report(doc,now):
    stamp=dt.datetime.fromisoformat(doc['generatedAt'])
    if stamp.utcoffset() is None or now.utcoffset() is None or not dt.timedelta(0)<=now-stamp<=dt.timedelta(hours=2):raise ValueError('stale or future planning report')
    if doc.get('coverageDate')!=stamp.astimezone(TZ).date().isoformat():raise ValueError('coverage date mismatch')
    p=doc['recoveryPlanning']
    if p.get('mode')!='read_only_no_extra_requests' or p.get('status')!='ok':raise ValueError('planning unavailable')
    n=doc['coverage']['football']['matches'];q=p['sports']['football']
    if not integer(n) or not n:raise ValueError('invalid denominator')
    actions=q['priorityCounts']
    if any(not integer(v) for v in actions.values()) or sum(actions.values())!=q['queuedFixtures'] or q['queuedFixtures']>n:raise ValueError('invalid queue')
    target=(90*n+99)//100;out={}
    for k in MARKETS:
        v=q['marketGaps'][k]
        fields=('missing','staleComplete','freshComplete','terminalMissing','recoverableMissing','unconfirmedStatusMissing','terminalStale')
        if not all(integer(v.get(f)) for f in fields):raise ValueError('invalid market counts '+k)
        if sum(v[f] for f in fields[:3])!=n or sum(v[f] for f in fields[3:6])!=v['missing'] or v['terminalStale']>v['staleComplete']:raise ValueError('unreconciled market '+k)
        covered=n-v['missing'];ceiling=covered+v['recoverableMissing']
        out[k]={'recorded':covered,'freshComplete':v['freshComplete'],'activeMissing':v['recoverableMissing'],'statusVerificationMissing':v['unconfirmedStatusMissing'],'historicalMissing':v['terminalMissing'],'targetCount90':target,'activeOnlyCeiling':ceiling,'gapAfterActiveRecovery':max(0,target-ceiling),'measurement':'presence_only' if k=='correctScore' else 'complete_market_set'}
    readiness=doc.get('footballApiReadiness') or {}
    quota=doc.get('quotaSlotStatus') or {}
    return {'date':doc['coverageDate'],'sourceGeneratedAt':stamp.isoformat(),'checkedAt':now.isoformat(),'fixtures':n,'queueByAction':actions,'markets':out,'apiFootballPublicationApproved':readiness.get('publicationApproved') is True,'internalQuotaReservation':{k:quota.get(k) for k in ('reservedToday','remainingDaily','reservedThisMonth','remainingMonthly')},'networkRequests':0,'advisoryOnly':True,'basis':'Retained planning snapshot. Active recovery ceiling assumes every active missing fixture becomes covered; not a forecast or authorization. Internal reservations are not provider credits. Verify status before spending quota on unresolved fixtures.'}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--snapshot-time',action='store_true');a=p.parse_args()
    d=json.loads((ROOT/'dist/odds-history/free-quota-plan.json').read_text())
    now=dt.datetime.fromisoformat(d['generatedAt']) if a.snapshot_time else dt.datetime.now(dt.timezone.utc)
    print(json.dumps(report(d,now),ensure_ascii=False))
if __name__=='__main__':main()
