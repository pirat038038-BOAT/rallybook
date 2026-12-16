"""Read-only per-league daily odds coverage, using existing validation helpers."""
import collections
import datetime as dt
import json
import pathlib
import runpy

ROOT = pathlib.Path(__file__).resolve().parents[1]
V = runpy.run_path(str(ROOT / 'scripts/football-v101093-recovery-verification.py'))
A = V['A']
FIELDS = ('1X2', 'doubleChanceQuote', 'asianHandicapQuote', 'goalsTotalQuote')
MARKETS = {'doubleChanceQuote': ('1X','12','X2'), 'asianHandicapQuote': ('A','B'), 'goalsTotalQuote': ('Over','Under')}

def classify(row, now):
    cells, issues, fresh, _ = V['cell_values'](row, now)
    result = {}
    for field in FIELDS:
        q = A['obj'](row.get('priceInfo' if field == '1X2' else field))
        keys = ('priceA','priceX','priceB') if field == '1X2' else (field,)
        present = all(cells.get(k) is not None for k in keys)
        binding = q.get('rowBinding' if field == '1X2' else 'dailyBinding')
        binding_ok = binding is None or (isinstance(binding,dict) and all(binding.get(k)==row.get(k) for k in ('id','aId','bId','start')) and ('provider' not in binding or binding['provider']==row.get('provider')))
        line_ok = field in ('1X2','doubleChanceQuote') or (A['number'](q.get('line')) and (field!='goalsTotalQuote' or q['line']>=0))
        valid = present and binding_ok and line_ok and (field=='1X2' or A['text'](q.get('bookmaker')))
        result[field] = 'fresh' if valid and all(k in fresh for k in keys) else 'stored_not_fresh' if valid else 'invalid' if present else 'missing'
    return result

def audit(board, day, now):
    if board.get('sport')!='football' or board.get('date')!=day or not isinstance(board.get('matches'),list):
        raise ValueError('Invalid football board')
    rows = [r for r in board['matches'] if isinstance(r,dict)]
    ids = collections.Counter(r.get('id') for r in rows if isinstance(r.get('id'),str))
    groups = collections.defaultdict(lambda: {f:collections.Counter() for f in FIELDS})
    excluded = collections.Counter()
    for row in rows:
        if row.get('status') not in ('scheduled','live'):
            excluded['not_active']+=1;continue
        mid=row.get('id')
        if not isinstance(mid,str) or not mid.strip() or ids[mid]!=1 or row.get('sourceConflicts') or row.get('supplemental') or row.get('date')!=day:
            excluded['identity_review']+=1;continue
        key=tuple(str(row.get(k) or 'unknown') for k in ('country','competition','gender'))
        for f,state in classify(row,now).items():
            groups[key][f][state]+=1
    def metrics(c):
        n=sum(c.values())
        return {**{k:c[k] for k in ('fresh','stored_not_fresh','invalid','missing')},'eligible':n,'freshPct':round(100*c['fresh']/n,2) if n else None,'storedPct':round(100*(c['fresh']+c['stored_not_fresh'])/n,2) if n else None,'targetPct':90}
    total={f:collections.Counter() for f in FIELDS}
    out=[]
    for key,g in sorted(groups.items()):
        for f,c in g.items():total[f].update(c)
        out.append(dict(zip(('country','competition','gender'),key),markets={f:metrics(c) for f,c in g.items()}))
    return {'date':day,'inputRows':len(board['matches']),'excluded':dict(excluded),'leagueGroups':len(out),'totals':{f:metrics(c) for f,c in total.items()},'leagues':out}

def main():
    now=dt.datetime.now(dt.timezone.utc)
    days=[]
    for offset in range(3):
        day=(now.astimezone(A['TZ']).date()+dt.timedelta(days=offset)).isoformat()
        p=ROOT/'dist/sports-daily/football'/(day+'.json.gz')
        try:days.append(audit(A['read'](p),day,now))
        except (OSError,ValueError,TypeError,KeyError,EOFError):days.append({'date':day,'status':'snapshot_unavailable_or_invalid'})
    print(json.dumps({'checkedAt':now.isoformat(),'scope':'Active daily rows, raw competition labels; aliases may remain; freshness is stored observation age, not live provider verification','networkRequests':0,'days':days},ensure_ascii=False,indent=2))

if __name__=='__main__':main()
