"""Summarize actual retained coverage and diagnose date mismatches without changing records."""
import argparse
import collections
import datetime as dt
import json
import pathlib
import runpy

ROOT=pathlib.Path(__file__).resolve().parents[1]
V=runpy.run_path(str(ROOT/'scripts/football-v1010-system-validation.py'))
A=V['A']
G=runpy.run_path(str(ROOT/'scripts/football-v10103-goal-recovery.py'))

def digest(report,board,history):
    if report['date']!=board.get('date'):
        raise ValueError('Report date mismatch')
    counts=collections.Counter(r.get('id') for r in history['matches'] if isinstance(r,dict) and A['text'](r.get('id')))
    targets={r['id']:r for r in history['matches'] if isinstance(r,dict) and A['text'](r.get('id')) and counts[r['id']]==1}
    ids=collections.Counter(r.get('id') for r in board['matches'] if isinstance(r,dict) and A['text'](r.get('id')))
    mismatches=[]
    for r in board['matches']:
        if not isinstance(r,dict) or not A['text'](r.get('id')) or ids[r['id']]!=1 or r.get('date')!=report['date'] or r.get('supplemental'):
            continue
        mid=r['id'];target=targets.get(mid)
        if history['lookup'].get(mid)!=mid or not target or target.get('date')==r['date']:continue
        a=A['stamp'](r.get('checkedAt'));b=A['stamp'](target.get('checkedAt'))
        same_teams=all(r.get(k) is not None and r.get(k)==target.get(k) for k in ('provider','aId','bId'))
        x=A['stamp'](r.get('start'));y=A['stamp'](target.get('start'))
        mismatches.append(dict(matchId=mid,provider=r.get('provider'),dailyDate=r['date'],
            detailDate=target.get('date'),dailyStart=r.get('start'),detailStart=target.get('start'),
            dailyCheckedAt=r.get('checkedAt'),detailCheckedAt=target.get('checkedAt'),
            sameOrderedNativeTeams=same_teams,
            sameKickoffInstant=bool(x and y and x==y),
            detailNewer=bool(a and b and b>a),
            review='possible_reschedule_requires_evidence' if same_teams and x and y and x!=y and a and b and b>a else 'date_identity_requires_review'))
    if len(mismatches)!=report['structuralIssues'].get('directDetailDateMismatch',0):
        raise ValueError('Mismatch diagnostics do not reconcile')
    # Keep the historical 16-column baseline comparable. Goals are measured separately.
    goal_cols={f+side:dict(eligible=0,stored=0) for f in G['CHECK_FIELDS'] for side in ('A','B')}
    for row in board['matches']:
        if not isinstance(row,dict) or not A['text'](row.get('id')) or ids[row['id']]!=1 or row.get('date')!=report['date'] or row.get('supplemental'):
            continue
        for i,side in enumerate(('A','B')):
            values={} if row.get('sourceConflicts') else G['stored_values'](A['getside'](row.get('standings'),i))
            for f in G['CHECK_FIELDS']:
                goal_cols[f+side]['eligible']+=1
                goal_cols[f+side]['stored']+=int(f in values)
    for v in goal_cols.values():
        v['missing']=v['eligible']-v['stored']
        v['storedPct']=round(100*v['stored']/v['eligible'],2) if v['eligible'] else None
    cols=report['recovery']['columns']
    def totals(values):
        n=sum(v['eligible'] for v in values);stored=sum(v['stored'] for v in values);overlay=sum(v['verifiedOverlay'] for v in values)
        return dict(eligible=n,stored=stored,verifiedOverlay=overlay,missing=n-stored-overlay,
            storedPct=round(100*stored/n,2) if n else None,
            withVerifiedOverlayPct=round(100*(stored+overlay)/n,2) if n else None)
    market=report.get('market')
    markets={}
    if market is not None:
        for k,v in market['overall']['markets'].items():
            n=v['activeEligible']
            markets[k]=dict(activeEligible=n,recorded=v['unionRecorded'],fresh=v['unionFresh'],
                recordedPct=round(100*v['unionRecorded']/n,2) if n else None,
                freshPct=round(100*v['unionFresh']/n,2) if n else None,
                measurement=v['measurement'])
    return dict(date=report['date'],checkedAt=report['checkedAt'],inputRows=report['inputRows'],
        canonicalRows=report['canonicalRows'],resolvedDetailTargets=report['resolvedDetailTargets'],
        exactFormBindings=report['exactFormBindings'],structuralPass=report['structuralPass'],
        structuralIssues=report['structuralIssues'],directDateMismatchReview=mismatches,
        recovery16=totals(list(cols.values())),recoveryColumns=cols,
        storedGoalColumns=goal_cols,
        byFixtureProvider={p:totals(list(v.values())) for p,v in report['recovery']['byFixtureProvider'].items()},
        storedColumnGaps=sorted((dict(column=k,**v) for k,v in report['storedColumns'].items() if v['missing']),key=lambda x:(-x['missing'],x['column'])),
        marketStatus=report['marketStatus'],markets=markets,networkRequests=0,
        basis='Retained snapshot counts, not live coverage. Date mismatch hypotheses require independent evidence; no dates are changed.')

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--date',required=True)
    day=dt.date.fromisoformat(p.parse_args().date).isoformat()
    d=ROOT/'dist';now=dt.datetime.now(dt.timezone.utc)
    b=A['read'](d/'sports-daily/football'/(day+'.json.gz'))
    h=A['read'](d/'sports-detail/football/history.json.gz')
    fp=d/'sports-detail/football/form'/(day+'.json.gz');op=d/'odds-history/football'/(day+'.json.gz')
    r=V['validate'](b,A['read'](fp) if fp.exists() else {},h,A['read'](op) if op.exists() else None,day,now)
    print(json.dumps(digest(r,b,h),ensure_ascii=False))
if __name__=='__main__':main()
