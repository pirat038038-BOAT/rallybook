"""Import official WTA singles and doubles stats; retain missing fields as unknown."""
import concurrent.futures,datetime as dt,json,pathlib,runpy,sys
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1];M=runpy.run_path(str(ROOT/'scripts/refresh-set-details.py'));fetch=M['fetch'];OUT=ROOT/'data/set-details';TODAY=dt.datetime.now(ZoneInfo('Asia/Bangkok')).date().isoformat()
def refresh():
 index=json.loads((OUT/'index.json').read_text());start=(dt.date.fromisoformat(TODAY)-dt.timedelta(days=30)).isoformat() if '--recent' in sys.argv else '2025-01-01';base=f'https://api.wtatennis.com/tennis/tournaments?from={start}&to={TODAY}&pageSize=100';first=json.loads(fetch(base));pages=(first['pageInfo']['numEntries']+99)//100
 events=first['content']
 with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
  for d in pool.map(lambda page:json.loads(fetch(base+'&page='+str(page))),range(1,pages)):events.extend(d['content'])
 unique={(e['year'],int(e['tournamentGroup']['id'])):e for e in events if e['tournamentGroup']['level']!='ITF' and e['startDate']<=TODAY}
 # Grand Slams plus recent main-tour events cover team stats and the supplied singles example.
 targets=set()
 if '--players' in sys.argv:
  ids={int(v) for v in sys.argv[sys.argv.index('--players')+1].split(',')}
  for year,suffix,folder in [(2026,'','matches'),(2025,'25','2025/matches')]:
   roster=M['declarations'](ROOT/'dist/players.js')['players'+suffix]
   for p in roster:
    if p['id'] not in ids:continue
    data=json.loads((ROOT/'dist'/folder/(str(p['bucket'])+'.json')).read_text()).get(str(p['id']),{})
    for row in data.get('rows',[]):
     match=__import__('re').fullmatch(r'(20\d\d)-\d\d-\d\d_(\d+)',row[13])
     if match:targets.add((int(match[1]),int(match[2])))
 chosen=[e for key,e in unique.items() if key in targets] if targets else [e for e in unique.values() if e['tournamentGroup']['level']=='Grand Slam' or e['startDate']>='2026-08-01'];print('Official event feeds',len(chosen),flush=True);jobs=[];errors=[];verified_events=[]
 def event_matches(e):
  year=e['year'];event=e['tournamentGroup']['id'];url=f'https://api.wtatennis.com/tennis/tournaments/{event}/{year}/matches'
  try:return e,json.loads(fetch(url))['matches'],None
  except Exception as error:return e,[],{'url':url,'error':str(error)[:150]}
 with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
  for e,matches,error in pool.map(event_matches,chosen):
   if error:errors.append(error);continue
   verified_events.append({'year':e['year'],'id':e['tournamentGroup']['id'],'title':e['title'],'matches':len(matches)})
   for match in matches:
    if match.get('MatchState')!='F' or match.get('DrawMatchType') not in ('S','D'):continue
    mid=f'wta-{match["EventYear"]}-{match["EventID"]}-{match["MatchID"]}'
    if mid not in index['matches'] or match.get('LastUpdated') and index['matches'][mid].get('sourceMatchUpdatedAt')!=match['LastUpdated']:jobs.append(match)
 print('Official finished stats jobs',len(jobs),flush=True)
 def stats(match):
  url=f'https://api.wtatennis.com/tennis/tournaments/{match["EventID"]}/{match["EventYear"]}/matches/{match["MatchID"]}/stats'
  try:
   raw=json.loads(fetch(url))
   if not isinstance(raw,list):raise ValueError('No metric list')
   record=M['wta_record'](match,raw)
   # Apply bounds to every ratio. Missing and negative values are not zeros.
   for period,metrics in record['periods'].items():
    for key,pair in list(metrics.items()):
     clean=[]
     for value in pair:
      valid=value is not None and all(isinstance(n,(int,float)) and n>=0 for n in value.values())
      if valid and 'd' in value:valid=value.get('n',0)<=value['d']
      if valid and 'pct' in value:valid=value['pct']<=100
      clean.append(value if valid else None)
     if any(v is not None for v in clean):metrics[key]=clean
     else:metrics.pop(key,None)
   record['periods']={k:v for k,v in record['periods'].items() if v}
   if not record['periods']:raise ValueError('Source has no verified serve/return metrics')
   record['updatedAt']=dt.datetime.now(ZoneInfo('Asia/Bangkok')).isoformat();return record,None
  except Exception as error:return None,{'url':url,'error':str(error)[:150]}
 stored=0;double=0
 with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
  for i,(record,error) in enumerate(pool.map(stats,jobs),1):
   if error:errors.append(error)
   else:
    M['enrich_match_points'](record);path=OUT/'matches'/(record['id']+'.json');tmp=path.with_suffix('.json.tmp');tmp.write_text(M['encode'](record));tmp.replace(path);index['matches'][record['id']]={k:v for k,v in record.items() if k!='periods'};stored+=1;double+=record.get('discipline')=='doubles'
   if i%100==0:print('Official stats',i,'/',len(jobs),'stored',stored,'doubles',double,flush=True)
 index['updatedAt']=dt.datetime.now(ZoneInfo('Asia/Bangkok')).isoformat();index['officialEventImport']={'stored':stored,'doubles':double,'errors':len(errors)};tmp=OUT/'index.json.tmp';tmp.write_text(M['encode'](index));tmp.replace(OUT/'index.json');(OUT/'official-coverage.json').write_text(M['encode']({'checkedAt':index['updatedAt'],'events':verified_events,'stored':stored,'doubles':double,'unavailable':errors}));print(index['officialEventImport'],flush=True)
if __name__=='__main__':refresh()
