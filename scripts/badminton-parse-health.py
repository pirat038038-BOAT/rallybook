"""Read-only local Parse ledger health; no requests, keys or reservations."""
import argparse
import datetime as dt
import json
import pathlib
import re
import runpy
import sqlite3
import tempfile

ROOT=pathlib.Path(__file__).resolve().parent
B=runpy.run_path(str(ROOT/'badminton-parse-budget.py'))
UTC=dt.timezone.utc

def health(path,now=None):
    now=now or dt.datetime.now(UTC)
    if now.tzinfo is None:
        raise ValueError('timezone_required')
    now=now.astimezone(UTC)
    stamp=int(now.timestamp())
    month=int(now.replace(day=1,hour=0,minute=0,second=0,microsecond=0).timestamp())
    report=dict(checkedAt=now.isoformat(),requestsAttempted=0,publicationEnabled=False,
                providerAccountBalanceVerified=False,scope='this_persistent_ledger')
    try:
        path=pathlib.Path(path).resolve()
        conn=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=5)
        try:
            conn.execute('BEGIN')
            newest=conn.execute('SELECT MAX(ts) FROM reservations').fetchone()[0]
            if newest is not None and newest>stamp:
                return dict(report,status='clock_regression')
            groups=conn.execute('SELECT endpoint,COUNT(*),SUM(credits),MAX(ts) FROM reservations WHERE ts>=? GROUP BY endpoint',(month,)).fetchall()
            by_endpoint={}
            for endpoint,count,credits,last in groups:
                if endpoint not in B['COST'] or count<0 or credits!=count*B['COST'][endpoint]:
                    return dict(report,status='invalid_ledger')
                by_endpoint[endpoint]=dict(attempts=count,reservedCredits=credits,lastReservedAt=dt.datetime.fromtimestamp(last,UTC).isoformat())
            used=sum(g['reservedCredits'] for g in by_endpoint.values())
            recent=conn.execute('SELECT COUNT(*) FROM reservations WHERE ts>?',(stamp-60,)).fetchone()[0]
            slots={}
            if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='due_slots'").fetchone():
                for scope,next_ts in conn.execute('SELECT scope,next_ts FROM due_slots'):
                    if scope!='ranking' and not re.fullmatch(r'calendar:[0-9]{4}',scope) and B['detail_scope_endpoint'](scope) is None:
                        return dict(report,status='invalid_ledger')
                    slots[scope]=dict(nextEligibleAt=dt.datetime.fromtimestamp(next_ts,UTC).isoformat(),due=next_ts<=stamp)
            outcomes={}
            cooldown_until=None
            if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='probe_outcomes'").fetchone():
                for endpoint,status,finished in conn.execute('SELECT r.endpoint,o.status,o.finished_ts FROM probe_outcomes o JOIN reservations r ON r.id=o.reservation_id ORDER BY o.finished_ts,o.reservation_id'):
                    if endpoint not in B['COST'] or status not in B['OUTCOMES'] or finished>stamp:
                        return dict(report,status='invalid_ledger')
                    item=outcomes.setdefault(endpoint,{'lastSuccessfulPreviewAt':None})
                    item.update(lastOutcome=status,lastOutcomeAt=dt.datetime.fromtimestamp(finished,UTC).isoformat())
                    if status in ('preview_ok','candidate_shape_observed'):
                        item['lastSuccessfulPreviewAt']=item['lastOutcomeAt']
                    if status in B['BACKOFF']:
                        cutoff=finished+B['BACKOFF'][status]
                        cooldown_until=max(cooldown_until or cutoff,cutoff)
            unresolved_count=0
            unresolved_until=None
            if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='guarded_attempts'").fetchone():
                unresolved_count,latest_pending=conn.execute("SELECT COUNT(*),MAX(r.ts) FROM guarded_attempts g JOIN reservations r ON r.id=g.reservation_id LEFT JOIN probe_outcomes o ON o.reservation_id=g.reservation_id WHERE o.reservation_id IS NULL").fetchone()
                if latest_pending is not None and latest_pending+21600>stamp:
                    unresolved_until=dt.datetime.fromtimestamp(latest_pending+21600,UTC).isoformat()
            return dict(report,status='budget_exhausted' if used>=B['MONTHLY_CAP'] else 'ledger_ready',
                        monthlyCap=B['MONTHLY_CAP'],estimatedReservedCredits=used,
                        remainingBudget=max(0,B['MONTHLY_CAP']-used),recentAttempts=recent,
                        minuteCap=B['MINUTE_CAP'],byEndpoint=by_endpoint,dueSlots=slots,
                        diagnosticOutcomes=outcomes,unresolvedGuardedAttempts=unresolved_count,
                        unresolvedGuardActive=unresolved_until is not None,unresolvedGuardUntil=unresolved_until,
                        providerCooldownActive=cooldown_until is not None and cooldown_until>stamp,
                        providerCooldownUntil=dt.datetime.fromtimestamp(cooldown_until,UTC).isoformat() if cooldown_until is not None and cooldown_until>stamp else None,
                        lastReservationAt=dt.datetime.fromtimestamp(newest,UTC).isoformat() if newest is not None else None)
        finally:
            conn.close()
    except (OSError,ValueError,TypeError,OverflowError,sqlite3.Error):
        return dict(report,status='ledger_unavailable')

def self_test():
    now=dt.datetime(2026,12,8,tzinfo=UTC)
    with tempfile.TemporaryDirectory() as td:
        path=pathlib.Path(td)/'quota.sqlite'
        assert health(path,now)['status']=='ledger_unavailable' and not path.exists()
        B['initialize'](path)
        assert health(path,now)['estimatedReservedCredits']==0
        B['reserve'](path,'get_rankings',now,'ranking')
        B['reserve'](path,'list_tournaments',now,'calendar:2026')
        before=path.read_bytes()
        r=health(path,now)
        assert r['estimatedReservedCredits']==3 and r['remainingBudget']==157
        assert r['recentAttempts']==2 and not r['dueSlots']['ranking']['due']
        assert r['byEndpoint']['get_rankings']['attempts']==1
        assert health(path,now+dt.timedelta(days=1))['dueSlots']['calendar:2026']['due']
        assert not health(path,now+dt.timedelta(days=1))['dueSlots']['ranking']['due']
        assert health(path,now-dt.timedelta(seconds=1))['status']=='clock_regression'
        assert health(path,dt.datetime(2027,1,1,tzinfo=UTC))['estimatedReservedCredits']==0
        assert path.read_bytes()==before and r['requestsAttempted']==0
    with tempfile.TemporaryDirectory() as td:
        path=pathlib.Path(td)/'quota.sqlite'
        B['initialize'](path)
        first=B['reserve'](path,'get_rankings',now)
        B['record_outcome'](path,first['reservationId'],'candidate_shape_observed',now)
        later=now+dt.timedelta(hours=1)
        second=B['reserve'](path,'get_rankings',later)
        B['record_outcome'](path,second['reservationId'],'rate_or_quota_limited',later)
        r=health(path,later)
        assert r['providerCooldownActive'] and r['requestsAttempted']==0
        assert r['diagnosticOutcomes']['get_rankings']['lastSuccessfulPreviewAt']==now.isoformat()
        assert r['diagnosticOutcomes']['get_rankings']['lastOutcome']=='rate_or_quota_limited'
        assert not health(path,later+dt.timedelta(hours=6))['providerCooldownActive']
    with tempfile.TemporaryDirectory() as td:
        path=pathlib.Path(td)/'quota.sqlite'
        B['initialize'](path)
        first=B['reserve'](path,'get_rankings',now,guarded=True)
        r=health(path,now)
        assert r['unresolvedGuardedAttempts']==1 and r['unresolvedGuardActive']
        expired=health(path,now+dt.timedelta(hours=6))
        assert expired['unresolvedGuardedAttempts']==1 and not expired['unresolvedGuardActive']
        B['record_outcome'](path,first['reservationId'],'request_failed',now+dt.timedelta(hours=6))
        assert health(path,now+dt.timedelta(hours=6))['unresolvedGuardedAttempts']==0
    with tempfile.TemporaryDirectory() as td:
        path=pathlib.Path(td)/'quota.sqlite'
        B['initialize'](path)
        code='00000000-0000-4000-8000-00000000000A'
        scope='matches:'+code+':2026-12-08'
        first=B['reserve'](path,'get_tournament_matches',now,scope,guarded=True)
        B['record_outcome'](path,first['reservationId'],'candidate_shape_observed',now)
        B['reserve'](path,'get_tournament_draws',now,'draws:'+code)
        B['reserve'](path,'get_tournament_draw_bracket',now,'bracket:'+code)
        before=path.read_bytes()
        r=health(path,now)
        assert r['status']=='ledger_ready' and r['estimatedReservedCredits']==3
        assert len(r['dueSlots'])==3 and not r['dueSlots'][scope]['due']
        assert health(path,now+dt.timedelta(days=1))['dueSlots'][scope]['due']
        assert path.read_bytes()==before
        with sqlite3.connect(path) as conn:
            conn.execute('INSERT INTO due_slots VALUES(?,?)',('matches:'+code+':2026-02-30',int(now.timestamp())))
        assert health(path,now)['status']=='invalid_ledger'
    print('PASS: read-only ledger health, due slots, month rollover and missing ledger')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--db',required=True)
    a=p.parse_args()
    report=health(a.db)
    print(json.dumps(report,sort_keys=True))
    return 0 if report['status']=='ledger_ready' else 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:
        self_test()
    else:
        sys.exit(main())
