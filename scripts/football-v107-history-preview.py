"""Read-only audit of historical windows against the canonical archive."""
import argparse
import collections
import datetime as dt
import gzip
import json
import pathlib
import runpy

ROOT = pathlib.Path(__file__).resolve().parents[1]
H = runpy.run_path(str(ROOT/'scripts/football-history-windows.py'))
A = runpy.run_path(str(ROOT/'scripts/football-v913-column-audit.py'))

def audit(rows, forms, archive, day, now):
    ids = collections.Counter(r['id'] for r in rows if isinstance(r,dict)
        and A['text'](r.get('id')))
    index = H['Archive'](archive)
    # Only archive-accepted fixtures may independently corroborate team keys.
    witnesses = collections.defaultdict(set)
    for r in archive:
        if isinstance(r,dict) and isinstance(r.get('id'),str) and r['id'] in index.accepted_ids and r['date'] < day:
            for side in ('a','b'):
                k = r.get(side+'Key')
                raw = r.get(side+'Id')
                if H['valid_key'](k) and raw is not None and A['text'](r.get('provider')):
                    witnesses[(r['provider'],str(raw),r.get('gender') or '')].add(k)
    counts = collections.defaultdict(collections.Counter)
    excluded = collections.Counter()
    scoped_counts=collections.defaultdict(collections.Counter)
    scoped_eligible=0
    for r in rows:
        if not isinstance(r,dict) or not A['text'](r.get('id')) or ids[r['id']]!=1 or r.get('date')!=day or r.get('sourceConflicts') or r.get('supplemental') or r.get('kickoffConfirmed') is False:
            excluded['invalidFixture']+=1
            continue
        scoped_eligible+=1
        f = A['obj'](forms.get(r['id']))
        pair = f.get('keys')
        team_ids = [r.get('aId'),r.get('bId')]
        if (not A['stamp'](r.get('start')) or f.get('start')!=r.get('start')
                or f.get('ids')!=team_ids or not isinstance(pair,list) or len(pair)!=2
                or any(not H['valid_key'](k) for k in pair) or pair[0]==pair[1]):
            excluded['unboundForm']+=1
            continue
        if any(witnesses.get((r.get('provider'),str(raw),r.get('gender') or ''),set())!={k}
               for raw,k in zip(team_ids,pair)):
            excluded['unconfirmedArchiveIdentity']+=1
            continue
        scoped=index.project_bound_h2h(r,pair,day)
        if scoped:
            saved_scoped=A['obj'](f.get('footballH2HScopes'))
            bound=all(saved_scoped.get(k)==scoped[k] for k in ('basis','cutoffDate','provider','ids','keys','start','perspective'))
            for scope,windows in scoped['scopes'].items():
                for n,v in windows.items():
                    c=scoped_counts[scope+'.'+n]
                    c['bound']+=1
                    c['complete' if v.get('complete') is True else 'archiveAvailable' if n=='all' and v['played'] else 'partial' if v['played'] else 'empty']+=1
                    old=A['obj'](A['obj'](saved_scoped.get('scopes')).get(scope)).get(n) if bound else None
                    c['storedAgrees' if old==v else 'missingStored' if old is None else 'storedDisagrees']+=1
        projected=index.project(pair,day)
        saved=A['obj'](f.get('footballHistoryWindows'))
        saved_bound=saved.get('basis')==projected['basis'] and saved.get('cutoffDate')==day
        for scope,windows,old in [
            ('A.'+s,projected['teams'][0][s],A['obj'](A['getside'](saved.get('teams'),0).get(s))) for s in ('overall','home','away')
        ]+[
            ('B.'+s,projected['teams'][1][s],A['obj'](A['getside'](saved.get('teams'),1).get(s))) for s in ('overall','home','away')
        ]+[('h2h',projected['h2h'],A['obj'](saved.get('h2h')))]:
            for n in H['WINDOWS']:
                c=counts[scope+'.'+str(n)]
                sample=windows[str(n)]
                c['eligible']+=1
                c['complete' if sample['complete'] else 'partial' if sample['played'] else 'empty']+=1
                prior=old.get(str(n)) if saved_bound else None
                if prior==sample:c['storedAgrees']+=1
                elif prior is None:c['missingStored']+=1
                else:c['storedDisagrees']+=1
    scoped_report={}
    for scope in ('overall','home','away'):
        for n in (*map(str,H['WINDOWS']),'all'):
            key=scope+'.'+n;c=scoped_counts[key]
            available=c['archiveAvailable'] if n=='all' else c['complete']
            scoped_report[key]=dict(c,eligible=scoped_eligible,unbound=scoped_eligible-c['bound'],
                archiveCoveragePct=round(100*available/scoped_eligible,2) if scoped_eligible else None,
                archiveMissingTo90=max(0,(9*scoped_eligible+9)//10-available) if scoped_eligible else None)
    return dict(h2hScopes=scoped_report,date=day,checkedAt=now.isoformat(),inputRows=len(rows),excluded=dict(excluded),
        archiveIntegrity=dict(index.integrity),windows=dict(sorted(counts.items())),
        apiRequests=0,writes=0,advisoryOnly=True,
        basis='Accepted archive records before fixture date; ordered form IDs and independently corroborated archive keys required. Partial samples are not complete windows.')

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--date',required=True)
    day=dt.date.fromisoformat(p.parse_args().date).isoformat()
    def read(path):return json.loads(gzip.decompress(path.read_bytes()))
    board=read(ROOT/'dist/sports-daily/football'/(day+'.json.gz'))
    history=read(ROOT/'dist/sports-detail/football/history.json.gz')
    if board.get('sport')!='football' or board.get('date')!=day or history.get('sport')!='football':
        raise ValueError('Document identity mismatch')
    path=ROOT/'dist/sports-detail/football/form'/(day+'.json.gz')
    forms=read(path).get('matches',{}) if path.exists() else {}
    print(json.dumps(audit(board['matches'],forms,history['matches'],day,dt.datetime.now(A['TZ'])),ensure_ascii=False))

if __name__=='__main__':main()
