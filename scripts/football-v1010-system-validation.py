"""Offline end-to-end retained football validation; coverage gaps are not structural failures."""
import argparse
import collections
import datetime as dt
import json
import pathlib
import runpy

ROOT=pathlib.Path(__file__).resolve().parents[1]
R=runpy.run_path(str(ROOT/'scripts/football-v1096-recovery-monitor.py'))
A=R['A']
H=runpy.run_path(str(ROOT/'scripts/football-v107-history-preview.py'))
M=runpy.run_path(str(ROOT/'scripts/football-v106-market-scope-audit.py'))

def validate(board,form,history,odds,day,now):
    if board.get('sport')!='football' or board.get('date')!=day or history.get('sport')!='football':
        raise ValueError('Document identity mismatch')
    if odds is not None and (odds.get('sport')!='football' or odds.get('date')!=day):
        raise ValueError('Odds document identity mismatch')
    rows=board['matches'];archive=history['matches'];lookup=history['lookup']
    if not isinstance(rows,list) or not isinstance(archive,list) or not isinstance(lookup,dict):
        raise ValueError('Invalid document shape')
    forms=A['obj'](form.get('matches'))
    ids=collections.Counter(r['id'] for r in rows if isinstance(r,dict) and A['text'](r.get('id')))
    valid=[r for r in rows if isinstance(r,dict) and A['text'](r.get('id')) and ids[r['id']]==1 and r.get('date')==day and not r.get('supplemental')]
    counts=collections.Counter(r['id'] for r in archive if isinstance(r,dict) and A['text'](r.get('id')))
    by_id={r['id']:r for r in archive if isinstance(r,dict) and A['text'](r.get('id')) and counts[r['id']]==1}
    structural=collections.Counter()
    if len(valid)!=len(rows):structural['excludedCanonicalRows']=len(rows)-len(valid)
    bound=0;routes=0
    for row in valid:
        mid=row['id'];target=lookup.get(mid)
        if not isinstance(target,str) or target not in by_id:
            structural['unresolvedDetailTarget']+=1
        elif target==mid and by_id[target].get('date')!=day:
            structural['directDetailDateMismatch']+=1
        else:routes+=1
        f=A['obj'](forms.get(mid));team_ids=[row.get('aId'),row.get('bId')]
        if f and f.get('ids')==team_ids and f.get('start')==row.get('start') and A['stamp'](row.get('start')) and all(A['text'](v) or type(v) is int and v>0 for v in team_ids) and team_ids[0]!=team_ids[1]:
            bound+=1
    recovery=R['measure'](board,form,day,now)
    canonical=A['measure'](rows,forms,day,now)
    if not len(valid)==recovery['evaluatedRows']==canonical['evaluatedRows']:
        structural['denominatorMismatch']+=1
    for k,v in recovery['columns'].items():
        if v['eligible']!=len(valid) or v['stored']+v['verifiedOverlay']+v['missing']!=v['eligible'] or min(v['stored'],v['verifiedOverlay'],v['missing'])<0:
            structural['recoveryCountMismatch']+=1
        for field in ('eligible','stored','verifiedOverlay','missing'):
            if sum(p[k][field] for p in recovery['byFixtureProvider'].values())!=v[field]:
                structural['providerCountMismatch']+=1
    if recovery['issues'].get('overlayRejectedRows'):
        structural['rejectedRecoveryOverlays']=recovery['issues']['overlayRejectedRows']
    historical=H['audit'](rows,forms,archive,day,now)
    for v in historical['windows'].values():
        if v['eligible']!=sum(v.get(k,0) for k in ('complete','partial','empty')) or v['eligible']!=sum(v.get(k,0) for k in ('storedAgrees','missingStored','storedDisagrees')):
            structural['historyCountMismatch']+=1
    market=M['audit'](rows,odds['records'],day,now) if odds is not None else None
    gaps=sorted((dict(column=k,**v) for k,v in recovery['columns'].items() if v['missing']),key=lambda x:(-x['missing'],x['column']))
    return dict(date=day,checkedAt=now.isoformat(),inputRows=len(rows),canonicalRows=len(valid),
        resolvedDetailTargets=routes,exactFormBindings=bound,unboundFormRows=len(valid)-bound,
        structuralIssues=dict(structural),structuralPass=not structural,
        recovery=recovery,storedColumns=canonical['columns'],recoveryGapPriorities=gaps,
        historical=historical,market=market,marketStatus='measured' if market is not None else 'archive_missing',
        networkRequests=0,canonicalWrites=0,
        basis='Retained files only. Form/coverage gaps are reported separately from structural issues. No live browser, provider connectivity, pre-refresh loss or actual API credit savings measured.')

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--date',required=True)
    args=p.parse_args();day=dt.date.fromisoformat(args.date).isoformat()
    now=dt.datetime.now(dt.timezone.utc);d=ROOT/'dist'
    board=A['read'](d/'sports-daily/football'/(day+'.json.gz'))
    history=A['read'](d/'sports-detail/football/history.json.gz')
    fp=d/'sports-detail/football/form'/(day+'.json.gz')
    op=d/'odds-history/football'/(day+'.json.gz')
    result=validate(board,A['read'](fp) if fp.exists() else {},history,A['read'](op) if op.exists() else None,day,now)
    print(json.dumps(result,ensure_ascii=False))

if __name__=='__main__':main()
