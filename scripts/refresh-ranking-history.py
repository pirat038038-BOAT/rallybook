"""Fetch the provider's published calendar and fill missing complete year snapshots."""
import concurrent.futures,datetime as dt,gzip,json,pathlib,runpy
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1];D=ROOT/'dist';P=D/'daily/rankings/index.json'
def refresh():
 M=runpy.run_path(str(ROOT/'scripts/refresh-historical-rankings.py'));today=dt.datetime.now(ZoneInfo('Asia/Bangkok')).date();old=json.loads(P.read_text());calendar=M['publication_calendar']([today.year]);calendar['publications']={k:sorted(set(v)|set(old.get('publications',{}).get(k,[]))) for k,v in calendar['publications'].items()};sources={s['url']:s for s in old.get('sources',[])};sources.update({s['url']:s for s in calendar.get('sources',[])});calendar['sources']=list(sources.values());P.write_text(json.dumps(calendar,separators=(',',':')));jobs=[]
 for k,days in calendar['publications'].items():
  gender,discipline=k.split('-')
  for day in days:
   if day[:4]!=str(today.year):continue
   p=D/'daily/rankings'/(day+'-'+k+'.json.gz');complete=p.exists() and json.loads(gzip.decompress(p.read_bytes())).get('complete')
   if not complete:jobs.append((day,gender,discipline))
 errors=[]
 with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
  for result in pool.map(M['publication'],jobs):
   if not result.get('complete'):errors.append({k:v for k,v in result.items() if k not in ['players','pageProofs']})
 report={'checkedAt':dt.datetime.now(dt.timezone.utc).isoformat(),'attempted':len(jobs),'errors':errors};(D/'singles-data/history-check.json').write_text(json.dumps(report,separators=(',',':')));print(json.dumps(report),flush=True);return report
if __name__=='__main__':refresh()
