"""Read-only fallback plan; never reserve quota, request APIs or publish changes."""
import argparse
import collections
import datetime as dt
import json
import pathlib
import runpy

ROOT = pathlib.Path(__file__).resolve().parents[1]
T = runpy.run_path(str(ROOT/'scripts/football-v102-recovery-preview.py'))
C = runpy.run_path(str(ROOT/'scripts/football-v103-cross-source-preview.py'))
S = runpy.run_path(str(ROOT/'scripts/football-v105-stat-preview.py'))
F = runpy.run_path(str(ROOT/'scripts/football-data-free-recovery.py'))
A = T['A']

def plan(rows, form, day, now):
    types = T['preview'](rows,day,now)
    cross = C['preview'](rows,day,now)
    stats = S['preview'](rows,form,day,now)
    retained = collections.defaultdict(set)
    for p in types['changes']+cross['changes']:
        retained[p['matchId']].add(p['field'])
    for p in stats['proposals']:
        retained[p['matchId']].add(p['field']+p['side'])
    ids = collections.Counter(r['id'] for r in rows if isinstance(r,dict)
        and A['text'](r.get('id')))
    groups = collections.defaultdict(lambda:dict(fixtures=0,missingCells=0))
    unresolved = collections.Counter()
    for r in rows:
        if not isinstance(r,dict) or not A['text'](r.get('id')) or ids[r['id']]!=1 or r.get('date')!=day or r.get('supplemental') or r.get('sourceConflicts') or r.get('kickoffConfirmed') is False:
            continue
        kick=A['stamp'](r.get('start'))
        if not kick or kick.astimezone(A['TZ']).date().isoformat()!=day:
            continue
        if not ((r.get('status')=='scheduled' and kick>now)
                or (r.get('status')=='live' and dt.timedelta(0)<=now-kick<=dt.timedelta(hours=4))):
            continue
        missing = []
        for i,side in enumerate(('A','B')):
            st=A['getside'](r.get('standings'),i)
            for field in ('points','wins','draws','losses'):
                v=S['value'](st,field)
                if not S['valid'](v,field) and field+side not in retained[r['id']]:
                    missing.append(field+side)
        # Rank gaps are intentionally kept out of this estimate: the separate
        # rank preview has different compatibility rules and must not be mixed.
        if not missing:
            continue
        target=F['target'](r)
        if not target:
            unresolved[F['exclusion_reason'](r)]+=len(missing)
            continue
        key=target
        groups[key]['fixtures']+=1
        groups[key]['missingCells']+=len(missing)
    queue=[dict(feed=k[0],seasonYear=k[1],provider='Football-Data.org',
                **v,requiresExistingQuotaAndPublicationGates=True)
           for k,v in groups.items()]
    queue.sort(key=lambda x:(-x['missingCells'],-x['fixtures'],x['feed'],x['seasonYear']))
    return dict(date=day,checkedAt=now.isoformat(),inputRows=len(rows),
        retainedCandidates=sum(map(len,retained.values())),
        retainedByStage={'metadataType':types['proposedCells'],
            'crossSourceMetadata':cross['proposedCells'],'leagueStatistics':stats['proposedCells']},
        roundConflictIds=cross['roundConflictIds'],fallbackQueue=queue,
        unresolvedCellsByReason=dict(unresolved),apiRequests=0,writes=0,
        advisoryOnly=True,basis='Retained proposals first; remaining active points/WDL gaps grouped by existing Football-Data.org target rules. Not provider availability, quota reservation, or authorization. Rank, odds and historical gaps excluded from this queue.')

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--date',required=True)
    day=dt.date.fromisoformat(p.parse_args().date).isoformat()
    board=A['read'](ROOT/'dist/sports-daily/football'/(day+'.json.gz'))
    if board.get('sport')!='football' or board.get('date')!=day:
        raise ValueError('Board identity mismatch')
    path=ROOT/'dist/sports-detail/football/form'/(day+'.json.gz')
    form=A['read'](path) if path.exists() else {}
    print(json.dumps(plan(board['matches'],form,day,dt.datetime.now(A['TZ'])),ensure_ascii=False))

if __name__=='__main__':main()
