"""Publish league snapshots and deduplicated, evidenced team/H2H histories for every stored sport."""
import collections,datetime as dt,gzip,hashlib,json,pathlib,runpy,re
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1];C=runpy.run_path(str(ROOT/'scripts/sports-context.py'));S=runpy.run_path(str(ROOT/'scripts/scores24-sports.py'));OUT=ROOT/'dist/sports-detail';TZ=ZoneInfo('Asia/Bangkok')
def read(p):return json.loads(gzip.decompress(p.read_bytes()))
def save(p,x):
 p.parent.mkdir(parents=True,exist_ok=True);b=json.dumps(x,ensure_ascii=False,separators=(',',':')).encode();temp=p.with_suffix('.tmp');temp.write_bytes(gzip.compress(b,mtime=0));temp.replace(p)
class Union:
 def __init__(self):self.p={}
 def find(self,x):
  self.p.setdefault(x,x)
  while self.p[x]!=x:self.p[x]=self.p[self.p[x]];x=self.p[x]
  return x
 def join(self,a,b):
  a,b=self.find(a),self.find(b)
  if a!=b:self.p[max(a,b)]=min(a,b)
def entity(provider,sport,gender,team_id,discipline=''):
 return '|'.join([provider,sport,gender or '',discipline if sport=='badminton'else '',str(team_id)])
def valid_id(value):
 return value is not None and str(value) not in ('','-1','-2','0','None')
def row_keys(row,sport):return [entity(row['provider'],sport,row.get('gender'),row.get(k),row.get('discipline',''))for k in ['aId','bId']]
def publish_badminton_ranks(path,day,projected,ranks,native,blocked):
 # A failed or empty ranking import cannot delete a verified sidecar.
 # Readers still require an exact binding to the current fixture and date.
 if path.exists():
  try:
   old=read(path)
   projected=ranks['retain_daily_ranks'](old,day,projected,native,blocked)
   if projected==old['matches']:return projected
  except (OSError,ValueError,AttributeError,TypeError,KeyError,IndexError,EOFError):return {}
 save(path,{'sport':'badminton','date':day,'matches':projected})
 return projected

def badminton_game_evidence(batch,best):
 """Keep only compatible, side-aligned observations; incomplete reports cannot overwrite complete ones."""
 special=set();reports=[]
 for r in batch:
  if r.get('status')!='completed':continue
  detail=str(r.get('statusDetail')or '')
  if re.search(r'retir|walkover|walk.over|withdraw|abandon|cancel',detail,re.I):special.add(detail)
  p=r.get('periodScores')
  if not isinstance(p,list) or len(p)!=2 or not all(isinstance(x,list) and x for x in p):continue
  p=p if r['aKey']==best['aKey']else p[::-1]
  if len(p[0])!=len(p[1]) or len(p[0]) not in (2,3):continue
  def point(v):
   if isinstance(v,bool):return None
   if isinstance(v,int) and v>=0:return v
   if isinstance(v,str) and re.fullmatch(r'[0-9]+',v):return int(v)
   return None
  p=[[point(v)for v in side]for side in p]
  if any(v is None for side in p for v in side):continue
  reports.append(tuple(tuple(side)for side in p))
 result={}
 if special:result['statusDetail']='; '.join(sorted(special))
 if len(set(reports))>1 or any(r.get('periodScoreConflict')for r in batch):
  result.update(periodScores=None,periodScoreConflict=True)
 elif reports:result['periodScores']=[list(side)for side in reports[0]]
 return result
def basketball_canonical_evidence(record,best,batch,fields):
 """Preserve selected native identity/format evidence, never borrow it from aliases."""
 for k in ('sourceContexts','kickoffConfirmed','periodScoreBasis','halfScoreBasis','halfScores'):
  if k in best:record[k]=best[k]
 evidence=best.get('fieldEvidence')
 if isinstance(evidence,dict):
  kept={k:evidence[k] for k in ('periodScores','halfScores') if isinstance(evidence.get(k),dict)}
  if kept:record['fieldEvidence']=kept
 for k in ('periodScoreConflict','halfScoreConflict'):
  if any(r.get(k) for r in batch):record[k]=True
 if any(r.get('kickoffConfirmed') is False for r in batch):record['kickoffConfirmed']=False
 if record.get('sourceConflicts') or record.get('periodScoreConflict') or record.get('halfScoreConflict'):
  record.pop('halfScoreBasis',None);record.pop('halfScores',None)
  if isinstance(record.get('fieldEvidence'),dict):record['fieldEvidence'].pop('halfScores',None)
  return
 # Derive regulation halves only through the existing native ESPN validator.
 if not record.get('halfScores'):fields['espn_regulation_halves'](record)

def build():
 summary=runpy.run_path(str(ROOT/'scripts/refresh-football-summaries.py'));summary_entries=summary['read'](summary['CACHE'],{'entries':{}}).get('entries',{})
 ranks=runpy.run_path(str(ROOT/'scripts/badminton-ranking.py'));ranking_rows,rank_source=ranks['ingest_exports'](dt.datetime.now(TZ).date());rank_index=ranks['rank_index'](ranking_rows)
 ranking_center=runpy.run_path(str(ROOT/'scripts/build-badminton-ranking-center.py'))
 ranking_center['atomic'](ROOT/'dist/badminton-ranking/source-health.json',{'checkedAt':dt.datetime.now(TZ).isoformat(),**rank_source,'categories':ranks['ranking_health'](ranking_rows,dt.datetime.now(TZ).date()),'source':'https://extranet-api.bwf.sport/'})
 basketball_fields=runpy.run_path(str(ROOT/'scripts/basketball-field-recovery.py'))
 state=C['read_state']();football_ranks=runpy.run_path(str(ROOT/'scripts/football-rank-history.py'));football_rank_index=football_ranks['index'](state);extra=read(ROOT/'data/sports-history.json.gz')if (ROOT/'data/sports-history.json.gz').exists()else {};report={}
 for sport in ['football','basketball','volleyball','badminton']:
  raw_bad_daily=[]
  rows=[];daily_ids=set();daily_rows={};tables={k:t for k,t in state.get('tables',{}).items()if t.get('sport')==sport and t.get('rows')}
  daily_paths=list((ROOT/'dist/sports-daily'/sport).glob('*.gz'))
  for p in daily_paths:
   for row in read(p)['matches']:
    row=dict(row);row['_daily']=True;rows.append(row);daily_ids.add(row['id']);daily_rows[row['date'],row['id']]=row
    if sport=='badminton':
     # A date-mismatched archive row must not supply a rank projection,
     # including when another valid copy of the same ID is present.
     raw_bad_daily.append(dict(row,sourceConflicts=True) if row.get('date')!=p.name.removesuffix('.json.gz') else dict(row))
  rows.extend(extra.get('matches',{}).get(sport,{}).values());rows=[C['apply_event_metadata'](r,state)for r in rows];graph=Union()
  # Link provider IDs only when an existing verified fixture/standing mapping proves them.
  for row in rows:
   keys=row_keys(row,sport)
   for i,key in enumerate(keys):
    graph.find(key)
    for ctx in row.get('sourceContexts',[]):
     ids=ctx.get('teamIds',[])
     if len(ids)==2 and valid_id(ids[i]) and valid_id(row.get(['aId','bId'][i])):graph.join(key,entity(ctx['provider'],sport,ctx.get('gender')or row.get('gender'),ids[i],row.get('discipline','')))
    standing=(row.get('standings')or [None,None])[i]
    if standing and valid_id(standing.get('teamId')) and valid_id(row.get(['aId','bId'][i])):graph.join(key,entity(standing['provider'],sport,standing.get('gender')or row.get('gender'),standing['teamId'],row.get('discipline','')))
  # Explicit unique provider IDs with missing gender may join a single known-gender ID, never a men's/women's collision.
  buckets=collections.defaultdict(list)
  for key in list(graph.p):
   parts=key.split('|');buckets[(parts[0],parts[1],parts[3],parts[4])].append(key)
  for group in buckets.values():
   genders={k.split('|')[2]for k in group if k.split('|')[2]}
   if len(genders)<=1:
    for key in group[1:]:graph.join(group[0],key)
  all_tables=[];slug_ids={}
  for table_key,table in tables.items():
   for r in table['rows']:
    if r.get('slug'):slug_ids[(r['provider'],r['slug'])]=r['teamId']
   published=[]
   for r in table['rows']:
    key=entity(r['provider'],sport,r.get('gender')or table.get('gender'),r['teamId']);graph.find(key)
    published.append({k:r.get(k)for k in ['teamId','name','rank','points','wins','losses','scope','season','views']}|{'teamKey':key})
   all_tables.append({'key':table_key,'leagueName':table.get('leagueName'),'provider':table.get('provider'),'source':table['source'],'checkedAt':table['checkedAt'],'rows':published})
  # Scores24 tables contain explicitly ended recent results, not guessed form from timestamps.
  for table_key,table in tables.items():
   if table.get('provider')!='Scores24':continue
   for standing in table['rows']:
    for raw in standing.get('recentMatches',[]):
     if not raw.get('isFinished') or len(raw.get('teams',[]))!=2:continue
     raw=json.loads(json.dumps(raw));raw['id']=raw.get('id')or 'history-'+raw.get('slug','');raw['leagueSlug']=table_key.rsplit('|',1)[-1]
     if any(not t.get('id')and not t.get('slug')for t in raw['teams']):continue
     for team in raw['teams']:
      if not team.get('id'):team['id']=slug_ids.get(('Scores24',team.get('slug')),'slug:'+str(team.get('slug')))
     try:
      row=S['normalize'](raw,{'name':table['leagueName'],'slug':raw['leagueSlug']},sport,table['checkedAt'])
      if row['status']=='completed':rows.append(row)
     except (TypeError,ValueError,KeyError):continue
  # Resolve new table/history keys before taking canonical IDs.
  for row in rows:
   for key in row_keys(row,sport):graph.find(key)
  buckets=collections.defaultdict(list)
  for key in list(graph.p):
   parts=key.split('|');buckets[(parts[0],parts[1],parts[4])].append(key)
  for group in buckets.values():
   genders={k.split('|')[2]for k in group if k.split('|')[2]};disciplines={k.split('|')[3]for k in group if k.split('|')[3]}
   if len(genders)<=1 and len(disciplines)<=1:
    for key in group[1:]:graph.join(group[0],key)
  history_review={}
  if sport=='badminton':
   title_level=runpy.run_path(str(ROOT/'scripts/badminton-title-level.py'))
   level_now=dt.datetime.now(TZ)
   retention=runpy.run_path(str(ROOT/'scripts/badminton-history-retention.py'))
   by_id,history_review=retention['select'](rows)
   history_conflict_diagnostics=retention['conflict_diagnostics'](rows)
   history_kickoff_review=retention['kickoff_review'](rows)
   history_game_quality=runpy.run_path(str(ROOT/'scripts/badminton-data-quality.py'))
   history_result_preview={}
   history_preview_attached=0
   history_result_review=retention['result_recovery_review'](rows,history_game_quality['valid_games'],history_result_preview)
   independent_evidence={}
   independent_attached=0
   independent_kickoff=retention['independent_kickoff_review'](rows,history_game_quality['valid_games'],history_result_preview,independent_evidence)
   expanded_kickoff=retention['independent_kickoff_review'](rows,history_game_quality['valid_games'],history_result_preview,include_reversed=True)
   corroboration_gap=retention['corroboration_gap_review'](rows,history_game_quality['valid_games'],history_result_preview,independent_evidence)
   category_recovery=retention['category_recovery_review'](rows,history_game_quality['valid_games'],history_result_preview,independent_evidence)
  else:
   by_id={}
   for row in rows:
    old=by_id.get(row['id'])
    if not old or row.get('checkedAt','')>old.get('checkedAt',''):
     row=dict(row)
     if old and all(row.get(k)==old.get(k)for k in ['aId','bId','start']):
      row['sourceContexts']=old.get('sourceContexts',[])+row.get('sourceContexts',[])
      if not row.get('priceInfo')and old.get('priceInfo'):row['priceInfo']=old['priceInfo'];row['prices']=old['prices']
     by_id[row['id']]=row
  groups=collections.defaultdict(list)
  for row in by_id.values():
   ka,kb=[graph.find(k)for k in row_keys(row,sport)];row={**row,'aKey':ka,'bKey':kb,'tableKeys':list({c['tableKey']for c in row.get('sourceContexts',[])if c.get('tableKey')and c.get('tableEligible')is not False})};stamp=dt.datetime.fromisoformat(row['start'].replace('Z','+00:00')).timestamp();groups[(stamp,*sorted([ka,kb]))].append(row)
  matches=[];lookup={};reversed_aliases=[]
  if sport=='badminton':
   canonical={key:graph.find(key) for key in list(graph.p)};rank_index=ranks['canonical_rank_index'](ranking_rows,canonical,dt.datetime.now(TZ).date())
   # Preserve all raw daily observations until rank validation. The date/ID
   # dictionary has already collapsed duplicate same-day source rows.
   native_rank_index=ranks['native_rank_index'](ranking_rows,dt.datetime.now(TZ).date())
   blocked_ranks=set()
   rank_days=ranks['daily_projection'](raw_bad_daily,rank_index,canonical,dt.datetime.now(TZ).date(),native_index=native_rank_index,quarantine=blocked_ranks)
   for day in {p.name.removesuffix('.json.gz') for p in daily_paths if p.name.endswith('.json.gz')}:
    rank_days[day]=publish_badminton_ranks(OUT/sport/'ranks'/(day+'.json.gz'),day,rank_days.get(day,{}),ranks,native_rank_index,blocked_ranks)
  fields=['tableKeys','prices','priceInfo','id','date','time','start','a','b','aId','bId','aKey','bKey','competition','country','round','gender','discipline','status','statusDetail','score','winner','provider','source','checkedAt','periodScores']
  for candidates in groups.values():
   # Multiple same-provider IDs remain separate; cross-provider evidence may combine.
   candidates=[r for r in candidates if '-history-'not in r['id'] or not any('-history-'not in x['id'] and x['provider']==r['provider'] and x['source']==r['source']for x in candidates)]
   providers=[r['provider']for r in candidates]
   batches=[[r]for r in candidates]if len(providers)!=len(set(providers))else [candidates]
   for batch in batches:
    best=sorted(batch,key=lambda r:(r['status']!='completed',r['provider']!='ESPN',r['id']))[0];record={k:best.get(k)for k in fields};record['aliasIds']=[r['id']for r in batch]
    if sport=='football':
     if any(r.get('periodScoreConflict') for r in batch):record['periodScoreConflict']=True
     if best.get('kickoffConfirmed') is False:record['kickoffConfirmed']=False
     if best.get('matchMetadata'):record['matchMetadata']=best['matchMetadata']
     enriched=summary['enrich'](record,summary_entries)
     if enriched:record['matchMetadata']=enriched
     if (record.get('matchMetadata') or {}).get('regulationHalvesConflict'):record['periodScoreConflict']=True
     if record.get('periodScoreConflict') and record.get('matchMetadata'):
      record['matchMetadata']={k:v for k,v in record['matchMetadata'].items() if k not in ('regulationHalves','regulationHalvesSource','regulationHalvesCheckedAt')}
    priced=[r for r in batch if r.get('priceInfo')and len(r.get('prices',[]))==2 and all(isinstance(p,(int,float))and p>1 for p in r['prices'])]
    if priced:
     price=max(priced,key=lambda r:dt.datetime.fromisoformat(r['priceInfo']['checkedAt'].replace('Z','+00:00')).timestamp());record['prices']=list(price['prices']);record['priceInfo']=json.loads(json.dumps(price['priceInfo']))
     if price['aKey']!=best['aKey']:record['prices'].reverse();record['priceInfo']['sides'].reverse()
    final=[]
    for r in batch:
     if r['status']!='completed':continue
     final.append(tuple(r['score'])if r['aKey']==best['aKey']else tuple(reversed(r['score'])))
    if len(set(final))>1 or any(r.get('sourceConflicts')for r in batch):record.update(status='unconfirmed',winner=None,sourceConflicts=True)
    if sport=='football':
     record['preKickoffRanks']=football_ranks['match_ranks'](football_rank_index,record)
    if sport=='basketball':
     basketball_canonical_evidence(record,best,batch,basketball_fields)
     # Retained exact-ID daily evidence may be absent from the newer history
     # observation. Never project result fields across a different alias ID.
     daily=daily_rows.get((best['date'],best['id']))
     if daily is not None:basketball_fields['project_api_detail_result'](record,daily)
     else:basketball_fields['project_api_detail_result'](record,best)
    if sport=='badminton':
     record.update(badminton_game_evidence(batch,best))
     if any(r.get('historyIdentityReview') for r in batch):
      record['historyIdentityReview']=sorted({r['historyIdentityReview'] for r in batch if r.get('historyIdentityReview')})
      record['historyConflictFields']=sorted({field for r in batch for field in r.get('historyConflictFields',[])})
      record['prices']=[None,None];record.pop('priceInfo',None)
      if len(batch)==1 and record.get('sourceConflicts') and record['status']=='unconfirmed' and best['id'] in history_result_preview:
       record['resultReviewPreview']=history_result_preview[best['id']]
       history_preview_attached+=1
       if best['id'] in independent_evidence:
        record['kickoffReviewPreview']=independent_evidence[best['id']]
        independent_attached+=1
     if best.get('fieldEvidence') and not record.get('sourceConflicts'):record['fieldEvidence']=best['fieldEvidence']
     title_level['attach'](record,best,level_now)
     record['bwfRanks']=ranks['match_ranks'](rank_index,record,dt.datetime.now(TZ).date())
    for r in batch:
     lookup[r['id']]=record['id']
     if r['aKey']==best['bKey'] and r['bKey']==best['aKey'] and best['aKey']!=best['bKey']:reversed_aliases.append(r['id'])
    matches.append(record)
  matches.sort(key=lambda r:(dt.datetime.fromisoformat(r['start'].replace('Z','+00:00')).timestamp(),r['id']),reverse=True)
  for table in all_tables:
   for row in table['rows']:row['teamKey']=graph.find(row['teamKey'])
  if sport=='badminton':
   # Re-establish tournament metadata for the canonical history record
   # itself, rather than copying a possibly stale or conflicting alias.
   calendar=runpy.run_path(str(ROOT/'scripts/badminton-yesterday-results.py'))
   try:calendar_cache=calendar['read_json'](calendar['CALENDAR'],{})
   except (OSError,ValueError,TypeError):calendar_cache={}
   calendar_audit=calendar['enrich_fixture_calendar'](matches,calendar_cache,dt.datetime.now(TZ))
  now=dt.datetime.now(TZ).isoformat();coverage={'records':len(matches),'completed':sum(r['status']=='completed'for r in matches),'confirmedResults':sum(r['status']=='completed'and r.get('winner')in [1,2,'draw']and not r.get('sourceConflicts')for r in matches),'from':min((r['date']for r in matches),default=None),'to':max((r['date']for r in matches),default=None),'note':'ประวัติจากรายการที่เก็บในคลังและหน้าประวัติที่ดึงได้ ไม่ใช่ประวัติอาชีพทั้งหมด'}
  weekly_report=None
  if sport=='football':
   # Seed from the previous canonical archive before replacing it, then merge new observations.
   try:
    weekly=runpy.run_path(str(ROOT/'scripts/football-weekly-standings.py'))
    previous_path=OUT/sport/'tables.json.gz'
    previous=read(previous_path)['tables'] if previous_path.exists() else []
    weekly_report=weekly['capture'](OUT/sport/'weekly-standings',previous+all_tables,dt.datetime.fromisoformat(now))
   except (OSError,ValueError,TypeError,KeyError,EOFError) as e:
    weekly_report={'status':'unavailable','error':str(e)}
    print('Weekly standings capture failed; retained shards preserved: '+str(e),flush=True)
  save(OUT/sport/'history.json.gz',{'sport':sport,'generatedAt':now,'matches':matches,'lookup':lookup,'reversedAliases':sorted(reversed_aliases),'coverage':coverage});save(OUT/sport/'tables.json.gz',{'sport':sport,'generatedAt':now,'tables':all_tables});report[sport]={'history':len(matches),'tables':len(all_tables),'dailyLinks':len(daily_ids),'missingDailyLinks':len(daily_ids-set(lookup))}
  if weekly_report is not None:report[sport]['weeklyStandings']=weekly_report
  if sport=='badminton':
   report[sport]['tournamentCalendarCoverage']=calendar_audit
   report[sport]['rankingPublication']=ranking_center['publish_refresh'](ranking_rows,rank_source,today=dt.datetime.now(TZ).date(),matches=matches,canonical=canonical)
   quality=runpy.run_path(str(ROOT/'scripts/badminton-data-quality.py'))
   quality_path=OUT/sport/'data-quality.json.gz'
   try:previous_quality=read(quality_path) if quality_path.exists() else None
   except (OSError,ValueError,TypeError,EOFError):previous_quality=None
   quality_doc=quality['build'](matches,daily_ids,lookup,dt.datetime.now(TZ).date().isoformat(),now,raw_daily=daily_rows.values())
   quality_doc['dailyRankCoverage']=quality['daily_rank_coverage'](raw_bad_daily,rank_days,quality_doc['asOf'])
   quality_doc['coverageTrend']=quality['coverage_trend'](quality_doc,previous_quality)
   quality_doc['calendarAudit']=calendar_audit
   historical_calendar=runpy.run_path(str(ROOT/'scripts/badminton-historical-calendar-evidence-coverage.py'))
   quality_doc['historicalCalendarEvidence']=historical_calendar['stored_report'](ROOT/'dist/sports-daily/badminton',dt.datetime.fromisoformat(now))

   cross_date=runpy.run_path(str(ROOT/'scripts/badminton-cross-date-audit.py'))
   quality_doc['crossDateReview']=cross_date['stored_report'](ROOT/'dist/sports-daily/badminton',dt.datetime.fromisoformat(now))
   quality_doc['crossDateTrend']=cross_date['review_trend'](quality_doc['crossDateReview'],previous_quality)
   quality_doc['historyRetentionReview']={'scope':'same_source_id_history_projection','counts':history_review,'conflictDiagnostics':history_conflict_diagnostics,'kickoffReview':history_kickoff_review,'resultRecoveryReview':history_result_review,'independentKickoffReview':independent_kickoff,'expandedKickoffReview':expanded_kickoff,'corroborationGapReview':corroboration_gap,'categoryRecoveryReview':category_recovery,'kickoffPreviewCounts':{'eligible':len(independent_evidence),'attached':independent_attached,'excludedByCanonicalBinding':len(independent_evidence)-independent_attached,'verifiedKickoffsAdded':0},'resultPreviewCounts':{'eligible':len(history_result_preview),'attached':history_preview_attached,'excludedByCanonicalBinding':len(history_result_preview)-history_preview_attached,'confirmedResultsAdded':0},'checkedAt':now,'canonicalInputsChanged':False,'requestsAttempted':0}
   report[sport]['historyRetentionReview']=quality_doc['historyRetentionReview']
   try:source_index=json.loads((ROOT/'dist/sports-daily/index.json').read_text(encoding='utf-8'))
   except (OSError,ValueError,TypeError):source_index=None
   quality_doc['sourcePerformance']=quality['source_performance'](source_index,now,previous_quality)
   provider_health=runpy.run_path(str(ROOT/'scripts/badminton-provider-board-health.py'))
   quality_doc['providerBoardHealth']=provider_health['health'](source_index,dt.datetime.fromisoformat(now))
   try:market_report=json.loads((ROOT/'dist/sports-daily/enrichment-health.json').read_text(encoding='utf-8'))
   except (OSError,ValueError,TypeError):market_report=None
   quality_doc['marketReview']=quality['market_review'](market_report,now,quality_doc['asOf'])
   save(quality_path,quality_doc)
  if sport != 'badminton':
   form = runpy.run_path(str(ROOT/'scripts/team-match-form.py'))
   form['build'](sport, matches, daily_rows, lambda row: [graph.find(k) for k in row_keys(row,sport)], save, state.get('tables') if sport=='football' else None, basketball_tables=state.get('tables') if sport=='basketball' else None)
  assert not daily_ids-set(lookup),'Daily fixture missing a detail route'
 print(json.dumps(report,ensure_ascii=False),flush=True);return report
if __name__=='__main__':
 with runpy.run_path(str(ROOT/'scripts/refresh-lock.py'))['exclusive']('sports-writer')as acquired:
  if acquired:build()
  else:print('Skipped: another sports writer is active')
