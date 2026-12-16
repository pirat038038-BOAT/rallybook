"""Offline retained basketball result recovery. Dry-run by default.
Use --apply in an isolated maintenance checkout or as a sequential step
in the existing refresh runner, never alongside another writer.
No API requests or modification of source snapshots.
"""
import argparse
import copy
import datetime as dt
import json
import pathlib
import runpy
from zoneinfo import ZoneInfo

ROOT=pathlib.Path(__file__).resolve().parents[1]
B=runpy.run_path(str(ROOT/'scripts/api-basketball-source-board.py'))
M=B['M'];P=B['P']

def verified_delta(before,after,changes):
    """Only the declared recovered fields and their evidence may differ.
    Preserve fixture order, all non-target rows and top-level metadata.
    """
    allowed={'periodScores','halfScores'}
    if not isinstance(changes,list):return False
    targets={}
    for c in changes:
        if not isinstance(c,dict) or not isinstance(c.get('canonicalId'),str) or not isinstance(c.get('sourceId'),str) or not isinstance(c.get('fields'),list):return False
        mid=c['canonicalId'];fields=c['fields']
        if mid in targets or not fields or not all(isinstance(k,str) and k in allowed for k in fields) or len(set(fields))!=len(fields):return False
        targets[mid]=c
    if {k:v for k,v in before.items() if k!='matches'}!={k:v for k,v in after.items() if k!='matches'}:return False
    old=before['matches'];new=after['matches']
    if len(old)!=len(new):return False
    seen=set()
    for prior,row in zip(old,new):
        mid=prior.get('id');target=targets.get(mid)
        if not target:
            if prior!=row:return False
            continue
        if mid in seen or row.get('id')!=mid:return False
        seen.add(mid)
        fields=set(target['fields'])
        permitted=fields|{'fieldEvidence'}|({'halfScoreBasis'} if 'halfScores' in fields else set())
        if {k:v for k,v in prior.items() if k not in permitted}!={k:v for k,v in row.items() if k not in permitted}:return False
        previous=prior.get('fieldEvidence') or {};current=row.get('fieldEvidence')
        if not isinstance(previous,dict) or not isinstance(current,dict):return False
        if {k:v for k,v in previous.items() if k not in fields}!={k:v for k,v in current.items() if k not in fields}:return False
        for k in fields:
            evidence=current.get(k)
            if row.get(k)==prior.get(k) or not isinstance(evidence,dict) or evidence.get('provider')!='API-Basketball' or evidence.get('source')!=B['G']['SOURCE'] or evidence.get('sourceMatchId')!=target['sourceId'] or evidence.get('basis')!='authorized_exact_fixture' or evidence.get('recoveryMode')!='retained_source_snapshot' or not P['instant'](evidence.get('checkedAt')):return False
        if 'halfScores' in fields and row.get('halfScoreBasis')!='verified_quarter_sum':return False
    return seen==set(targets)

def reconcile_recovered_receipts(before,after,changes,receipts):
    """After independent source revalidation, restore original provenance only
    if identity, value and source observation are identical. A different
    observation remains separately recorded; never claim old proof survived."""
    prior={r['id']:r for r in before['matches']}
    current={r['id']:r for r in after['matches']}
    restore=[];conflicts=0
    for change in changes:
        mid=change['canonicalId'];entry=receipts.get(mid)
        if not entry:continue
        row=current[mid]
        for k in change['fields']:
            receipt=entry['fields'].get(k)
            if not receipt:continue
            if B['receipt_identity'](row)!=entry['identity'] or row.get(k)!=receipt['value']:
                conflicts+=1;continue
            old=receipt['evidence'];new=row['fieldEvidence'][k]
            # A blank recovered field may carry stale provenance. The new
            # validated source must be exactly the old observation.
            if prior[mid].get(k) not in (None,'',[],[[],[]]):continue
            if old.get('recoveryMode') not in (None,'retained_source_snapshot'):continue
            if {a:v for a,v in old.items() if a!='recoveryMode'}!={a:v for a,v in new.items() if a!='recoveryMode'}:continue
            restore.append((row,k,old))
    if conflicts:return {'status':'receipt_value_or_identity_conflict','restoredFields':0,'conflictingFields':conflicts}
    for row,k,proof in restore:row['fieldEvidence'][k]=copy.deepcopy(proof)
    return {'status':'ok','restoredFields':len(restore),'conflictingFields':0}

def coverage_impact(before,after,day,changes):
    """Compare the exact proposed boards; never treat a preview as persisted."""
    a=B['result_completeness'](before['matches'],day)
    b=B['result_completeness'](after['matches'],day)
    n=a['completedRows'];old=a['completeRows'];new=b['completeRows']
    if n!=b['completedRows'] or not 0<=old<=new<=n or new-old>len(changes):
        return None
    return {'completedRows':n,'beforeCompleteRows':old,'proposedCompleteRows':new,
            'additionalCompleteRows':new-old,'beforePct':a['completePct'],
            'proposedPct':b['completePct'],
            'persistedCompleteRows':old,'persistedPct':a['completePct'],
            'persistenceVerified':False}

def run(day,dist,apply=False,now=None):
    src_path=dist/'basketball-api'/(day+'.json.gz')
    can_path=dist/'sports-daily'/'basketball'/(day+'.json.gz')
    src,ss=P['read_input'](M['read'],src_path,day,'matches')
    can,cs=P['read_input'](M['read'],can_path,day,'matches')
    result={'date':day,'sourceInputStatus':ss,'canonicalInputStatus':cs,'dryRun':not apply,'saved':False}
    if ss!='ok' or cs!='ok':
        if ss=='missing' and cs in ('missing','ok'):
            result['status']='no_retained_snapshot'
        else:
            result['status']='input_unavailable'
        return result
    queue,queue_status=B['read_conflict_queue'](dist,day)
    result['conflictQueue']=B['conflict_queue_summary'](queue,queue_status)
    if queue_status not in ('ok','missing'):
        result['status']='conflict_queue_unavailable'
        return result
    now=now if now is not None else dt.datetime.now(dt.timezone.utc)
    before=copy.deepcopy(can)
    receipts,receipt_status=B['read_recovery_receipts'](dist,day)
    audit=B['audit_recovery_receipts']
    result['crossRunIntegrity']={'before':audit(receipts,receipt_status,before['matches'],now),'newReceiptFields':0,'receiptInputStatus':receipt_status}
    # Recovery requires an auditable prior state. Never write a new board
    # when existing receipts cannot be read, or contain future verification.
    if receipt_status not in ('ok','missing'):
        result['status']='receipt_state_unavailable'
        return result
    if result['crossRunIntegrity']['before']['counts'].get('future_receipt_review',0):
        result['status']='receipt_time_review'
        return result
    result.update(B['recover_retained_results'](can,src,now,set(queue)))
    if result.get('status')=='ok':
        result['protectedFieldsVerified']=verified_delta(before,can,result['changes']) and result['changedFixtures']==len(result['changes'])
        if not result['protectedFieldsVerified']:
            result['status']='protected_field_validation_failed'
            return result
        receipt_recovery=reconcile_recovered_receipts(before,can,result['changes'],receipts)
        result['receiptRecovery']=receipt_recovery
        if receipt_recovery['status']!='ok':
            result['status']=receipt_recovery['status']
            return result
        impact=coverage_impact(before,can,day,result['changes'])
        if impact is None:
            result['status']='coverage_validation_failed'
            return result
        result['coverageImpact']=impact
    if apply and result.get('status')=='ok' and result.get('changedFixtures'):
        # Atomic existing writer, followed by an exact decompressed readback.
        M['save'](can_path,can)
        saved,readback_status=P['read_input'](M['read'],can_path,day,'matches')
        result['readbackVerified']=readback_status=='ok' and saved==can
        result['saved']=result['readbackVerified']
        if not result['readbackVerified']:result['status']='canonical_readback_failed'
        else:
            impact=result['coverageImpact']
            impact.update(persistedCompleteRows=impact['proposedCompleteRows'],persistedPct=impact['proposedPct'],persistenceVerified=True)
            receipts,receipt_status,added=B['record_verified_recovery_receipts'](dist,day,before,saved,now)
            result['crossRunIntegrity'].update(newReceiptFields=added,receiptInputStatus=receipt_status)
        result['crossRunIntegrity']['after']=audit(receipts,receipt_status,saved.get('matches',[]),now) if readback_status=='ok' else {'status':'canonical_unavailable','reviewOnly':True}
    else:
        # Dry runs must describe the actual persisted board, not the proposal.
        result['crossRunIntegrity']['after']=audit(receipts,receipt_status,before['matches'],now)
    return result

def recent_dates(now):
    """Exactly three Bangkok dates, matching the existing fixture refresh."""
    today=now.astimezone(ZoneInfo('Asia/Bangkok')).date()
    return [(today-dt.timedelta(days=n)).isoformat() for n in (2,1,0)]

def run_isolated(day,dist,apply,now,runner=None):
    """Keep independent date recovery attempts running if one archive fails.
    An exception after a write leaves persistence unverified, not false."""
    runner=run if runner is None else runner
    try:
        return runner(day,dist,apply,now)
    except (OSError,ValueError,TypeError,KeyError,AttributeError,EOFError) as e:
        return {'date':day,'status':'recovery_attempt_failed','errorType':type(e).__name__,
                'dryRun':not apply,'saved':None if apply else False}

def run_recent(dist,apply=False,now=None,runner=None):
    now=now if now is not None else dt.datetime.now(dt.timezone.utc)
    results=[]
    for day in recent_dates(now):
        result=run_isolated(day,dist,apply,now,runner)
        if 'status' not in result and result['sourceInputStatus']=='missing' and result['canonicalInputStatus'] in ('missing','ok'):
            result['status']='no_retained_snapshot'
        results.append(result)
    return results

def historical_date(now):
    """One historical slot per hour. Three of four slots cycle D-3..D-30;
    the fourth cycles D-31..D-90. Use sequential band-local counters so
    modulo arithmetic does not permanently skip offsets."""
    local=now.astimezone(ZoneInfo('Asia/Bangkok'))
    hour=local.date().toordinal()*24+local.hour
    block,slot=divmod(hour,4)
    offset=31+block%60 if slot==3 else 3+(block*3+slot)%28
    return (local.date()-dt.timedelta(days=offset)).isoformat()

def extended_history_slot(dist,now):
    """Reserve one of eight historical slots for existing D-91..D-365 pairs.
    If no pair exists, preserve the original D-3..D-90 schedule. Rotate
    through available pairs, not through absent calendar dates. Path checks
    only; the existing single-date reader still validates all evidence."""
    local=now.astimezone(ZoneInfo('Asia/Bangkok'))
    today=local.date()
    block,slot=divmod(today.toordinal()*24+local.hour,8)
    if slot!=7:return None
    pairs=[]
    for offset in range(91,366):
        day=(today-dt.timedelta(days=offset)).isoformat()
        if (dist/'basketball-api'/(day+'.json.gz')).is_file() and (dist/'sports-daily'/'basketball'/(day+'.json.gz')).is_file():
            pairs.append(day)
    if not pairs:return None
    return pairs[block%len(pairs)]

def available_history_slot(dist,now):
    """Use one existing source/canonical pair in the planned offset band.
    The scheduled date wins when present; otherwise rotate forward in the
    same band, checking paths only. No API calls or extra archive reads."""
    extended=extended_history_slot(dist,now)
    if extended is not None:return extended,extended
    planned=historical_date(now)
    today=now.astimezone(ZoneInfo('Asia/Bangkok')).date()
    offset=(today-dt.date.fromisoformat(planned)).days
    lo,hi=(3,30) if offset<=30 else (31,90)
    for i in range(hi-lo+1):
        n=lo+(offset-lo+i)%(hi-lo+1)
        day=(today-dt.timedelta(days=n)).isoformat()
        if (dist/'basketball-api'/(day+'.json.gz')).is_file() and (dist/'sports-daily'/'basketball'/(day+'.json.gz')).is_file():
            return planned,day
    return planned,None

def run_rolling(dist,apply=False,now=None,runner=None):
    now=now if now is not None else dt.datetime.now(dt.timezone.utc)
    results=run_recent(dist,apply,now,runner)
    planned,day=available_history_slot(dist,now)
    # Absence is not proof of missing matches. Do not create boards.
    if day is None:
        result={'date':planned,'status':'no_retained_snapshot','dryRun':not apply,'saved':False}
    else:
        result=run_isolated(day,dist,apply,now,runner)
    age=(now.astimezone(ZoneInfo('Asia/Bangkok')).date()-dt.date.fromisoformat(planned)).days
    result.update(historicalSlot=True,plannedHistoricalDate=planned,historicalFallbackUsed=day is not None and day!=planned,historicalBand='D91-D365' if age>90 else 'D31-D90' if age>30 else 'D3-D30')
    results.append(result)
    return results

def archive_inventory(dist,stamp):
    """Inventory Bangkok historical dates D-1 through D-N, excluding today.
    File presence is not proof of readable data or complete match coverage."""
    today=stamp.astimezone(ZoneInfo('Asia/Bangkok')).date()
    windows=[]
    canonical=source=paired=0
    for offset in range(1,366):
        day=(today-dt.timedelta(days=offset)).isoformat()
        c=(dist/'sports-daily'/'basketball'/(day+'.json.gz')).is_file()
        s=(dist/'basketball-api'/(day+'.json.gz')).is_file()
        canonical+=int(c);source+=int(s);paired+=int(c and s)
        if offset in (7,15,30,60,90,180,365):
            windows.append({'lookbackDays':offset,'canonicalDatesPresent':canonical,
                            'sourceDatesPresent':source,'pairedDatesPresent':paired,
                            'datesWithoutPair':offset-paired,
                            'canonicalOnlyDates':canonical-paired,'sourceOnlyDates':source-paired,
                            'neitherDatePresent':offset-canonical-source+paired})
    return {'scope':'file_presence_only_excludes_today','windows':windows}

def summarize_round(results,stamp):
    """Count persisted, readback-verified recovery separately from proposals.
    A failed or missing date is not proof of zero recoverable fields.
    """
    rows=[];persisted=0;proposed=0;verified=0;unavailable=0;failed=0
    for r in results:
        status=r.get('status','input_unavailable')
        impact=r.get('coverageImpact')
        delta=None;saved=None
        if isinstance(impact,dict):
            n,a,b,d=(impact.get(k) for k in ('completedRows','beforeCompleteRows','proposedCompleteRows','additionalCompleteRows'))
            if all(type(v) is int for v in (n,a,b,d)) and 0<=a<=b<=n and d==b-a:
                delta=d;proposed+=d
                if r.get('status')=='ok' and r.get('saved') is True and r.get('readbackVerified') is True and r.get('protectedFieldsVerified') is True and impact.get('persistenceVerified') is True and impact.get('persistedCompleteRows')==b:
                    saved=d;persisted+=d;verified+=1
                elif status=='ok' and r.get('saved') is False and impact.get('persistenceVerified') is False and impact.get('persistedCompleteRows')==a:
                    saved=0
        if status=='no_retained_snapshot':unavailable+=1
        elif status!='ok' or saved is None:failed+=1
        rows.append({'date':r['date'],'status':status,'historicalSlot':r.get('historicalSlot') is True,'historicalBand':r.get('historicalBand'),'proposedAdditionalCompleteRows':delta,'verifiedAdditionalCompleteRows':saved})
    return {'schema':1,'sport':'basketball','scope':'retained_result_recovery_round_not_total_coverage','checkedAt':stamp.isoformat(),'status':'partial' if failed or unavailable else 'ok','datesInspected':len(rows),'unavailableDates':unavailable,'failedDates':failed,'verifiedSavedDates':verified,'proposedAdditionalCompleteRows':proposed,'verifiedAdditionalCompleteRows':persisted,'requestsAttempted':0,'days':rows}

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    selection=parser.add_mutually_exclusive_group(required=True)
    selection.add_argument('--date',action='append',help='Explicit YYYY-MM-DD, repeat for more dates')
    selection.add_argument('--recent',action='store_true',help='Today and the two previous Bangkok dates')
    selection.add_argument('--rolling',action='store_true',help='Recent three dates plus one retained historical date, up to D-365 when paired archives exist')
    parser.add_argument('--apply',action='store_true',help='Write eligible missing canonical fields in a sequential maintenance step')
    args=parser.parse_args()
    stamp=dt.datetime.now(dt.timezone.utc)
    if args.rolling:results=run_rolling(ROOT/'dist',args.apply,stamp)
    elif args.recent:results=run_recent(ROOT/'dist',args.apply)
    else:
        try:days=sorted(set(dt.date.fromisoformat(day).isoformat() for day in args.date))
        except ValueError:parser.error('Invalid date')
        results=[run_isolated(day,ROOT/'dist',args.apply,stamp) for day in days]
    failed=False
    for result in results:
        print('BASKETBALL_RETAINED_BACKFILL '+json.dumps(result,ensure_ascii=True),flush=True)
        failed=failed or result.get('status') not in ('ok','no_retained_snapshot')
    if args.rolling and args.apply:
        # Report only allowlisted counts; no raw fixture IDs or source data.
        # The existing sequential writer owns publication of this report.
        summary=summarize_round(results,stamp)
        summary['archiveInventory']=archive_inventory(ROOT/'dist',stamp)
        M['save'](ROOT/'dist'/'basketball-api'/'retained-recovery-round.json.gz',summary)
        print('BASKETBALL_RETAINED_RECOVERY_ROUND '+json.dumps(summary,ensure_ascii=True),flush=True)
    if failed:raise SystemExit(1)
