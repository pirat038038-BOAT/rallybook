"""Read the current Bangkok fixture source and audit its own field coverage."""
import datetime as dt
import gzip
import json
import math
import os
from pathlib import Path
import runpy
import sys
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
worker = runpy.run_path(str(ROOT/'scripts/tennis-workers-sidecar.py'))
TZ, ORIGIN = worker['TZ'], worker['ORIGIN']
inspect = runpy.run_path(str(ROOT/'scripts/check-tennis-daily-watchdog.py'))['inspect']


def public(path):
    url = ORIGIN + path
    req = urllib.request.Request(url,headers={'Accept-Encoding':'identity','Cache-Control':'no-cache',
                                              'User-Agent':'Rallybook-Release-Check/1'})
    with urllib.request.urlopen(req,timeout=20) as r:
        if r.url != url or r.status != 200:
            raise ValueError('Unexpected public asset')
        return r.read(8_000_000)


def audit(doc, now, release=None):
    day = now.astimezone(TZ).date().isoformat()
    stamp = doc['checkedAt']
    rows = doc['matches']
    stamp_day = worker['clock'](stamp).astimezone(TZ).date().isoformat()
    index = dict(verifiedThrough=stamp_day,lastSuccessAt=stamp,dates={doc['date']:dict(matches=len(rows))})
    if release is not None:
        data = release.get('tennisLiveSupplement') or {}
        if (release.get('status')!='served' or release.get('engine')!='github-actions'
                or data.get('path')!=worker['PREFIX']+day+'.json.gz'
                or any(data.get(k)!=doc[k] for k in ('scope','provider','date','checkedAt'))
                or type(data.get('matches')) is not int or data['matches']!=len(rows)):
            raise ValueError('Workers release and fixture board disagree')
    columns = {}
    def field(name, valid, applies=lambda row:True):
        eligible = [r for r in rows if applies(r)]
        n = len(eligible)
        known = sum(bool(valid(r)) for r in eligible)
        columns[name] = dict(known=known, eligible=n, pct=round(100*known/n,2) if n else None,
                             shortfall90=max(0,math.ceil(n*.9)-known),
                             state='not_applicable' if not n else 'met' if known*10>=9*n else 'below_target')
    for k in ('id','date','time','competition','a','b','gender','provider','checkedAt','country','prize'):
        field(k,lambda r: r.get(k) and not str(r[k]).startswith('ยังไม่'))
    field('status',lambda r:r['status']!='unconfirmed')
    field('round',lambda r:r.get('roundCode') or r.get('roundLabel'))
    for k in ('draw','tier','surface','indoor'):
        field(k,lambda r:r.get(k) is not None or r.get('matchFields',{}).get(k) is not None)
    for i, side in enumerate(('A','B')):
        field('rank'+side,lambda r:r.get('matchFields',{}).get('ranks',[None,None])[i])
        # This feed does not supply prices. Audit the separate MoviOdds board independently.
        field('price'+side,lambda r:False)
    field('setScores',lambda r:r.get('finalResult') or r.get('liveSnapshot'),
          lambda r:r['status'] in ('completed','live'))
    field('winner',lambda r:r.get('finalResult'),lambda r:r['status']=='completed')
    current = dict(date=doc['date'],state='checked',matches=len(rows),columns=columns,
                   dataQualityVerification={'state':'valid'})
    result = inspect(index,dict(date=doc['date'],auditState='checked',generatedAt=now.isoformat(),
                                fixtureSourceUpdatedAt=stamp,days=[current]),now)
    return dict(result,provider=doc['provider'],columns=columns,sourceCheckedAt=stamp,
                scope='LiveTennisAPI raw fixture evidence before local profile and odds enrichment')


def odds(doc, now):
    day = now.astimezone(TZ).date().isoformat()
    rows = doc['matches']
    if doc['date']!=day or doc['sport']!='tennis' or doc.get('supplementalOnly') is not True or not isinstance(rows,list):
        raise ValueError('Wrong MoviOdds day or scope')
    observed = worker['clock'](doc['checkedAt'])
    seen = set()
    priced = fresh = 0
    for r in rows:
        if (r['provider']!='MoviOdds' or r['date']!=day or not r['id'] or r['id'] in seen
                or worker['clock'](r['start']).astimezone(TZ).date().isoformat()!=day):
            raise ValueError('Invalid MoviOdds fixture identity')
        seen.add(r['id'])
        q = r.get('priceInfo') or {}
        if not q:
            continue
        sides = q['sides']
        if (q.get('market')!='match_winner' or q.get('provider')!='MoviOdds' or q.get('sameBookmaker') is not True
                or len(sides)!=2 or not sides[0].get('bookmaker') or sides[0]['bookmaker']!=sides[1].get('bookmaker')
                or not all(type(s['price']) in (int,float) and math.isfinite(s['price']) and s['price']>1 for s in sides)
                or [s['price'] for s in sides]!=r.get('prices')):
            raise ValueError('Inconsistent MoviOdds prices')
        priced += 1
        if q.get('quotedAt') and dt.timedelta()<=now-worker['clock'](q['quotedAt'])<=dt.timedelta(hours=1):
            fresh += 1
    return dict(provider='MoviOdds',date=day,matches=len(rows),storedPairs=priced,freshPairs=fresh,
                status='ok' if dt.timedelta()<=now-observed<=dt.timedelta(hours=1) else 'error',checkedAt=doc['checkedAt'])


def main():
    now = dt.datetime.now(TZ)
    day = now.date().isoformat()
    if '--odds' in sys.argv:
        result = odds(json.loads(gzip.decompress(public('/api/data/moviodds-daily/tennis/'+day+'.json.gz'))), now)
    else:
        path = worker['PREFIX']+day+'.json.gz'
        remote = '--public' in sys.argv
        raw = public('/api/data/'+path) if remote else (ROOT/'dist'/path).read_bytes()
        doc = worker['validate'](raw,day)
        release = json.loads(public('/api/updates/status')) if remote else None
        result = audit(doc,now,release)
        if remote:
            saved = ROOT/'dist'/path
            if saved.exists():
                local = worker['validate'](saved.read_bytes(),day)
                if worker['clock'](local['checkedAt'])>worker['clock'](doc['checkedAt']):
                    print('::warning::A newer saved tennis board is awaiting publication')
                elif local['checkedAt']==doc['checkedAt'] and local!=doc:
                    raise ValueError('Published content changed at the same timestamp')
    print(json.dumps(result,ensure_ascii=False,indent=2))
    if os.getenv('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'],'a') as f:
            print('###',result['provider'],day,result['status'],file=f)
            if 'columns' in result:
                print(result['scope'], '\n\n| Field | Available | Eligible |\n|---|---:|---:|',file=f)
                for name,c in result['columns'].items():
                    print(f"| {name} | {c['known']} | {c['eligible']} |",file=f)
            else:
                print('Fresh pairs / stored pairs / fixtures',result['freshPairs'],result['storedPairs'],result['matches'],file=f)
    return int(result['status']=='error')


if __name__=='__main__':
    sys.exit(main())
