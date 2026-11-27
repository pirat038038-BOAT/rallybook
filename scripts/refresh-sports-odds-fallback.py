"""Expand daily winner odds from verified public source catalogues with durable bindings."""
import argparse,concurrent.futures,datetime as dt,pathlib,runpy,time,json,re,urllib.parse
from lxml import etree
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1];C=runpy.run_path(str(ROOT/'scripts/refresh-sports-context.py'));G=runpy.run_path(str(ROOT/'scripts/goldedge-sports.py'));TZ=ZoneInfo('Asia/Bangkok')
def refresh(seconds=80,pages=128):
 started=time.monotonic();today=dt.datetime.now(TZ).date().isoformat();state=C['C']['read_state']();source=state.setdefault('goldedge',{'pages':{},'leagues':[]});docs={};rows={s:[]for s in G['SPORTS']};events={};errors=[]
 for key,saved in source.get('events',{}).items():
  sport=saved['event'].get('sport')
  if sport in rows:events[(sport,saved['event']['id'])]=(saved['event'],saved['checkedAt'])
 attempted=0
 for sport in rows:
  for path in (ROOT/'dist/sports-daily'/sport).glob('*.gz'):
   doc=C['read'](path);docs[(sport,doc['date'])]=(path,doc);rows[sport].extend(doc['matches'])
 seed=[(s,G['BASE']+'/odds/'+s)for s in sorted(rows)]
 for url in C['read'](ROOT/'data/sports-odds-priority-leagues.json'):
  sport=url.split('/odds/',1)[-1].split('/',1)[0]
  if sport in rows and re.fullmatch(r'https://www\.goldedge\.net/odds/'+sport+r'/[a-z0-9-]+/[a-z0-9-]+',url):seed.append((sport,url))
 # Complete public competition directories, rather than only the few leagues on the home page.
 for sport in rows:
  url=G['BASE']+'/sitemaps/'+sport+'-competitions.xml'
  try:
   body,stamp=C['fetch'](url,86400);tree=etree.fromstring(body,etree.XMLParser(resolve_entities=False,no_network=True,load_dtd=False));links=[]
   for value in tree.xpath('//*[local-name()="loc"]/text()'):
    parsed=urllib.parse.urlparse(value)
    if parsed.scheme=='https' and parsed.netloc=='www.goldedge.net' and re.fullmatch('/odds/'+sport+r'/[a-z0-9-]+/[a-z0-9-]+',parsed.path):links.append(value)
   for link in links:
    if link not in source['leagues']:source['leagues'].append(link)
   source.setdefault('catalogues',{})[sport]={'source':url,'checkedAt':stamp,'leagues':len(links)}
  except Exception as e:errors.append({'source':url,'error':str(e)})
 def get(job):
  sport,url=job
  try:
   if time.monotonic()-started>seconds:raise TimeoutError('Source catalogue deferred by time budget')
   body,stamp=C['fetch'](url,900);found,leagues=G['extract'](body,sport);return job,found,leagues,stamp,None
  except Exception as e:return job,[],[],None,str(e)
 def process(results):
  nonlocal attempted
  for (sport,url),found,leagues,stamp,error in results:
   if error and 'budget' in error.lower():errors.append({'source':url,'error':error});continue
   attempted+=1;record=source['pages'].setdefault(url,{});record['lastAttemptAt']=dt.datetime.now(TZ).isoformat();record['status']='failed'if error else 'ok'
   if error:errors.append({'source':url,'error':error});record['error']=error;continue
   record.update(checkedAt=stamp,events=len(found));record.pop('error',None)
   for link in leagues:
    if link not in source['leagues']:source['leagues'].append(link)
   for event in found:
    key=(sport,event['id']);old=events.get(key)
    if old and dt.datetime.fromisoformat(old[1])>dt.datetime.fromisoformat(stamp):continue
    events[key]=(event,stamp);source.setdefault('events',{})[sport+'|'+str(event['id'])]={'event':event,'checkedAt':stamp}
 with concurrent.futures.ThreadPoolExecutor(max_workers=4)as pool:process(pool.map(get,seed))
 jobs=[]
 for url in source['leagues']:
  sport=url.split('/odds/',1)[-1].split('/',1)[0]
  if sport in rows and (sport,url)not in seed:jobs.append((sport,url))
 age=lambda j:source['pages'].get(j[1],{}).get('lastAttemptAt')or source['pages'].get(j[1],{}).get('checkedAt','')
 # Target missing-price leagues while reserving most league slots for fair oldest-first rotation.
 def relevance(job):
  sport,url=job;parts=url.split('/');country=G['country'](parts[-2]);league=G['C']['league'](parts[-1]);score=0
  for row in rows[sport]:
   if row.get('priceInfo') or G['country'](row.get('country',''))!=country:continue
   target=G['C']['league'](row.get('competition',''))
   if league and target and (league in target or target in league):score+=1
  return score
 known=set();current_known=set()
 for sport in rows:
  for row in rows[sport]:
   for q in row.get('priceQuotes',[]):
    if q.get('provider')=='GoldEdge'and q.get('source'):
     job=(sport,q['source']);known.add(job)
     if row.get('date')==today:current_known.add(job)
 slots=max(0,pages-len(seed));event_slots=min(len(known),slots//2);league_slots=slots-event_slots
 priority=sorted(jobs,key=lambda j:(relevance(j)==0,age(j),-relevance(j)))[:league_slots//3];chosen={j[1]for j in priority}
 jobs=(priority+[j for j in sorted(jobs,key=age)if j[1]not in chosen])[:league_slots]
 # Reserve actual slots for archived match pages; previous code always spent the entire budget on leagues.
 jobs=sorted(known,key=lambda j:(j not in current_known,age(j)))[:event_slots]+jobs
 with concurrent.futures.ThreadPoolExecutor(max_workers=4)as pool:process(pool.map(get,jobs))
 indices={s:G['index_rows'](rs)for s,rs in rows.items()};matched={s:0 for s in rows};quotes=0;corrections=0
 for (sport,event_id),(event,stamp)in events.items():
  try:match=G['associate'](event,rows[sport],indices[sport])
  except (ValueError,TypeError,KeyError)as e:errors.append({'source':G['BASE']+event.get('path',''),'error':str(e)});continue
  if not match:continue
  row,reverse,proof=match;fresh=G['quotes'](event,row,reverse,proof,stamp)
  if not fresh:continue
  row['priceQuotes']=row.get('priceQuotes',[])+fresh;state.setdefault('offers',{})[row['id']]=[q for q in state['offers'].get(row['id'],[])if q.get('provider')!='GoldEdge']+fresh;state.setdefault('marketChecks',{})[row['id']]={'status':'ok','source':fresh[0]['source'],'checkedAt':stamp};matched[sport]+=1;quotes+=len(fresh)
  if sport=='football'and event['countrySlug']=='mexico'and event['leagueSlug']=='liga-tdp'and proof['finalScoreVerified']:
   state.setdefault('eventMetadata',{})[row['id']]={'rowBinding':fresh[0]['rowBinding'],'competition':'Liga TDP','source':fresh[0]['source'],'checkedAt':stamp};corrections+=1
 C['save'](C['C']['STATE'],state)
 coverage={};daily={}
 for (sport,day),(path,doc)in docs.items():
  for row in doc['matches']:C['C']['apply'](row,state,sport)
  actual=[r['priceInfo']['checkedAt']for r in doc['matches']if r.get('priceInfo',{}).get('checkedAt')]
  if doc.get('enrichedAt'):actual.append(doc['enrichedAt'])
  if actual:doc['enrichedAt']=max(actual,key=lambda s:dt.datetime.fromisoformat(s.replace('Z','+00:00')).timestamp())
  doc['fallbackOddsAttemptedAt']=dt.datetime.now(TZ).isoformat();C['save'](path,doc)
  counts={'matches':len(doc['matches']),'rankedSides':sum(sum(bool(s and s.get('rank')is not None)for s in r.get('standings',[]))for r in doc['matches']),'pricedMatches':sum(bool(r.get('priceInfo'))for r in doc['matches'])}
  total=coverage.setdefault(sport,{k:0 for k in counts})
  for key in counts:total[key]+=counts[key]
  daily.setdefault(sport,{})[day]={**counts,'sourceUpdatedAt':doc['attemptedAt'],'enrichedAt':doc.get('enrichedAt')}
 report={'checkedAt':dt.datetime.now(TZ).isoformat(),'pages':len(source['pages']),'sourceEvents':len(events),'matched':matched,'bookmakerQuotes':quotes,'leagueCorrections':corrections,'catalogues':source.get('catalogues',{}),'queuedLeagues':len(source['leagues']),'attemptedPagesThisRun':attempted,'archivedEvents':len(source.get('events',{})),'errors':errors};C['save'](ROOT/'dist/sports-daily/fallback-odds-health.json',report)
 healthpath=ROOT/'dist/sports-daily/enrichment-health.json'
 if healthpath.exists():
  health=C['read'](healthpath);health['coverage'].update(coverage);health.setdefault('dates',{}).update(daily);health['fallbackOdds']={k:report[k]for k in ['checkedAt','matched','bookmakerQuotes']};C['save'](healthpath,health)
 print(json.dumps(report,ensure_ascii=False),flush=True);return report
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--seconds',type=int,default=80);p.add_argument('--pages',type=int,default=128);a=p.parse_args()
 with runpy.run_path(str(ROOT/'scripts/refresh-lock.py'))['exclusive']('sports-writer')as acquired:
  if acquired:refresh(a.seconds,a.pages)
  else:print('Skipped: another sports writer is active')
