"""Read-only measurement of recovery on an actual retained daily board."""
import datetime as dt,gzip,json,pathlib,runpy,collections,argparse
ROOT=pathlib.Path(__file__).resolve().parents[1]
M=runpy.run_path(str(ROOT/'scripts/football-daily-field-recovery.py'))
p=argparse.ArgumentParser();p.add_argument('--date',required=True);a=p.parse_args()
day=dt.date.fromisoformat(a.date).isoformat()
doc=json.loads(gzip.decompress((ROOT/'dist/sports-daily/football'/(day+'.json.gz')).read_bytes()))
assert doc['sport']=='football' and doc['date']==day
now=dt.datetime.now(dt.timezone.utc)
ids=collections.Counter(r['id'] for r in doc['matches'])
rows=[r for r in doc['matches'] if ids[r['id']]==1 and r.get('date')==day and not r.get('supplemental') and not r.get('sourceConflicts')]
def coverage():
    return {k:sum(r.get(k) in vals for r in rows) for k,vals in [('gender',('men','women','mixed')),('discipline',('teams',))]}
before=coverage();scopes=collections.Counter()
for r in rows:
    old=r.get('gender')
    M['recover_verified_competition_type'](r,now)
    if not old and r.get('gender')=='men':scopes[r['fieldEvidence']['gender']['leagueCode']]+=1
after=coverage()
print(json.dumps(dict(date=day,checkedAt=now.isoformat(),inputRows=len(doc['matches']),eligibleRows=len(rows),before=before,after=after,newGenderScopes=dict(scopes),networkRequests=0,mode='in_memory_only'),ensure_ascii=False))
