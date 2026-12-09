"""Read-only retained market coverage audit by competition and provider."""
import argparse
import collections
import datetime as dt
import gzip
import json
import pathlib
import runpy

ROOT = pathlib.Path(__file__).resolve().parents[1]
P = runpy.run_path(str(ROOT / 'scripts/football-v955-provider-coverage.py'))

def audit(rows, records, day, now):
    ids = collections.Counter(r['id'] for r in rows if isinstance(r,dict)
        and isinstance(r.get('id'),str) and r['id'].strip())
    scopes = collections.defaultdict(list)
    indexed = collections.defaultdict(list)
    for r in rows:
        if not isinstance(r,dict) or not isinstance(r.get('id'),str) or ids[r['id']] != 1:
            continue
        scope = tuple(r[k].strip() if isinstance(r.get(k),str) and r[k].strip()
                      else 'unknown' for k in ('country','competition','gender'))
        scopes[scope].append(r)
    for q in records:
        if isinstance(q,dict) and isinstance(q.get('matchId'),str):
            indexed[q['matchId']].append(q)
    overall = P['compare'](rows,records,day,now)
    result = []
    for (country,league,gender), matches in sorted(scopes.items()):
        quotes = [q for r in matches for q in indexed[r['id']]]
        report = P['compare'](matches,quotes,day,now)
        n = report['activeEligible']
        if not n:
            continue
        markets = {}
        for k,m in report['markets'].items():
            markets[k] = dict(m, recordedPct=round(100*m['unionRecorded']/n,2),
                freshPct=round(100*m['unionFresh']/n,2),
                staleComplete=m['unionRecorded']-m['unionFresh'])
        result.append(dict(country=country,competition=league,gender=gender,
                           activeEligible=n,markets=markets))
    if sum(r['activeEligible'] for r in result) != overall['activeEligible']:
        raise ValueError('Active denominator mismatch')
    for k,m in overall['markets'].items():
        for field in ('unionRecorded','unionFresh'):
            if sum(r['markets'][k][field] for r in result) != m[field]:
                raise ValueError('Scope count mismatch: '+k+' '+field)
    return dict(date=day,checkedAt=now.isoformat(),overall=overall,
        scopes=result,apiRequests=0,writes=0,advisoryOnly=True,
        basis='Retained observations only; correct score is presence only. Not live availability.')

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--date',required=True)
    day=dt.date.fromisoformat(p.parse_args().date).isoformat()
    def read(path):return json.loads(gzip.decompress(path.read_bytes()))
    board=read(ROOT/'dist/sports-daily/football'/(day+'.json.gz'))
    history=read(ROOT/'dist/odds-history/football'/(day+'.json.gz'))
    if any(d.get('sport')!='football' or d.get('date')!=day for d in (board,history)):
        raise ValueError('Document identity mismatch')
    print(json.dumps(audit(board['matches'],history['records'],day,dt.datetime.now(P['TZ'])),ensure_ascii=False))

if __name__=='__main__':main()
