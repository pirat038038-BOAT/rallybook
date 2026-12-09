"""Offline missing-only league statistics preview using validated retained tables."""
import argparse
import collections
import datetime as dt
import json
import pathlib
import runpy

ROOT = pathlib.Path(__file__).resolve().parents[1]
P = runpy.run_path(str(ROOT / 'scripts/football-v932-projected-coverage.py'))
A = P['A']
FIELDS = ('points', 'played', 'wins', 'draws', 'losses')

def value(s, field):
    overall = A['obj'](A['obj'](s.get('views')).get('overall'))
    return overall.get(field) if overall.get(field) is not None else s.get(field)

def valid(v, field):
    return type(v) is int and (field == 'points' or v >= 0)

def preview(rows, form, day, now):
    ids = collections.Counter(r['id'] for r in rows
        if isinstance(r, dict) and A['text'](r.get('id')))
    eligible = [r for r in rows if isinstance(r, dict)
        and A['text'](r.get('id')) and ids[r['id']] == 1
        and r.get('date') == day and not r.get('sourceConflicts')
        and not r.get('supplemental') and r.get('kickoffConfirmed') is not False]
    # Validate the full retained pair independently of existing completeness.
    probes = [{**r, 'standings': [None, None]} for r in eligible]
    projected, stats = P['project'](probes, form, day, now)
    coverage = {f+s:dict(eligible=len(eligible),before=0,after=0)
                for f in FIELDS for s in ('A','B')}
    proposals = []
    for old, new in zip(eligible, projected):
        sides = [A['getside'](old.get('standings'), i) for i in range(2)]
        candidates = [A['getside'](new.get('standings'), i) for i in range(2)]
        compatible = all(c.get('provider') == 'SportAPI.ai'
            and all(s.get(k) is None or s[k] == c.get(k)
                    for k in ('provider','scope','season','checkedAt'))
            and all(value(s,k) is None or value(s,k) == c.get(k)
                    for k in ('rank',)+FIELDS)
            for s,c in zip(sides,candidates))
        for i, side in enumerate(('A','B')):
            s,c = sides[i],candidates[i]
            for f in FIELDS:
                oldv = value(s,f)
                before = valid(oldv,f)
                accepted = compatible and oldv is None and valid(c.get(f),f)
                if accepted:
                    proposals.append(dict(matchId=old['id'],side=side,field=f,value=c[f],
                        evidence={k:c.get(k) for k in ('provider','source','scope','season','checkedAt')},
                        binding=P['B']['binding'](old)))
                coverage[f+side]['before'] += int(before)
                coverage[f+side]['after'] += int(before or accepted)
    return dict(date=day,checkedAt=now.isoformat(),inputRows=len(rows),
        evaluatedRows=len(eligible),coverage=coverage,proposals=proposals,
        proposedCells=len(proposals),validation=stats,apiRequests=0,writes=0,
        advisoryOnly=True,unsupportedFields=['goalsFor','goalsAgainst','goalDifference'])

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--date',required=True)
    day = dt.date.fromisoformat(p.parse_args().date).isoformat()
    board = A['read'](ROOT/'dist/sports-daily/football'/(day+'.json.gz'))
    if board.get('sport')!='football' or board.get('date')!=day:
        raise ValueError('Board identity mismatch')
    path = ROOT/'dist/sports-detail/football/form'/(day+'.json.gz')
    form = A['read'](path) if path.exists() else {}
    print(json.dumps(preview(board['matches'],form,day,dt.datetime.now(A['TZ'])),ensure_ascii=False))

if __name__=='__main__':main()
