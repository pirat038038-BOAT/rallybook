"""Offline football recovery monitor. Stored availability and verified overlays are distinct."""
import argparse
import collections
import datetime as dt
import json
import pathlib
import runpy

ROOT=pathlib.Path(__file__).resolve().parents[1]
R=runpy.run_path(str(ROOT/'scripts/football-v1093-rank-recovery.py'))
S=runpy.run_path(str(ROOT/'scripts/football-v1094-stat-recovery.py'))
A=R['A']
META=('gender','discipline','country','round')
FIELDS=('rank','points','played','wins','draws','losses')
COLS=META+tuple(f+s for f in FIELDS for s in ('A','B'))

def measure(board,form,day,now):
    if board.get('sport')!='football' or board.get('date')!=day or not isinstance(board.get('matches'),list):
        raise ValueError('Wrong football board')
    rows=board['matches']
    ids=collections.Counter(r['id'] for r in rows if isinstance(r,dict) and A['text'](r.get('id')))
    bound=A['obj'](form.get('providerStandings'))
    ranks=R['build'](rows,bound,day,now)
    stats=S['build'](rows,bound,day,now)
    groups=collections.defaultdict(lambda:{k:dict(eligible=0,stored=0,verifiedOverlay=0) for k in COLS})
    total={k:dict(eligible=0,stored=0,verifiedOverlay=0) for k in COLS}
    issues=collections.Counter()
    freshness=collections.Counter()
    evaluated=0
    for row in rows:
        if not isinstance(row,dict) or not A['text'](row.get('id')) or ids[row['id']]!=1 or row.get('date')!=day or row.get('supplemental'):
            issues['excludedRows']+=1;continue
        evaluated+=1
        provider=row.get('provider') if A['text'](row.get('provider')) else 'Unspecified'
        conflict=bool(row.get('sourceConflicts'))
        if conflict:issues['sourceConflictRows']+=1
        stamp=A['stamp'](row.get('checkedAt'))
        freshness['unknown' if not stamp or stamp>now else 'olderThanHour' if now-stamp>dt.timedelta(hours=1) else 'withinHour']+=1
        rid=row['id']
        rp=ranks.get(rid);sp=stats.get(rid)
        valid_rank=bool(rp and rp==A['obj'](form.get('rankRecovery')).get(rid))
        valid_stat=bool(sp and sp==A['obj'](form.get('statRecovery')).get(rid))
        # A stale or mismatched overlay is not counted, even when a fresh
        # recomputation could produce a proposal.
        if rp and not valid_rank:issues['rankOverlayMissingOrMismatched']+=1
        if sp and not valid_stat:issues['statOverlayMissingOrMismatched']+=1
        # The browser rejects both overlays if either present overlay is invalid.
        if (rid in A['obj'](form.get('rankRecovery')) and not valid_rank) or (rid in A['obj'](form.get('statRecovery')) and not valid_stat):
            valid_rank=valid_stat=False
            issues['overlayRejectedRows']+=1
        def add(k,stored,overlay=False):
            for d in (total[k],groups[provider][k]):
                d['eligible']+=1
                d['stored']+=int(bool(stored))
                d['verifiedOverlay']+=int(bool(overlay and not stored))
        for f in META:
            v=row.get(f)
            ok=(v in ('men','women','mixed') if f=='gender' else v=='teams' if f=='discipline' else A['text'](v))
            add(f,not conflict and ok and not (f=='round' and row.get('roundConflict')))
        for i,side in enumerate(('A','B')):
            st=A['getside'](row.get('standings'),i)
            for f in FIELDS:
                v=st.get(f) if f=='rank' else R['S']['value'](st,f)
                ok=A['count'](v) and v>0 if f=='rank' else R['S']['valid'](v,f)
                overlay=(valid_rank and rp['ranks'][i] is not None) if f=='rank' else (valid_stat and f in sp['changes'][i])
                add(f+side,not conflict and ok,not conflict and overlay)
    def summarize(cols):
        return {k:{**v,'availableWithVerifiedOverlay':v['stored']+v['verifiedOverlay'],
            'missing':v['eligible']-v['stored']-v['verifiedOverlay'],
            'storedPct':round(100*v['stored']/v['eligible'],2) if v['eligible'] else None,
            'withVerifiedOverlayPct':round(100*(v['stored']+v['verifiedOverlay'])/v['eligible'],2) if v['eligible'] else None}
            for k,v in cols.items()}
    stages={}
    for name in ('hourlyMetadataRecovery','hourlyCrossMetadataRecovery'):
        raw=A['obj'](board.get(name));t=A['stamp'](raw.get('checkedAt'))
        counts=A['obj'](raw.get('appliedByField'))
        if raw.get('date')==day and t and t<=now and all(k in META and type(v) is int and v>=0 for k,v in counts.items()) and sum(counts.values())==raw.get('appliedCells'):
            stages[name]=dict(checkedAt=raw['checkedAt'],appliedCells=sum(counts.values()),appliedByField=counts)
    return dict(date=day,checkedAt=now.isoformat(),sourceAttemptedAt=board.get('attemptedAt'),
        inputRows=len(rows),evaluatedRows=evaluated,columns=summarize(total),
        byFixtureProvider={p:summarize(v) for p,v in sorted(groups.items())},
        freshness=dict(freshness),issues=dict(issues),recordedMetadataStages=stages,
        networkRequests=0,basis='Stored final snapshot plus exact recomputed persisted overlays; not live UI or a pre-refresh snapshot. Metadata stage counts are historical observations, not additional coverage.')

def append(history,report,now):
    # At most 168 UTC hours, replacement on repeated run in the same hour.
    hour=now.astimezone(dt.timezone.utc).strftime('%Y-%m-%dT%H:00Z')
    old={x['hour']:x for x in history if isinstance(x,dict) and isinstance(x.get('hour'),str) and x['hour']<=hour}
    old[hour]=dict(hour=hour,date=report['date'],checkedAt=report['checkedAt'],
        evaluatedRows=report['evaluatedRows'],columns=report['columns'],freshness=report['freshness'],
        issues=report['issues'],recordedMetadataStages=report['recordedMetadataStages'],
        fallbackRouting=report.get('fallbackRouting',{}))
    cutoff=(now-dt.timedelta(hours=167)).astimezone(dt.timezone.utc).strftime('%Y-%m-%dT%H:00Z')
    return [old[k] for k in sorted(old) if cutoff<=k<=hour][-168:]

def fallback_summary(health,now):
    check=A['obj'](health.get('latestCheck'));t=A['stamp'](check.get('checkedAt'))
    route=A['obj'](check.get('retainedFirstRouting'))
    raw=check.get('rawTargetMissingFields');remaining=check.get('targetMissingFields')
    removed=route.get('removedMissingFields')
    if not t or t>now or not all(type(v) is int and v>=0 for v in (raw,remaining,removed)) or raw!=remaining+removed:
        return {'status':'unavailable_or_inconsistent'}
    return {'status':'recorded','checkedAt':check['checkedAt'],
        'olderThanHour':now-t>dt.timedelta(hours=1),'rawMissingFields':raw,
        'remainingMissingFields':remaining,'removedMissingFields':removed,
        'basis':'Existing fallback demand counters, not measured API credit savings'}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--date')
    args=p.parse_args()
    now=dt.datetime.now(dt.timezone.utc)
    day=dt.date.fromisoformat(args.date).isoformat() if args.date else now.astimezone(A['TZ']).date().isoformat()
    board=A['read'](ROOT/'dist/sports-daily/football'/(day+'.json.gz'))
    formpath=ROOT/'dist/sports-detail/football/form'/(day+'.json.gz')
    form=A['read'](formpath) if formpath.exists() else {}
    report=measure(board,form,day,now)
    try:health=json.loads((ROOT/'data/football-data-recovery-health.json').read_text())
    except (OSError,ValueError):health={}
    report['fallbackRouting']=fallback_summary(A['obj'](health),now)
    path=ROOT/'dist/sports-detail/football/recovery-monitor.json'
    try:previous=json.loads(path.read_text())
    except (OSError,ValueError):previous={}
    report['history']=append(A['seq'](previous.get('history')),report,now)
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(report,ensure_ascii=False,separators=(',',':'))+'\n')
    tmp.replace(path)
    print('Football recovery monitor',json.dumps({'date':day,'evaluatedRows':report['evaluatedRows'],'issues':report['issues'],'networkRequests':0}),flush=True)

if __name__=='__main__':main()
