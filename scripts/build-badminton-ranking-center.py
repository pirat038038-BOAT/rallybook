"""Publish compact dated BWF snapshots and matched rank changes for the ranking center."""
import datetime as dt,gzip,json,pathlib,runpy
ROOT=pathlib.Path(__file__).resolve().parents[1]
R=runpy.run_path(str(ROOT/'scripts/badminton-ranking.py'))
OUT=ROOT/'dist/badminton-ranking'
def atomic(path,doc,compressed=False):
 path.parent.mkdir(parents=True,exist_ok=True)
 raw=json.dumps(doc,ensure_ascii=False,separators=(',',':')).encode()
 tmp=path.with_suffix('.tmp');tmp.write_bytes(gzip.compress(raw,mtime=0)if compressed else raw);tmp.replace(path)
def build(rows,out=OUT,today=None):
 today=today or dt.date.today()
 groups={d:{}for d in sorted(R['DISCIPLINES'])}
 for r in R['combine'](rows):
  if R['date'](r['publishedDate'])<=today:groups[r['discipline']].setdefault(r['publishedDate'],{})[r['bwfId']]=r
 index={'schema':1,'categories':{}}
 for d,snaps in groups.items():
  days=sorted(snaps)
  history={}
  for day in days:
   for ident,r in snaps[day].items():history.setdefault(ident,[]).append([day,r['rank'],r['points']])
  atomic(out/d/'history.json.gz',{'schema':1,'discipline':d,'dates':days,'participants':history},True)
  index['categories'][d]={'dates':[{'date':day,'count':len(snaps[day])}for day in reversed(days)],'latest':days[-1]if days else None,'participants':len(history),'observations':sum(len(v)for v in history.values())}
  for i,day in enumerate(days):
   date=R['date'](day)
   def reference(min_age,max_age):
    candidates=[p for p in days[:i]if min_age<=(date-R['date'](p)).days<=max_age]
    return candidates[-1]if candidates else None
   week,month=reference(1,14),reference(28,42)
   rows_out=[]
   for ident,r in sorted(snaps[day].items(),key=lambda kv:(kv[1]['rank'],kv[0])):
    row={k:r[k]for k in ('bwfId','rank','points','source','name','country')}
    for label,ref in [('week',week),('month',month)]:
     prior=snaps[ref].get(ident)if ref else None
     row[label+'Change']=prior['rank']-r['rank']if prior else None
     row[label+'Points']=r['points']-prior['points']if prior else None
    rows_out.append(row)
   atomic(out/d/(day+'.json.gz'),{'schema':1,'discipline':d,'date':day,'previousDate':week,'monthlyDate':month,'rows':rows_out},True)
 atomic(out/'index.json',index)
 return index
if __name__=='__main__':
 print(json.dumps(build(R['read']()),ensure_ascii=False))
