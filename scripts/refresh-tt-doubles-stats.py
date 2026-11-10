"""Compare public TennisTemple doubles results; never create absent serve metrics."""
import concurrent.futures,datetime as dt,json,pathlib,re,runpy
from lxml import html
ROOT=pathlib.Path(__file__).resolve().parents[1];M=runpy.run_path(str(ROOT/'scripts/refresh-set-details.py'));OUT=ROOT/'dist/doubles-data/source-records';OUT.mkdir(parents=True,exist_ok=True)
PLANS=['Sara Errani','Jasmine Paolini','Elise Mertens','Shuai Zhang','Gabriela Dabrowski','Erin Routliffe','Taylor Townsend','Jelena Ostapenko','Harri Heliovaara','Henry Patten','Joe Salisbury','Neal Skupski','Mate Pavic','Marcelo Arevalo','Andrea Vavassori','Simone Bolelli','Matthew Ebden','Kristina Mladenovic','Nicole Melichar Martinez','Anna Danilina']
def refresh():
 urls=set();errors=[];profiles=[]
 def links(name):
  url='https://en.tennistemple.com/player/'+'-'.join(name.lower().split())+'/results'
  try:
   d=html.fromstring(M['fetch'](url));title=d.xpath('//title/text()');actual=(title[0].split('•')[0] if title else '').strip()
   if not M['norm'](actual).startswith(M['norm'](name)):raise ValueError('Profile identity not confirmed')
   return url,['https://en.tennistemple.com'+a.get('href').rstrip('/')+'/stats' for a in d.xpath('//a[contains(@class,"player2-result") and contains(@href,"/match/")]') if '/' in ' '.join(a.text_content().split())],None
  except Exception as e:return url,[],str(e)[:120]
 with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
  for url,items,error in pool.map(links,PLANS):
   if error:errors.append({'url':url,'error':error})
   else:profiles.append({'url':url,'doublesLinks':len(items)});urls.update(items)
 print('TennisTemple doubles source pages',len(urls),flush=True);count=metrics=0
 with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
  jobs={pool.submit(M['tt_record'],u):u for u in sorted(urls)}
  for job in concurrent.futures.as_completed(jobs):
   try:
    r=job.result()
    if r.get('discipline')!='doubles':raise ValueError('No verified four-member teams')
    r['resultOnly']=not bool(r['periods']);r['updatedAt']=dt.datetime.now(dt.timezone.utc).isoformat();(OUT/(r['id']+'.json')).write_text(M['encode'](r));count+=1;metrics+=bool(r['periods'])
   except Exception as e:errors.append({'url':jobs[job],'error':str(e)[:120]})
 (OUT.parent/'tennistemple-coverage.json').write_text(M['encode']({'checkedAt':dt.datetime.now(dt.timezone.utc).isoformat(),'profiles':profiles,'records':count,'metricRecords':metrics,'unavailable':errors}));print({'records':count,'metricRecords':metrics,'errors':len(errors)},flush=True)
if __name__=='__main__':refresh()
