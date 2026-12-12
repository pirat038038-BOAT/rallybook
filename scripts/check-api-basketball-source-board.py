"""Offline source-board and spare request policy tests."""
import datetime as dt,pathlib,runpy,unittest,tempfile,copy
ROOT=pathlib.Path(__file__).resolve().parents[1]
B=runpy.run_path(str(ROOT/'scripts/api-basketball-source-board.py'))
G=runpy.run_path(str(ROOT/'scripts/check-api-basketball-games-recovery.py'))
DAY=G['DAY'];STAMP=G['STAMP']
class SourceBoard(unittest.TestCase):
 def test_equivalent_previous_rank_evidence(self):
  F=runpy.run_path(str(ROOT/'scripts/team-match-form.py'))
  key='ESPN|basketball/nba|2027'
  url='https://site.api.espn.com/apis/v2/sports/basketball/nba/standings?season=2027&groups=50&limit=1000'
  a={'teamId':'1','name':'Alpha','provider':'ESPN','source':url,'seasonYear':2027,'gender':'men','basis':'latest_verified_table','scope':'East','checkedAt':'2026-12-01T00:00:00Z'}
  b={**a,'teamId':'2','name':'Beta'}
  row={'id':'espn-basketball-123','provider':'ESPN','date':'2026-12-02','competition':'NBA','gender':'men','a':'Alpha','b':'Beta','aId':'1','bId':'2','standings':[a,b]}
  table={'source':url.replace('2027&','2026&'),'season':'2025-26','end':'2026-06-30','checkedAt':'2026-07-01T00:00:00Z','teams':{'1':[[2,'East'],[2,'East']],'2':[[4,'West']]}}
  prior={key:table};before=copy.deepcopy(prior)
  for fixture in (row,{**row,'standings':[],'sourceContexts':[{'tableKey':key,'teamIds':['1','2']}]}):
   result=F['previous_ranks'](fixture,prior)
   self.assertEqual([r['rank'] for r in result],[2,4])
   self.assertEqual(F['previous_ranks']({**fixture,'sourceConflicts':True},prior),[None,None])
   for bad in ([[2,'East'],[2,'West']],[[2,'East'],[3,'East']],[[0,'East']],[[True,'East']],[[2,'']]):
    changed={key:{**table,'teams':{'1':bad,'2':[[4,'West']]}}}
    result=F['previous_ranks'](fixture,changed)
    self.assertIsNone(result[0]);self.assertEqual(result[1]['rank'],4)
  self.assertEqual(prior,before)
 def test_basketball_previous_cache_retention(self):
  import ast
  p=ROOT/'scripts/previous-league-tables.py'
  tree=ast.parse(p.read_text());node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='basketball_previous_cache_decision')
  ns={'dt':dt};exec(compile(ast.Module(body=[node],type_ignores=[]),str(p),'exec'),ns)
  decide=ns['basketball_previous_cache_decision'];key='Scores24|basketball|example'
  now=dt.datetime.fromisoformat('2026-12-10T00:00:00Z')
  old={'source':'https://scores24.live/en/basketball/example?season=2025-26','season':'2025-26','currentSeason':'2026-27','fixtureYears':['2026','2027'],'checkedAt':'2026-12-01T00:00:00Z','teams':{'1':[[2,'East'],[2,'East']],'2':[[3,'West']]}}
  fresh={**copy.deepcopy(old),'checkedAt':now.isoformat()};before=copy.deepcopy(old)
  for teams in ({'1':[[2,'East']]},{'1':[[2,'East']],'2':[[3,'West'],[4,'West']]},{'1':[[2,'East']],'2':[[3,'Other']]}):
   self.assertEqual(decide(key,old,{**fresh,'teams':teams},now),'partial_retained')
  self.assertEqual(decide(key,old,{**fresh,'teams':{'1':[[4,'East']],'2':[[3,'West']],'3':[[1,'East']]}},now),'replace')
  self.assertEqual(decide(key,old,{**fresh,'checkedAt':'2026-11-30T00:00:00Z'},now),'newer_cache_retained')
  self.assertEqual(decide(key,old,{**fresh,'checkedAt':'2026-12-11T00:00:00Z'},now),'invalid_response')
  rollover={**fresh,'source':'https://scores24.live/en/basketball/example?season=2026-27','season':'2026-27','currentSeason':'2027-28','fixtureYears':['2027','2028'],'teams':{'3':[[1,'East']]}}
  self.assertEqual(decide(key,old,rollover,now),'replace')
  self.assertEqual(decide('Scores24|football|example',old,{**fresh,'teams':{'1':[[2,'East']]}},now),'replace')
  self.assertEqual(old,before)
 def test_canonical_standing_preview(self):
  S=runpy.run_path(str(ROOT/'scripts/api-basketball-standings.py'))
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp);now=STAMP
   g=G['game']();g['date']='2026-12-01T18:00:00+07:00';g['status']['short']='NS'
   g['teams']['home']['id']=137;g['teams']['away']['id']=138
   board=G['board']();r=board['matches'][0]
   r.update(start='2026-12-01T11:00:00Z',status='scheduled',score=[None,None],winner=None,country='Test Country',standings=[None,None])
   p={'league':'8','season':'2027'}
   a={'position':2,'stage':'Regular','group':{'name':'League'},'team':{'id':137,'name':'Alpha'},'league':{'id':8,'season':'2027'},'games':{'played':10,'win':{'total':6},'lose':{'total':4}}}
   b=copy.deepcopy(a);b['team']={'id':138,'name':'Beta'};b['position']=None
   S['store'](d,p,[[a,b]],now)
   doc=B['snapshot']([g],board['matches'],DAY,now)
   before=copy.deepcopy(board)
   report=B['preview_canonical_standings'](d,board,doc,now)
   self.assertEqual(report['status'],'ok')
   self.assertEqual(report['counts'].get('candidate_rank'),1)
   self.assertEqual(report['counts'].get('candidate_record'),2)
   self.assertEqual(board,before)
   self.assertEqual(B['preview_canonical_standings'](d,board,doc,now,{'10'})['candidates'],[])
   reversed_board=copy.deepcopy(board);reversed_board['matches'][0].update(a='Beta',b='Alpha')
   reverse_doc=B['snapshot']([g],reversed_board['matches'],DAY,now)
   result=B['preview_canonical_standings'](d,reversed_board,reverse_doc,now)
   self.assertEqual(next(x for x in result['candidates'] if 'rank' in x['fields'])['side'],1)
   bad=copy.deepcopy(doc);bad['matches'][0]['canonicalId']='wrong'
   self.assertEqual(B['preview_canonical_standings'](d,board,bad,now)['candidates'],[])
   self.assertEqual(B['preview_canonical_standings'](d,board,doc,now+dt.timedelta(days=2))['candidates'],[])
 def test_retained_standing_candidate_preview(self):
  import json
  now=dt.datetime.now(dt.timezone.utc);dist=ROOT/'dist';today=now.astimezone(B['TZ']).date()
  reports=[]
  for offset in (0,1,2):
   day=(today+dt.timedelta(days=offset)).isoformat()
   board,cs=B['P']['read_input'](B['M']['read'],dist/'sports-daily'/'basketball'/(day+'.json.gz'),day,'matches')
   doc,ss=B['P']['read_input'](B['M']['read'],dist/'basketball-api'/(day+'.json.gz'),day,'matches')
   queue,qs=B['read_conflict_queue'](dist,day)
   if cs!='ok' or ss!='ok' or qs not in ('ok','missing'):
    reports.append({'date':day,'canonical':cs,'source':ss,'quarantine':qs});continue
   before=copy.deepcopy(board)
   preview=B['preview_canonical_standings'](dist,board,doc,now,set(queue))
   self.assertEqual(board,before)
   reports.append({'date':day,'status':preview['status'],'counts':preview['counts'],'candidateSides':len(preview['candidates'])})
  print('BASKETBALL_CANONICAL_STANDING_CANDIDATES '+json.dumps(reports),flush=True)
 def test_unmatched_retained(self):
  g=G['game']();g['venue']='Arena';g['week']='4';g['league']['type']='Cup'
  extra=copy.deepcopy(g);extra['id']=20;extra['teams']['home']['name']='Gamma'
  doc=B['snapshot']([g,extra],G['board']()['matches'],DAY,STAMP)
  self.assertEqual(len(doc['matches']),2)
  self.assertEqual(doc['counts']['matched'],1)
  self.assertEqual(doc['matches'][0]['score'],[80,60])
  self.assertEqual(doc['matches'][0]['periodScores'],[[20]*4,[15]*4])
  self.assertEqual(doc['matches'][0]['venue'],'Arena')
  self.assertEqual(doc['matches'][1]['canonicalId'],None)
  self.assertTrue(doc['sourceOnly'])
 def test_reject_and_status(self):
  g=G['game']();wrong=copy.deepcopy(g);wrong['id']=11;wrong['timestamp']=1
  other=copy.deepcopy(g);other['id']=12;other['date']='2026-12-02T00:00:00+07:00'
  doc=B['snapshot']([g,g,wrong,other,{},None],[],DAY,STAMP)
  self.assertEqual(doc['matches'],[])
  self.assertEqual(doc['counts']['duplicateSourceId'],2)
  self.assertEqual(doc['counts']['timestampConflict'],1)
  self.assertEqual(doc['counts']['wrongDate'],1)
  g['status']['short']='NS';doc=B['snapshot']([g],[],DAY,STAMP)
  self.assertIsNone(doc['matches'][0]['score'])
  self.assertIsNone(doc['matches'][0]['periodScores'])
 def test_malformed_duplicate_is_quarantined_consistently(self):
  g=G['game']();extra=copy.deepcopy(g);extra['id']=20;extra['teams']['home']['name']='Gamma'
  doc=B['snapshot']([g,{'id':10},extra],G['board']()['matches'],DAY,STAMP)
  self.assertEqual(doc['counts']['duplicateSourceId'],2)
  self.assertEqual([r['sourceMatchId'] for r in doc['matches']],['20'])
  self.assertEqual(doc['counts'].get('matched',0),0)
 def test_final_total_from_complete_quarters(self):
  g=G['game']();g['scores']['home']['total']=None;g['scores']['away']['total']=None
  r=B['snapshot']([g],[],DAY,STAMP)['matches'][0]
  self.assertEqual(r['score'],[80,60]);self.assertEqual(r['winner'],1)
  self.assertEqual(r['scoreBasis'],'complete_period_sum')
  g['scores']['home']['quarter_1']=None
  r=B['snapshot']([g],[],DAY,STAMP)['matches'][0]
  self.assertEqual(r['status'],'unconfirmed');self.assertIsNone(r['score'])
  self.assertIsNone(r['scoreBasis'])
 def test_ncaa_men_slots_are_not_verified_quarters(self):
  for short in ('FT','AOT'):
   g=G['game']();g['league'].update(id=116,name='NCAA',season='2026-2027')
   g['country']['name']='USA';g['status']['short']=short
   if short=='AOT':
    g['scores']['away'].update(quarter_1=20,quarter_2=20,quarter_3=20,quarter_4=20,over_time=2,total=82)
    g['scores']['home'].update(over_time=5,total=85)
   r=B['snapshot']([g],[],DAY,STAMP)['matches'][0]
   self.assertEqual(r['status'],'completed')
   self.assertEqual(r['score'],[80,60] if short=='FT' else [85,82])
   self.assertIsNotNone(r['periodScores'])
   self.assertEqual(r['periodScoreBasis'],'provider_slots_unverified_format')
   self.assertIsNone(r['halfScores']);self.assertIsNone(r['halfScoreBasis'])
  g=G['game']();g['league'].update(id=423,name='NCAA Women',season='2026-2027')
  g['country']['name']='USA'
  r=B['snapshot']([g],[],DAY,STAMP)['matches'][0]
  self.assertEqual(r['periodScoreBasis'],'provider_reported_slots')
  self.assertEqual(r['halfScores'],[[40,30],[40,30]])
  self.assertEqual(r['halfScoreBasis'],'verified_quarter_sum')
 def test_completed_regulation_half_scores(self):
  g=G['game']()
  r=B['snapshot']([g],[],DAY,STAMP)['matches'][0]
  self.assertEqual(r['halfScores'],[[40,30],[40,30]])
  self.assertEqual(r['halfScoreBasis'],'verified_quarter_sum')
  g['scores']['home']['total']=None
  self.assertEqual(B['snapshot']([g],[],DAY,STAMP)['matches'][0]['halfScores'],[[40,30],[40,30]])
  # A valid overtime game has a regulation tie, with OT excluded from H2.
  g['status']['short']='AOT'
  g['scores']['home'].update(quarter_1=25,quarter_2=15,quarter_3=20,quarter_4=20,over_time=5,total=85)
  g['scores']['away'].update(quarter_1=10,quarter_2=20,quarter_3=25,quarter_4=25,over_time=2,total=82)
  r=B['snapshot']([g],[],DAY,STAMP)['matches'][0]
  self.assertEqual(r['halfScores'],[[40,30],[40,50]])
  self.assertEqual(r['score'],[85,82])
  # An inconsistent AOT regulation total, missing quarter or live result
  # must not be interpreted as a confirmed half.
  for mutation in (lambda x:x['scores']['away'].update(quarter_1=9,total=81),
                   lambda x:x['scores']['away'].update(quarter_1=None),
                   lambda x:x['status'].update(short='Q4'),
                   lambda x:x['status'].update(short='FT')):
   bad=copy.deepcopy(g);mutation(bad)
   r=B['snapshot']([bad],[],DAY,STAMP)['matches'][0]
   self.assertIsNone(r['halfScores']);self.assertIsNone(r['halfScoreBasis'])
  for short in ('NS','HT','POST'):
   bad=G['game']();bad['status']['short']=short
   self.assertIsNone(B['snapshot']([bad],[],DAY,STAMP)['matches'][0]['halfScores'])
  self.assertIsNone(B['snapshot']([G['game']()],[],DAY,STAMP-dt.timedelta(days=1))['matches'][0]['halfScores'])
 def test_retained_result_backfill(self):
  g=G['game']();g['teams']['home']['id']=1;g['teams']['away']['id']=2
  b=G['board']();r=b['matches'][0];r['fieldEvidence']=None
  doc=B['snapshot']([g],b['matches'],DAY,STAMP)
  source_before=copy.deepcopy(doc)
  result=B['recover_retained_results'](b,doc,STAMP+dt.timedelta(hours=1))
  self.assertEqual(result['status'],'ok')
  self.assertEqual(result['changedFixtures'],1)
  self.assertEqual(result['counts']['periodScores'],1)
  self.assertEqual(result['counts']['halfScores'],1)
  self.assertEqual(r['halfScores'],[[40,30],[40,30]])
  self.assertEqual(r['fieldEvidence']['halfScores']['checkedAt'],STAMP.isoformat())
  self.assertEqual(r['fieldEvidence']['halfScores']['recoveryMode'],'retained_source_snapshot')
  self.assertEqual(r['score'],['80','60'])
  self.assertEqual(r['prices'],[None,None])
  self.assertEqual(doc,source_before)
  self.assertEqual(B['recover_retained_results'](b,doc,STAMP)['changedFixtures'],0)
  for key,value in [('canonicalId','different'),('winner',2),('aId',None),('scoreBasis','complete_period_sum'),('periodScores',None)]:
   bad=copy.deepcopy(doc);bad['matches'][0][key]=value
   target=G['board']();before=copy.deepcopy(target)
   self.assertEqual(B['recover_retained_results'](target,bad,STAMP)['changedFixtures'],0,key)
   self.assertEqual(target,before)
  for key,value in [('checkedAt','bad'),('provider','unknown'),('sourceOnly',False)]:
   bad={**doc,key:value};target=G['board']();before=copy.deepcopy(target)
   self.assertEqual(B['recover_retained_results'](target,bad,STAMP)['changedFixtures'],0,key)
   self.assertEqual(target,before)
  bad={**doc,'matches':doc['matches']*2}
  target=G['board']()
  self.assertEqual(B['recover_retained_results'](target,bad,STAMP)['status'],'invalid_source_identity')
  self.assertEqual(B['recover_retained_results'](target,doc,STAMP-dt.timedelta(seconds=1))['status'],'invalid_snapshot_time')
  target['matches'][0]['halfScores']=[[41,30],[39,30]]
  before=copy.deepcopy(target)
  self.assertEqual(B['recover_retained_results'](target,doc,STAMP)['changedFixtures'],0)
  self.assertEqual(target,before)
 def test_provider_gap_priority(self):
  mod=runpy.run_path(str(ROOT/'scripts/audit-basketball-canonical-coverage.py'))
  base=G['board']()['matches'][0]
  complete={**base,'id':'complete','provider':'ESPN','periodScores':[['20']*4,['15']*4],'halfScores':[[40,30],[40,30]]}
  rows=[complete,{**complete,'id':'half','provider':'Scores24','halfScores':None},
        {**base,'id':'period','provider':'Scores24'},
        {**base,'id':'other','provider':'unrecognized'},
        {**base,'id':'scheduled','status':'scheduled','provider':'Scores24'}]
  before=copy.deepcopy(rows)
  groups=B['result_completeness'](rows,DAY)['providerGroups']
  self.assertEqual(groups,{'ESPN':{'complete':1},'Other/unknown':{'missing_or_invalid_periods':1},'Scores24':{'missing_halves':1,'missing_or_invalid_periods':1}})
  self.assertEqual(rows,before)
  priority=mod['provider_priority']([{'providerGroups':groups},{'providerGroups':None}])
  self.assertEqual([r['provider'] for r in priority],['Scores24','Other/unknown','ESPN'])
  self.assertEqual(priority[0]['incompleteRows'],2)
  self.assertEqual(priority[0]['missingHalves'],1)
  self.assertEqual(sum(r['completedRows'] for r in priority),4)
  self.assertEqual(sum(r['completeRows'] for r in priority),1)
  self.assertNotIn('unrecognized',str(priority))
 def test_beta_page_coverage_audit(self):
  mod=runpy.run_path(str(ROOT/'scripts/audit-basketball-canonical-coverage.py'))
  check=mod['beta_page_coverage']
  report={'status':'partial','pagesExpected':3,'pagesLoaded':2,'missingPages':[2],'retainedPages':[3],
          'advertisedMatches':125,'matches':75,'pageProofs':[{'page':1,'checkedAt':STAMP.isoformat(),'retainedObservation':False},
          {'page':3,'checkedAt':(STAMP-dt.timedelta(hours=1)).isoformat(),'retainedObservation':True}]}
  result=check(report,STAMP)
  self.assertEqual(result['loadedPct'],66.67)
  self.assertEqual(result['nonFallbackPages'],1)
  self.assertEqual(result['advertisedShortfall'],50)
  self.assertEqual(result['missingPages'],1)
  self.assertEqual(result['retainedPages'],1)
  for changes in ({'status':'failed'},{'pagesExpected':True},{'pagesLoaded':3},{'missingPages':[]},{'retainedPages':[]},
                  {'pageProofs':[report['pageProofs'][0]]*2}):
   self.assertIsNone(check({**report,**changes},STAMP))
  self.assertIsNone(check(report,STAMP-dt.timedelta(seconds=1)))
  self.assertIsNone(check({**report,'advertisedMatches':True},STAMP)['advertisedRows'])
 def test_beta_board_blocker_audit(self):
  mod=runpy.run_path(str(ROOT/'scripts/audit-basketball-canonical-coverage.py'))
  check=mod['beta_board_blockers']
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp)/'dist';p=d/'sports-daily'/'index.json'
   report={'provider':'Betapilive','date':DAY,'status':'failed','error':'Conservative source request budget reached; deferred to next hour'}
   board={'lastAttemptAt':STAMP.isoformat(),'sources':[report]}
   B['M']['save'](p,{'sports':{'basketball':board}})
   before=p.read_bytes()
   result=check(d,STAMP,[DAY])
   self.assertEqual(result['days'][0]['status'],'shared_hourly_budget')
   self.assertIsNone(result['days'][0]['candidateSourceRows'])
   self.assertEqual(p.read_bytes(),before)
   self.assertEqual(check(d,STAMP+dt.timedelta(hours=4),[DAY])['days'][0]['status'],'attempt_unavailable')
   self.assertEqual(check(d,STAMP-dt.timedelta(seconds=1),[DAY])['days'][0]['status'],'attempt_unavailable')
   report.update(status='ok',periodEvidence={'scope':'accepted_completed_board_rows','completedRows':5,'candidateRows':2,'noCandidateRows':3})
   B['M']['save'](p,{'sports':{'basketball':board}})
   result=check(d,STAMP,[DAY])
   self.assertEqual(result['days'][0],{'date':DAY,'status':'schema_review_needed','completedSourceRows':5,'candidateSourceRows':2,'pageCoverage':None})
   report['periodEvidence']['noCandidateRows']=4
   B['M']['save'](p,{'sports':{'basketball':board}})
   self.assertEqual(check(d,STAMP,[DAY])['days'][0]['status'],'period_evidence_unavailable')
   board['sources'].append(copy.deepcopy(report))
   B['M']['save'](p,{'sports':{'basketball':board}})
   self.assertEqual(check(d,STAMP,[DAY])['days'][0]['status'],'ambiguous_board_attempt')
 def test_daily_fixture_calendar_reconciliation(self):
  mod=runpy.run_path(str(ROOT/'scripts/audit-basketball-canonical-coverage.py'))
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp)/'dist';p=d/'sports-daily'/'basketball'/(DAY+'.json.gz')
   start=STAMP.astimezone(mod['TZ']).replace(hour=0,minute=0,second=0,microsecond=0)
   now=start+dt.timedelta(hours=12);day=start.date().isoformat()
   p=p.with_name(day+'.json.gz')
   def row(mid,status,kickoff):
    return {'id':mid,'date':day,'status':status,'start':kickoff.isoformat() if kickoff else None}
   rows=[row('past','scheduled',start),row('future','scheduled',now+dt.timedelta(hours=1)),
         row('final','completed',start),row('live','live',start),row('unknown','scheduled',None),
         row('duplicate','scheduled',start),row('duplicate','completed',start)]
   B['M']['save'](p,{'sport':'basketball','date':day,'attemptedAt':(now-dt.timedelta(minutes=30)).isoformat(),'matches':rows})
   idx=d/'sports-daily'/'index.json'
   B['M']['save'](idx,{'sports':{'basketball':{'dates':{day:{'matches':7}}}}})
   before=p.read_bytes();index_before=idx.read_bytes()
   out=mod['fixture_calendar'](d,now,[day,(start.date()+dt.timedelta(days=1)).isoformat()])['days']
   self.assertEqual(out[0]['fixtureRows'],7)
   self.assertTrue(out[0]['indexReconciled'])
   self.assertEqual(out[0]['statusCounts'],{'completed':1,'live':1,'scheduled':3})
   self.assertEqual(out[0]['identityReviewRows'],2)
   self.assertEqual(out[0]['knownKickoffRows'],4)
   self.assertEqual(out[0]['pastScheduledRows'],1)
   self.assertEqual(out[0]['pastScheduledByProvider'],{'Other/unknown':1})
   self.assertIsNone(out[1]['pastScheduledByProvider'])
   self.assertEqual(out[0]['attemptAgeMinutes'],30)
   self.assertIsNone(out[1]['fixtureRows'])
   self.assertIsNone(out[1]['indexReconciled'])
   self.assertEqual(p.read_bytes(),before);self.assertEqual(idx.read_bytes(),index_before)
   B['M']['save'](idx,{'sports':{'basketball':{'dates':{day:{'matches':6}}}}})
   self.assertFalse(mod['fixture_calendar'](d,now,[day])['days'][0]['indexReconciled'])
 def test_actual_canonical_coverage_audit(self):
  audit=runpy.run_path(str(ROOT/'scripts/audit-basketball-canonical-coverage.py'))['audit']
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp)/'dist';p=d/'sports-daily'/'basketball'/(DAY+'.json.gz')
   src=d/'basketball-api'/(DAY+'.json.gz')
   g=G['game']();g['teams']['home']['id']=1;g['teams']['away']['id']=2
   board=G['board']()
   B['M']['save'](p,board);B['M']['save'](src,B['snapshot']([g],board['matches'],DAY,STAMP))
   before=p.read_bytes();source_before=src.read_bytes()
   out=audit(d,STAMP)
   self.assertEqual((out['requestedDays'],out['measuredDays'],out['completedRows'],out['completeRows'],out['completePct']),(3,1,1,0,0.0))
   self.assertEqual(out['days'][-1]['retainedPreview']['additionalCompleteRows'],1)
   self.assertIsNone(out['days'][0]['completedRows'])
   self.assertEqual(p.read_bytes(),before);self.assertEqual(src.read_bytes(),source_before)
   self.assertNotIn('canonicalId',str(out));self.assertNotIn('sourceMatchId',str(out))
   p.unlink()
   empty=audit(d,STAMP)
   self.assertEqual(empty['measuredDays'],0)
   self.assertIsNone(empty['completedRows']);self.assertIsNone(empty['completePct'])
 def test_hourly_retained_recovery_preview(self):
  monitor=runpy.run_path(str(ROOT/'scripts/report-basketball-recovery-health.py'))
  with tempfile.TemporaryDirectory() as tmp:
   root=pathlib.Path(tmp);d=root/'dist';can=d/'sports-daily'/'basketball'/(DAY+'.json.gz')
   src=d/'basketball-api'/(DAY+'.json.gz')
   g=G['game']();g['teams']['home']['id']=1;g['teams']['away']['id']=2
   board=G['board']();doc=B['snapshot']([g],board['matches'],DAY,STAMP)
   B['M']['save'](can,board);B['M']['save'](src,doc)
   original=can.read_bytes();source_original=src.read_bytes()
   out=monitor['build'](root,STAMP,False)
   self.assertEqual(out['days'][DAY]['retainedPreview'],{'status':'preview_verified','additionalCompleteRows':1})
   public=B['M']['read'](d/'basketball-api'/'recovery-health.json.gz',{})
   row=next(r for r in public['days'] if r['date']==DAY)
   self.assertEqual(row['completeRows'],0)
   self.assertEqual(row['retainedPreview']['additionalCompleteRows'],1)
   self.assertEqual(can.read_bytes(),original)
   self.assertEqual(src.read_bytes(),source_original)
   src.unlink()
   out=monitor['build'](root,STAMP,False)
   self.assertEqual(out['days'][DAY]['retainedPreview'],{'status':'no_retained_snapshot','additionalCompleteRows':None})
   self.assertEqual(can.read_bytes(),original)
 def test_retained_backfill_dry_run_and_apply(self):
  run=runpy.run_path(str(ROOT/'scripts/backfill-basketball-retained-results.py'))['run']
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp)/'dist';d.mkdir();can=d/'sports-daily'/'basketball'/(DAY+'.json.gz')
   src=d/'basketball-api'/(DAY+'.json.gz')
   g=G['game']();g['teams']['home']['id']=1;g['teams']['away']['id']=2
   board=G['board']();doc=B['snapshot']([g],board['matches'],DAY,STAMP)
   B['M']['save'](can,board);B['M']['save'](src,doc)
   before=can.read_bytes();source_before=src.read_bytes()
   preview=run(DAY,d)
   self.assertEqual(preview['changedFixtures'],1)
   self.assertFalse(preview['saved']);self.assertEqual(can.read_bytes(),before)
   impact=preview['coverageImpact']
   self.assertEqual((impact['completedRows'],impact['beforeCompleteRows'],impact['proposedCompleteRows'],impact['persistedCompleteRows']),(1,0,1,0))
   self.assertEqual(impact['additionalCompleteRows'],1)
   self.assertEqual(impact['proposedPct'],100.0)
   self.assertEqual(impact['persistedPct'],0.0)
   self.assertFalse(impact['persistenceVerified'])
   result=run(DAY,d,True)
   self.assertTrue(result['saved'])
   self.assertTrue(result['protectedFieldsVerified'])
   self.assertTrue(result['readbackVerified'])
   self.assertTrue(result['coverageImpact']['persistenceVerified'])
   self.assertEqual(result['coverageImpact']['persistedPct'],100.0)
   self.assertEqual(src.read_bytes(),source_before)
   saved=B['M']['read'](can,{})['matches'][0]
   self.assertEqual(saved['halfScores'],[[40,30],[40,30]])
   self.assertEqual(saved['fieldEvidence']['periodScores']['checkedAt'],STAMP.isoformat())
   after=can.read_bytes()
   repeated=run(DAY,d,True)
   self.assertFalse(repeated['saved'])
   self.assertEqual(repeated['coverageImpact']['additionalCompleteRows'],0)
   self.assertEqual(repeated['coverageImpact']['persistedPct'],100.0)
   self.assertEqual(can.read_bytes(),after)
 def test_backfill_protected_field_validation(self):
  backfill=runpy.run_path(str(ROOT/'scripts/backfill-basketball-retained-results.py'))
  check=backfill['verified_delta']
  g=G['game']();g['teams']['home']['id']=1;g['teams']['away']['id']=2
  before=G['board']();doc=B['snapshot']([g],before['matches'],DAY,STAMP)
  after=copy.deepcopy(before)
  result=B['recover_retained_results'](after,doc,STAMP)
  self.assertEqual(result['changedFixtures'],1)
  self.assertTrue(check(before,after,result['changes']))
  for field,value in [('score',['0','0']),('status','live'),('prices',[1.8,2.1]),('a','Other')]:
   bad=copy.deepcopy(after);bad['matches'][0][field]=value
   self.assertFalse(check(before,bad,result['changes']),field)
  bad=copy.deepcopy(after);bad['attemptedAt']='different'
  self.assertFalse(check(before,bad,result['changes']))
  bad=copy.deepcopy(after);bad['matches'][0]['fieldEvidence']['country']={'provider':'unknown'}
  self.assertFalse(check(before,bad,result['changes']))
  bad=copy.deepcopy(after);bad['matches'][0]['fieldEvidence']['halfScores']['sourceMatchId']='999'
  self.assertFalse(check(before,bad,result['changes']))
  self.assertFalse(check(before,after,[]))
  self.assertFalse(check(before,after,result['changes']*2))
  self.assertTrue(check(before,copy.deepcopy(before),[]))
 def test_native_espn_archive_recovers_regulation_halves_without_api_snapshot(self):
  backfill=runpy.run_path(str(ROOT/'scripts/backfill-basketball-retained-results.py'))
  recover=backfill['recover_native_espn_halves']
  stamp=dt.datetime(2026,12,1,5,tzinfo=dt.timezone.utc)
  fixture={'id':'espn-basketball-100','provider':'ESPN','date':DAY,'start':'2026-11-30T18:00:00Z',
           'checkedAt':'2026-11-30T22:00:00Z','aId':'11','bId':'22','status':'completed','statusDetail':'Final/2OT',
           'score':[78,75],'winner':1,'periodScores':[[35,30,5,8],[32,33,5,5]],'prices':[1.8,2.0],
           'halfScores':None,'fieldEvidence':{'country':{'provider':'ESPN'}}}
  def sports_fixture(mid, **updates):
   f={**copy.deepcopy(fixture),**updates,'id':f'espn-basketball-{mid}'}
   feed='mens-college-basketball'
   f['source']=f'https://www.espn.com/{feed}/game/_/gameId/{mid}'
   f['sourceContexts']=[{'provider':'ESPN','leagueSlug':feed,'feed':f'basketball/{feed}','source':f['source'],'teamIds':[f['aId'],f['bId']]}]
   return f
  first=sports_fixture(100)
  future=sports_fixture(101,checkedAt='2026-12-02T00:00:00Z')
  wrong_day=sports_fixture(102,start='2026-11-30T16:59:00Z')
  not_tied=sports_fixture(103,periodScores=[[35,31,4,8],[32,33,5,5]])
  duplicate=sports_fixture(104)
  existing=sports_fixture(105,halfScores=[[35,32],[30,33]],halfScoreBasis='reported_halves')
  unresolved=sports_fixture(106,aId='-1')
  retained=sports_fixture(107);unrelated=sports_fixture(108)
  old_proof={'provider':'ESPN','source':retained['source'],'sourceMatchId':retained['id'],'checkedAt':'2026-11-30T21:00:00Z'}
  retained['fieldEvidence']['periodScores']=old_proof
  unrelated['fieldEvidence']['periodScores']=old_proof
  rows=[first,future,wrong_day,not_tied,duplicate,copy.deepcopy(duplicate),existing,unresolved,retained,unrelated]
  board={'sport':'basketball','date':DAY,'matches':rows}
  with tempfile.TemporaryDirectory() as tmp:
   dist=pathlib.Path(tmp);path=dist/'sports-daily'/'basketball'/(DAY+'.json.gz')
   B['M']['save'](path,board);raw=path.read_bytes()
   preview=recover(DAY,dist,now=stamp)
   self.assertEqual((preview['proposedHalves'],preview['verifiedSavedHalves']),(2,0))
   self.assertEqual(path.read_bytes(),raw)
   applied=recover(DAY,dist,True,stamp)
   self.assertEqual(applied['verifiedSavedHalves'],2)
   saved=B['M']['read'](path,{})
   self.assertEqual(saved['matches'][1:-2],rows[1:-2])
   self.assertEqual(saved['matches'][-1],unrelated)
   recovered=saved['matches'][0]
   self.assertEqual(recovered['halfScores'],[[35,32],[30,33]])
   self.assertEqual(recovered['score'],[78,75])
   self.assertEqual(recovered['prices'],first['prices'])
   self.assertEqual(recovered['halfScoreBasis'],'reported_halves')
   self.assertEqual(recovered['fieldEvidence']['halfScores']['checkedAt'],first['checkedAt'])
   self.assertTrue(recovered['fieldEvidence']['halfScores']['overtimeExcluded'])
   self.assertEqual(recovered['fieldEvidence']['country'],first['fieldEvidence']['country'])
   retained_row=saved['matches'][-2]
   self.assertEqual(retained_row['halfScores'],[[35,32],[30,33]])
   self.assertEqual(retained_row['fieldEvidence']['periodScores'],old_proof)
   self.assertEqual(retained_row['fieldEvidence']['halfScores']['checkedAt'],old_proof['checkedAt'])
   stored_bytes=path.read_bytes()
   self.assertEqual(recover(DAY,dist,True,stamp)['proposedHalves'],0)
   self.assertEqual(path.read_bytes(),stored_bytes)
 def test_recent_retained_backfill(self):
  backfill=runpy.run_path(str(ROOT/'scripts/backfill-basketball-retained-results.py'))
  self.assertEqual(backfill['recent_dates'](dt.datetime(2026,11,30,17,tzinfo=dt.timezone.utc)),['2026-11-29','2026-11-30',DAY])
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp)/'dist';d.mkdir();can=d/'sports-daily'/'basketball'/(DAY+'.json.gz')
   src=d/'basketball-api'/(DAY+'.json.gz')
   g=G['game']();g['teams']['home']['id']=1;g['teams']['away']['id']=2
   board=G['board']();doc=B['snapshot']([g],board['matches'],DAY,STAMP)
   B['M']['save'](can,board);B['M']['save'](src,doc)
   prior=can.read_bytes();source_before=src.read_bytes()
   results=backfill['run_recent'](d,False,STAMP)
   self.assertEqual([r['status'] for r in results],['no_retained_snapshot','no_retained_snapshot','ok'])
   self.assertEqual(results[-1]['changedFixtures'],1)
   self.assertEqual(can.read_bytes(),prior)
   results=backfill['run_recent'](d,True,STAMP)
   self.assertTrue(results[-1]['saved'])
   self.assertEqual(src.read_bytes(),source_before)
   self.assertEqual(B['M']['read'](can,{})['matches'][0]['halfScores'],[[40,30],[40,30]])
   self.assertFalse(backfill['run_recent'](d,True,STAMP)[-1]['saved'])
 def test_retained_recovery_round_summary(self):
  summarize=runpy.run_path(str(ROOT/'scripts/backfill-basketball-retained-results.py'))['summarize_round']
  impact={'completedRows':10,'beforeCompleteRows':7,'proposedCompleteRows':9,'additionalCompleteRows':2,'persistedCompleteRows':9,'persistenceVerified':True}
  saved={'date':DAY,'status':'ok','saved':True,'readbackVerified':True,'protectedFieldsVerified':True,'coverageImpact':impact,'changes':[{'canonicalId':'private-id'}]}
  preview={**saved,'date':'2026-11-30','saved':False,'coverageImpact':{**impact,'persistedCompleteRows':7,'persistenceVerified':False}}
  missing={'date':'2026-11-29','status':'no_retained_snapshot','saved':False}
  bad={**saved,'date':'2026-11-28','readbackVerified':False,'historicalSlot':True}
  report=summarize([saved,preview,missing,bad],STAMP)
  self.assertEqual(report['status'],'partial')
  self.assertEqual(report['proposedAdditionalCompleteRows'],6)
  self.assertEqual(report['verifiedAdditionalCompleteRows'],2)
  self.assertEqual(report['verifiedSavedDates'],1)
  self.assertEqual(report['unavailableDates'],1)
  self.assertEqual(report['failedDates'],1)
  self.assertIsNone(report['days'][2]['verifiedAdditionalCompleteRows'])
  self.assertIsNone(report['days'][3]['verifiedAdditionalCompleteRows'])
  self.assertNotIn('private-id',str(report))
  self.assertEqual(summarize([saved],STAMP)['status'],'ok')
 def test_rolling_history_backfill(self):
  backfill=runpy.run_path(str(ROOT/'scripts/backfill-basketball-retained-results.py'))
  now=STAMP+dt.timedelta(days=10)
  tz=dt.timezone(dt.timedelta(hours=7))
  def offset(t):return (t.astimezone(tz).date()-dt.date.fromisoformat(backfill['historical_date'](t))).days
  offsets=[offset(now+dt.timedelta(hours=i)) for i in range(240)]
  self.assertEqual(set(offsets),set(range(3,91)))
  self.assertEqual(sum(v>30 for v in offsets),60)
  self.assertEqual(set(v for v in offsets[:40] if v<=30),set(range(3,31)))
  # Choose the hour that revisits the synthetic retained fixture date.
  now=next(t for t in (STAMP+dt.timedelta(days=3,hours=i) for i in range(27*24)) if backfill['historical_date'](t)==DAY)
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp)/'dist';d.mkdir()
   out=backfill['run_rolling'](d,False,now)
   self.assertEqual(len(out),4);self.assertEqual(out[-1]['status'],'no_retained_snapshot')
   self.assertFalse(out[-1]['saved']);self.assertEqual(out[-1]['date'],DAY)
   g=G['game']();g['teams']['home']['id']=1;g['teams']['away']['id']=2
   board=G['board']();doc=B['snapshot']([g],board['matches'],DAY,STAMP)
   can=d/'sports-daily'/'basketball'/(DAY+'.json.gz');src=d/'basketball-api'/(DAY+'.json.gz')
   B['M']['save'](can,board);B['M']['save'](src,doc)
   original=can.read_bytes();source=src.read_bytes()
   preview=backfill['run_rolling'](d,False,now)[-1]
   self.assertTrue(preview['historicalSlot']);self.assertEqual(preview['changedFixtures'],1)
   self.assertEqual(can.read_bytes(),original)
   self.assertTrue(backfill['run_rolling'](d,True,now)[-1]['saved'])
   self.assertEqual(src.read_bytes(),source)
   self.assertFalse(backfill['run_rolling'](d,True,now)[-1]['saved'])
 def test_missing_snapshot_discovery_retry(self):
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp)/'dist';day='2026-11-30';now=dt.datetime.fromisoformat('2026-12-01T10:00:00+07:00')
   start=day+'T10:00:00+07:00'
   row={'id':'betapilive-basketball-123','provider':'Betapilive','source':'https://stats.betapilive.com/basketball/123','date':day,'start':start,'checkedAt':day+'T13:00:00+07:00','a':'Alpha','b':'Beta','competition':'League','status':'completed','score':['80','60'],'winner':1,'periodScores':[[],[]]}
   p=d/'sports-daily'/'basketball'/(day+'.json.gz')
   board={'sport':'basketball','date':day,'matches':[row]}
   save=B['M']['save'];save(p,board)
   choose=B['recent_result_retry_date'];count=B['missing_snapshot_result_gap_count']
   before=p.read_bytes()
   self.assertEqual(count(d,day,now),1)
   self.assertEqual(choose(d,DAY,now),day)
   self.assertIsNone(choose(d,DAY,now,{day:now.isoformat()}))
   self.assertIsNone(choose(d,DAY,now,blocked={day}))
   self.assertEqual(choose(d,DAY,now+dt.timedelta(hours=6),{day:now.isoformat()}),day)
   self.assertEqual(p.read_bytes(),before)
   self.assertFalse((d/'basketball-api'/(day+'.json.gz')).exists())
   for change in ({'sourceConflicts':True},{'provider':'Scores24'},{'checkedAt':'2026-12-02T00:00:00Z'},{'discipline':'ebasketball'}):
    save(p,{**board,'matches':[{**row,**change}]});self.assertEqual(count(d,day,now),0)
   save(p,{**board,'matches':[row,row]});self.assertEqual(count(d,day,now),0)
   save(p,board)
   src=d/'basketball-api'/(day+'.json.gz');src.parent.mkdir(parents=True,exist_ok=True);src.write_bytes(b'corrupt')
   self.assertEqual(count(d,day,now),0)
   empty=B['snapshot']([],board['matches'],day,now-dt.timedelta(hours=6))
   save(src,empty);original=src.read_bytes()
   self.assertEqual(count(d,day,now),1)
   self.assertEqual(choose(d,DAY,now),day)
   self.assertIsNone(choose(d,DAY,now,{day:now.isoformat()}))
   self.assertIsNone(choose(d,DAY,now,blocked={day}))
   self.assertEqual(src.read_bytes(),original)
   for change in ({'checkedAt':(now-dt.timedelta(hours=5,minutes=59)).isoformat()},{'checkedAt':(now+dt.timedelta(hours=1)).isoformat()},{'sourceCount':1},{'sourceCount':False},{'provider':'Other'},{'sourceOnly':False},{'source':'https://example.test/'}):
    save(src,{**empty,**change})
    self.assertEqual(count(d,day,now),0,change)
   save(src,empty)
   self.assertEqual(count(d,day,now),1)
 def test_stale_nonempty_snapshot_discovery(self):
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp)/'dist';day='2026-11-30';now=dt.datetime.fromisoformat('2026-12-01T10:00:00+07:00')
   start=day+'T10:00:00+07:00';at=(now-dt.timedelta(hours=6)).isoformat()
   r={'id':'betapilive-basketball-123','provider':'Betapilive','source':'https://stats.betapilive.com/basketball/match/alpha-beta-123','date':day,'start':start,'checkedAt':day+'T13:00:00+07:00','a':'Alpha','b':'Beta','competition':'League','status':'completed','score':['80','60'],'winner':1,'periodScores':[[],[]]}
   save=B['M']['save'];can=d/'sports-daily'/'basketball'/(day+'.json.gz');src=d/'basketball-api'/(day+'.json.gz')
   save(can,{'sport':'basketball','date':day,'matches':[r]})
   doc=B['snapshot']([],[],day,now-dt.timedelta(hours=6))
   f={'id':'api-basketball-1','sourceMatchId':'1','provider':'API-Basketball','source':doc['source'],'date':day,'start':day+'T15:00:00+07:00','checkedAt':at,'canonicalId':None,'a':'Other A','b':'Other B','aId':1,'bId':2,'leagueId':'12','season':'2026','competition':'Other League','country':'US','sourceStatus':'FT','status':'completed','score':[85,80],'winner':1}
   doc.update(sourceCount=1,matches=[f])
   save(src,doc);before=src.read_bytes()
   count=B['missing_snapshot_result_gap_count']
   self.assertEqual(count(d,day,now),1)
   self.assertEqual(B['recent_result_retry_date'](d,DAY,now),day)
   self.assertIsNone(B['recent_result_retry_date'](d,DAY,now,{day:now.isoformat()}))
   self.assertEqual(src.read_bytes(),before)
   for patch in ({'start':start},{'canonicalId':r['id']},{'checkedAt':now.isoformat()},{'date':'2026-12-01'},{'sourceMatchId':'invalid'},{'source':'https://example.test/'},{'canonicalId':[]}):
    save(src,{**doc,'matches':[{**f,**patch}]});self.assertEqual(count(d,day,now),0,patch)
   save(src,{**doc,'sourceCount':2});self.assertEqual(count(d,day,now),0)
   save(src,{**doc,'sourceCount':2,'matches':[f,f]});self.assertEqual(count(d,day,now),0)
 def test_rolling_isolates_date_errors(self):
  R=runpy.run_path(str(ROOT/'scripts/backfill-basketball-retained-results.py'))
  now=STAMP+dt.timedelta(days=10)
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp)/'dist';planned=R['historical_date'](now)
   for p in (d/'basketball-api'/(planned+'.json.gz'),d/'sports-daily'/'basketball'/(planned+'.json.gz')):
    p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b'fixture marker')
   days=R['recent_dates'](now);calls=[]
   def runner(day,dist,apply,stamp):
    calls.append(day)
    if day in (days[0],planned):raise OSError('private path')
    return {'date':day,'status':'ok','saved':False,'coverageImpact':{'completedRows':1,'beforeCompleteRows':1,'proposedCompleteRows':1,'additionalCompleteRows':0,'persistedCompleteRows':1,'persistenceVerified':False}}
   before={p:p.read_bytes() for p in d.rglob('*.gz')}
   out=R['run_rolling'](d,True,now,runner)
   self.assertEqual(calls,days+[planned])
   self.assertEqual([r['status'] for r in out],['recovery_attempt_failed','ok','ok','recovery_attempt_failed'])
   self.assertIsNone(out[0]['saved']);self.assertIsNone(out[-1]['saved'])
   self.assertTrue(out[-1]['historicalSlot'])
   self.assertNotIn('private path',str(out))
   summary=R['summarize_round'](out,now)
   self.assertEqual(summary['failedDates'],2);self.assertEqual(summary['verifiedAdditionalCompleteRows'],0)
   self.assertEqual([r['verifiedAdditionalCompleteRows'] for r in summary['days']],[None,0,0,None])
   incomplete=R['summarize_round']([{'date':days[1],'status':'ok','saved':False}],now)
   self.assertEqual(incomplete['failedDates'],1)
   self.assertIsNone(incomplete['days'][0]['verifiedAdditionalCompleteRows'])
   self.assertEqual({p:p.read_bytes() for p in d.rglob('*.gz')},before)
   self.assertFalse(R['run_isolated'](planned,d,False,now,runner)['saved'])
 def test_available_historical_slot(self):
  R=runpy.run_path(str(ROOT/'scripts/backfill-basketball-retained-results.py'))
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp)/'dist';tz=dt.timezone(dt.timedelta(hours=7))
   now=next(t for t in (STAMP+dt.timedelta(days=10,hours=i) for i in range(4)) if (t.astimezone(tz).date()-dt.date.fromisoformat(R['historical_date'](t))).days<=30)
   today=now.astimezone(tz).date();planned=R['historical_date'](now)
   offset=(today-dt.date.fromisoformat(planned)).days
   alternate=(today-dt.timedelta(days=3+(offset-3+1)%28)).isoformat()
   deep=(today-dt.timedelta(days=40)).isoformat()
   def paths(day):
    return d/'basketball-api'/(day+'.json.gz'),d/'sports-daily'/'basketball'/(day+'.json.gz')
   def seed(day,both=True):
    for p in paths(day)[:2 if both else 1]:
     p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b'fixture marker')
   seed(deep);seed(alternate,False)
   self.assertEqual(R['available_history_slot'](d,now),(planned,None))
   canonical=paths(planned)[1]
   canonical.parent.mkdir(parents=True,exist_ok=True);canonical.write_bytes(b'fixture marker')
   self.assertEqual(R['available_history_slot'](d,now,require_source=False),(planned,planned))
   self.assertEqual(R['available_history_slot'](d,now),(planned,None))
   seed(alternate)
   self.assertEqual(R['available_history_slot'](d,now),(planned,alternate))
   before={p:p.read_bytes() for p in d.rglob('*.gz')}
   # A bad candidate is reported, never silently replaced by another
   # archive after parsing. Still only one historical processing slot.
   out=R['run_rolling'](d,False,now)
   self.assertEqual(len(out),4);self.assertEqual(out[-1]['date'],alternate)
   self.assertTrue(out[-1]['historicalFallbackUsed'])
   self.assertEqual(out[-1]['plannedHistoricalDate'],planned)
   self.assertFalse(out[-1]['saved'])
   self.assertEqual({p:p.read_bytes() for p in d.rglob('*.gz')},before)
   seed(planned)
   self.assertEqual(R['available_history_slot'](d,now),(planned,planned))
 def test_scores24_missing_snapshot_discovery(self):
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp)/'dist';day='2026-11-30';now=dt.datetime.fromisoformat('2026-12-01T10:00:00+07:00')
   url='https://scores24.live/en/basketball/m-alpha-beta'
   ctx={'provider':'Scores24','providerMatchId':'123','leagueSlug':'test-league','tableKey':'Scores24|basketball|test-league','teamIds':['1','2'],'sourceTeamIds':['1','2'],'source':url,'leagueName':'League'}
   row={'id':'scores24-basketball-123','provider':'Scores24','source':url,'date':day,'start':day+'T10:00:00+07:00','checkedAt':day+'T13:00:00+07:00','a':'Alpha','b':'Beta','aId':'1','bId':'2','competition':'League','status':'completed','score':['80','60'],'winner':1,'periodScores':[['20']*4,['15']*4],'sourceContexts':[ctx]}
   p=d/'sports-daily'/'basketball'/(day+'.json.gz');board={'sport':'basketball','date':day,'matches':[row]}
   save=B['M']['save'];count=B['missing_snapshot_result_gap_count'];choose=B['recent_result_retry_date']
   save(p,board);before=p.read_bytes()
   self.assertEqual(count(d,day,now),1)
   self.assertEqual(choose(d,DAY,now),day)
   self.assertIsNone(choose(d,DAY,now,{day:now.isoformat()}))
   self.assertEqual(p.read_bytes(),before)
   for change in ({'source':'https://example.test/'},{'sourceContexts':[]},{'sourceContexts':[ctx,ctx]},{'aId':'2'},{'sourceConflicts':True},{'halfScores':[[40,30],[40,30]]},{'sourceContexts':[{**ctx,'leagueSlug':'wrong'}]},{'sourceContexts':[{**ctx,'teamIds':['2','1']}]}):
    save(p,{**board,'matches':[{**row,**change}]});self.assertEqual(count(d,day,now),0,change)
 def test_deep_history_backfill(self):
  backfill=runpy.run_path(str(ROOT/'scripts/backfill-basketball-retained-results.py'))
  now=next(t for t in (STAMP+dt.timedelta(days=31,hours=i) for i in range(60*24)) if backfill['historical_date'](t)==DAY)
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp)/'dist';g=G['game']()
   g['teams']['home']['id']=1;g['teams']['away']['id']=2
   board=G['board']();src=d/'basketball-api'/(DAY+'.json.gz');can=d/'sports-daily'/'basketball'/(DAY+'.json.gz')
   B['M']['save'](src,B['snapshot']([g],board['matches'],DAY,STAMP))
   out=backfill['run_rolling'](d,True,now)
   self.assertEqual(len(out),4);self.assertEqual(out[-1]['status'],'no_retained_snapshot')
   self.assertFalse(can.exists())
   B['M']['save'](can,board);source=src.read_bytes()
   out=backfill['run_rolling'](d,True,now)
   self.assertTrue(out[-1]['saved']);self.assertEqual(out[-1]['date'],DAY)
   self.assertEqual(src.read_bytes(),source)
   self.assertFalse(backfill['run_rolling'](d,True,now)[-1]['saved'])
 def test_retained_result_reversal(self):
  g=G['game']();g['teams']['home']['id']=1;g['teams']['away']['id']=2
  b=G['board']();r=b['matches'][0]
  r.update(a='Beta',b='Alpha',score=['60','80'],winner=2)
  doc=B['snapshot']([g],b['matches'],DAY,STAMP)
  self.assertEqual(B['recover_retained_results'](b,doc,STAMP)['changedFixtures'],1)
  self.assertEqual(r['periodScores'],[['15']*4,['20']*4])
  self.assertEqual(r['halfScores'],[[30,40],[30,40]])
 def test_persist_and_retain(self):
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp)/'dist';d.mkdir();p=d/'sports-daily'/'basketball'/(DAY+'.json.gz')
   B['M']['save'](p,G['board']())
   out=B['publish'](d,[G['game']()],DAY,STAMP)
   self.assertEqual(out['normalized'],1);self.assertEqual(out['gameRecovery']['periodScores'],1)
   path=d/'basketball-api'/(DAY+'.json.gz');old=path.read_bytes()
   self.assertFalse(B['publish'](d,[],DAY,STAMP)['saved'])
   self.assertEqual(path.read_bytes(),old)
   self.assertEqual(len(B['M']['read'](p,{})['matches']),1)
 def test_refresh_upserts_missing_fields_from_prior_observation(self):
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp)/'dist';d.mkdir();p=d/'sports-daily'/'basketball'/(DAY+'.json.gz')
   path=d/'basketball-api'/(DAY+'.json.gz')
   g=G['game']();g['teams']['home']['id']=1;g['teams']['away']['id']=2
   # Provider final arrived before the canonical board was available.
   self.assertTrue(B['publish'](d,[g],DAY,STAMP)['saved'])
   source_before=path.read_bytes()
   board=G['board']();B['M']['save'](p,board)
   later=STAMP+dt.timedelta(hours=1)
   out=B['publish'](d,[],DAY,later)
   self.assertFalse(out['saved']);self.assertEqual(path.read_bytes(),source_before)
   self.assertEqual(out['retainedRecovery']['changedFixtures'],1)
   self.assertEqual(out['recoveryVerification']['status'],'verified')
   saved=B['M']['read'](p,{})['matches'][0]
   self.assertEqual(saved['halfScores'],[[40,30],[40,30]])
   self.assertEqual(saved['fieldEvidence']['halfScores']['checkedAt'],STAMP.isoformat())
   self.assertEqual(saved['fieldEvidence']['halfScores']['recoveryMode'],'retained_source_snapshot')
   for key in ('id','score','winner','status','prices'):
    self.assertEqual(saved[key],board['matches'][0][key])
   before=p.read_bytes()
   self.assertEqual(B['publish'](d,[],DAY,later)['retainedRecovery']['changedFixtures'],0)
   self.assertEqual(p.read_bytes(),before)
   # A new unrelated valid fixture can replace the daily source snapshot
   # without preventing the prior verified result from filling missing fields.
   B['M']['save'](p,board)
   other=copy.deepcopy(g);other['id']=20;other['teams']['home']['name']='Gamma'
   out=B['publish'](d,[other],DAY,later)
   self.assertTrue(out['saved'])
   self.assertEqual(out['retainedRecovery']['changedFixtures'],1)
   self.assertEqual(B['M']['read'](path,{})['matches'][0]['sourceMatchId'],'20')
   self.assertEqual(B['M']['read'](p,{})['matches'][0]['halfScores'],[[40,30],[40,30]])
   # A conflicting canonical final must never be replaced.
   B['M']['save'](path,B['snapshot']([g],[],DAY,STAMP))
   conflict=G['board']();conflict['matches'][0]['score']=['81','60']
   B['M']['save'](p,conflict);before=p.read_bytes()
   self.assertEqual(B['publish'](d,[],DAY,later)['retainedRecovery']['changedFixtures'],0)
   self.assertEqual(p.read_bytes(),before)
 def test_conflicting_successive_finals_defer_enrichment(self):
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp)/'dist';d.mkdir();p=d/'sports-daily'/'basketball'/(DAY+'.json.gz')
   path=d/'basketball-api'/(DAY+'.json.gz')
   g=G['game']();g['teams']['home']['id']=1;g['teams']['away']['id']=2
   old=B['snapshot']([g],[],DAY,STAMP)
   later=STAMP+dt.timedelta(hours=1)
   changed_score=copy.deepcopy(g);changed_score['scores']['home'].update(quarter_1=21,total=81)
   changed_parts=copy.deepcopy(g);changed_parts['scores']['home'].update(quarter_1=21,quarter_2=19)
   regression=copy.deepcopy(g);regression['status']['short']='NS'
   changed_team=copy.deepcopy(g);changed_team['teams']['home']['id']=3
   for fresh,reason in ((changed_score,'final_total_changed'),(changed_parts,'verified_breakdown_changed'),(regression,'final_lifecycle_regression'),(changed_team,'source_identity_changed')):
    B['M']['save'](path,old);B['M']['save'](p,G['board']())
    before=p.read_bytes()
    out=B['publish'](d,[fresh],DAY,later)
    self.assertTrue(out['saved'])
    self.assertEqual(out['observationConflicts']['counts'],{reason:1})
    self.assertEqual(out['observationConflicts']['blockedSourceIds'],['10'])
    self.assertTrue(out['observationConflicts']['countsReconciled'])
    self.assertEqual(out['retainedRecovery']['changedFixtures'],0)
    self.assertEqual(p.read_bytes(),before)
   B['conflict_queue_path'](d,DAY).unlink()
   # Missing periods are not contradictory evidence. The verified prior
   # observation can still supply its missing detail on the same run.
   incomplete=copy.deepcopy(g)
   for side in ('home','away'):
    incomplete['scores'][side]['quarter_1']=None
   B['M']['save'](path,old);B['M']['save'](p,G['board']())
   out=B['publish'](d,[incomplete],DAY,later)
   self.assertEqual(out['observationConflicts']['blockedCount'],0)
   self.assertEqual(out['retainedRecovery']['changedFixtures'],1)
   self.assertEqual(B['M']['read'](p,{})['matches'][0]['halfScores'],[[40,30],[40,30]])
   # A prior newer snapshot cannot authorize fresh writes from an older run.
   B['M']['save'](path,B['snapshot']([g],[],DAY,later));B['M']['save'](p,G['board']())
   before=p.read_bytes()
   out=B['publish'](d,[g],DAY,STAMP)
   self.assertEqual(out['sourceSnapshotStatus'],'newer_snapshot_retained')
   self.assertEqual(out['gameRecovery'],{})
   self.assertEqual(p.read_bytes(),before)
 def test_persistent_conflict_queue_blocks_all_recovery_paths(self):
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp)/'dist';p=d/'sports-daily'/'basketball'/(DAY+'.json.gz')
   path=d/'basketball-api'/(DAY+'.json.gz')
   g=G['game']();g['teams']['home']['id']=1;g['teams']['away']['id']=2
   changed=copy.deepcopy(g);changed['scores']['home'].update(quarter_1=21,quarter_2=19)
   B['M']['save'](path,B['snapshot']([g],[],DAY,STAMP))
   B['M']['save'](p,G['board']())
   later=STAMP+dt.timedelta(hours=1)
   out=B['publish'](d,[changed],DAY,later)
   self.assertEqual(out['conflictQueue']['activeCount'],1)
   queue=B['conflict_queue_path'](d,DAY)
   first=queue.read_bytes();before=p.read_bytes()
   # A later identical contradictory response must not silently release it.
   out=B['publish'](d,[changed],DAY,later+dt.timedelta(hours=1))
   self.assertEqual(out['observationConflicts']['blockedCount'],0)
   self.assertEqual(out['conflictQueue']['activeCount'],1)
   self.assertEqual(queue.read_bytes(),first)
   self.assertEqual(p.read_bytes(),before)
   # The hourly sequential recovery path must respect the same durable state.
   run=runpy.run_path(str(ROOT/'scripts/backfill-basketball-retained-results.py'))['run']
   result=run(DAY,d,True,later+dt.timedelta(hours=2))
   self.assertEqual(result['conflictQueue']['activeCount'],1)
   self.assertEqual(result['changedFixtures'],0);self.assertFalse(result['saved'])
   self.assertEqual(p.read_bytes(),before)
   out=B['publish'](d,[],DAY,later+dt.timedelta(hours=3))
   self.assertEqual(out['conflictQueue']['activeCount'],1)
   self.assertEqual(queue.read_bytes(),first)
   self.assertEqual(B['read_conflict_queue'](d,'2026-12-02'),({},'missing'))
   # Unreadable quarantine must not be replaced or bypassed.
   queue.write_text('{broken')
   source_before=path.read_bytes()
   out=B['publish'](d,[g],DAY,later+dt.timedelta(hours=4))
   self.assertEqual(out['sourceSnapshotStatus'],'conflict_queue_unavailable')
   self.assertFalse(out['saved']);self.assertTrue(out['conflictQueue']['enrichmentBlocked'])
   self.assertEqual(path.read_bytes(),source_before)
   self.assertEqual(p.read_bytes(),before);self.assertEqual(queue.read_text(),'{broken')
   self.assertEqual(run(DAY,d,True,later+dt.timedelta(hours=4))['status'],'conflict_queue_unavailable')
 def test_conflict_recheck_and_spare_retry(self):
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp)/'dist';p=d/'sports-daily'/'basketball'/(DAY+'.json.gz')
   path=d/'basketball-api'/(DAY+'.json.gz')
   g=G['game']();g['teams']['home']['id']=1;g['teams']['away']['id']=2
   changed=copy.deepcopy(g);changed['status']['short']='NS'
   board=G['board']()
   board['matches'][0].update(provider='Scores24',periodScores=[['20']*4,['15']*4])
   B['M']['save'](p,board)
   B['M']['save'](path,B['snapshot']([g],board['matches'],DAY,STAMP))
   later=STAMP+dt.timedelta(hours=1)
   out=B['publish'](d,[changed],DAY,later)
   self.assertEqual(out['conflictRecheck']['counts'],{'awaiting_fresh_observation':1})
   queue=B['conflict_queue_path'](d,DAY);before=queue.read_bytes()
   tomorrow=dt.datetime.fromisoformat('2026-12-02T10:00:00+07:00')
   choose=B['recent_result_retry_date']
   self.assertEqual(choose(d,'2026-12-02',tomorrow),DAY)
   self.assertIsNone(choose(d,'2026-12-02',tomorrow,{DAY:tomorrow.isoformat()}))
   self.assertIsNone(choose(d,'2026-12-02',tomorrow,blocked={DAY}))
   out=B['publish'](d,[g],DAY,later+dt.timedelta(hours=1))
   self.assertEqual(out['conflictRecheck']['counts'],{'corroborated_review_candidate':1})
   self.assertEqual(out['conflictRecheck']['retryCandidateCount'],0)
   self.assertEqual(out['conflictQueue']['activeCount'],1)
   self.assertEqual(queue.read_bytes(),before)
   self.assertEqual(B['M']['read'](p,{}),board)
   self.assertIsNone(choose(d,'2026-12-02',tomorrow))
   entries,status=B['read_conflict_queue'](d,DAY)
   doc=B['M']['read'](path,{})
   c=board['matches'][0]
   review=B['conflict_recheck_report']
   for bad,reason in (({**c,'score':['81','60']},'canonical_final_disagreement'),
                      ({**c,'periodScores':[[],[]]},'canonical_breakdown_review'),
                      ({**c,'fieldEvidence':{'periodScores':{'provider':'API-Basketball'}}},'independent_period_evidence_review')):
    a=review(entries,status,doc,[bad],tomorrow)
    self.assertEqual(a['counts'],{reason:1})
    self.assertTrue(a['countsReconciled'])
   self.assertEqual(review(entries,status,{**doc,'matches':[{**doc['matches'][0],'canonicalId':[]}]},[c],tomorrow)['counts'],{'awaiting_fresh_observation':1})
   self.assertEqual(queue.read_bytes(),before)
 def test_verified_lifecycle_release_and_receipt(self):
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp)/'dist';p=d/'sports-daily'/'basketball'/(DAY+'.json.gz')
   path=d/'basketball-api'/(DAY+'.json.gz')
   g=G['game']();g['teams']['home']['id']=1;g['teams']['away']['id']=2
   g['league'].update(id=37,name='Korisliiga',season='2026-2027');g['country']['name']='Finland'
   regressed=copy.deepcopy(g);regressed['status']['short']='NS'
   board=G['board']();c=board['matches'][0]
   c.update(id='scores24-basketball-test1',aId='s1',bId='s2',provider='Scores24',country='Finland',competition='Finland. Korisliiga',gender='men',periodScores=[['20']*4,['15']*4],source='https://scores24.live/en/basketball/m-test1',checkedAt=STAMP.isoformat())
   c['sourceContexts']=[{'provider':'Scores24','providerMatchId':'test1','teamIds':['s1','s2'],'sourceTeamIds':['s1','s2'],'leagueName':c['competition'],'source':c['source']}]
   B['M']['save'](p,board)
   old=B['snapshot']([g],board['matches'],DAY,STAMP)
   self.assertEqual(old['matches'][0]['canonicalId'],c['id'])
   B['M']['save'](path,old)
   later=STAMP+dt.timedelta(hours=1);fresh=later+dt.timedelta(hours=1)
   first=B['publish'](d,[regressed],DAY,later)
   self.assertEqual(first['conflictQueue']['activeCount'],1)
   self.assertEqual(first['conflictResolution']['releasedCount'],0)
   # Repeated source evidence alone, or a stale independent final, is insufficient.
   self.assertEqual(B['publish'](d,[g],DAY,fresh)['conflictResolution']['releasedCount'],0)
   current=B['snapshot']([g],board['matches'],DAY,fresh)
   release=B['resolve_verified_lifecycle_conflicts']
   queue=B['conflict_queue_path'](d,DAY);before=queue.read_bytes()
   native={**c,'checkedAt':(later+dt.timedelta(minutes=30)).isoformat()}
   for bad in ({**native,'fieldEvidence':{'periodScores':{'provider':'API-Basketball'}}},
               {**native,'sourceContexts':[]},{**native,'periodScores':[['21','19','20','20'],['15']*4]},
               {**native,'country':'Sweden'},{**native,'source':'https://invalid.example'},
               {**native,'halfScores':[[41,30],[39,30]]}):
    self.assertEqual(release(d,DAY,current,[bad],fresh,set())[2],[])
    self.assertEqual(queue.read_bytes(),before)
   self.assertEqual(release(d,DAY,current,[native],fresh,{'10'})[2],[])
   self.assertEqual(release(d,DAY,current,[native,native],fresh,set())[2],[])
   board['matches'][0]=native;B['M']['save'](p,board)
   out=B['publish'](d,[g],DAY,fresh+dt.timedelta(hours=1))
   self.assertEqual(out['conflictResolution']['releasedSourceIds'],['10'])
   self.assertEqual(out['conflictQueue']['activeCount'],0)
   state,status=B['read_conflict_state'](d,DAY)
   self.assertEqual(status,'ok');self.assertEqual(state['entries'],{})
   self.assertEqual(len(state['resolutions']),1)
   receipt=state['resolutions'][0]
   self.assertEqual(receipt['originalConflict']['reasons'],['final_lifecycle_regression'])
   self.assertEqual(receipt['canonicalId'],c['id'])
   saved=B['M']['read'](p,{})['matches'][0]
   self.assertEqual(saved['score'],c['score']);self.assertEqual(saved['winner'],c['winner'])
   self.assertEqual(saved['prices'],c['prices'])
   self.assertEqual(saved['halfScores'],[[40,30],[40,30]])
   # A second conflict for the same source ID creates a new active entry
   # without deleting the earlier resolution receipt.
   reopened=B['publish'](d,[regressed],DAY,fresh+dt.timedelta(hours=2))
   self.assertEqual(reopened['conflictQueue']['activeCount'],1)
   again,status=B['read_conflict_state'](d,DAY)
   self.assertEqual(status,'ok');self.assertEqual(again['resolutions'],[receipt])
   self.assertEqual(again['entries']['10']['firstDetectedAt'],(fresh+dt.timedelta(hours=2)).isoformat())
 def test_conflict_queue_records_all_ids_not_only_examples(self):
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp)/'dist'
   g=G['game']();g['teams']['home']['id']=1;g['teams']['away']['id']=2
   old=B['snapshot']([{**g,'id':i} for i in range(1,36)],[],DAY,STAMP)
   later=STAMP+dt.timedelta(hours=1)
   changed=copy.deepcopy(g);changed['status']['short']='NS'
   new=B['snapshot']([{**changed,'id':i} for i in range(1,36)],[],DAY,later)
   audit=B['observation_conflicts'](old,new,later)
   self.assertEqual(audit['blockedCount'],35);self.assertEqual(len(audit['examples']),30)
   entries,status=B['update_conflict_queue'](d,DAY,audit,later)
   self.assertEqual(status,'ok');self.assertEqual(len(entries),35)
   self.assertEqual(B['read_conflict_queue'](d,DAY),(entries,'ok'))
 def test_result_completeness_monitor(self):
  base=G['board']()['matches'][0]
  full={**base,'periodScores':[['20']*4,['15']*4],'halfScores':[[40,30],[40,30]]}
  rows=[full,{**full,'id':'missing-half','halfScores':None},{**base,'id':'missing-periods'},
        {**full,'id':'conflict','halfScores':[[41,30],[39,30]]},
        {**full,'id':'invalid-final','winner':2},
        {**full,'id':'format','periodScores':[['40','40'],['30','30']]},
        {**full,'id':'duplicate'},{**full,'id':'duplicate'},
        {**base,'id':'scheduled','status':'scheduled'}]
  before=copy.deepcopy(rows);audit=B['result_completeness'](rows,DAY)
  self.assertEqual(audit['completedRows'],8)
  self.assertEqual(audit['completeRows'],1)
  self.assertEqual(audit['completePct'],12.5)
  self.assertEqual(audit['counts'],{'complete':1,'conflict_review':1,'format_unverified':1,'identity_review':2,'invalid_final':1,'missing_halves':1,'missing_or_invalid_periods':1})
  self.assertTrue(audit['countsReconciled']);self.assertEqual(rows,before)
  self.assertIsNone(B['result_completeness']([],DAY)['completePct'])
  # Men's NCAA requires verified ESPN format, not four inferred quarters.
  men={**full,'id':'espn-basketball-123','competition':"NCAA Men's Basketball",'gender':'men',
       'provider':'ESPN','source':'https://www.espn.com/mens-college-basketball/game/_/gameId/123',
       'checkedAt':STAMP.isoformat(),'aId':'1','bId':'2','statusDetail':'Final',
       'periodScores':[['40','40'],['30','30']]}
  men['sourceContexts']=[{'provider':'ESPN','feed':'basketball/mens-college-basketball','leagueSlug':'mens-college-basketball','teamIds':['1','2'],'source':men['source']}]
  before=copy.deepcopy(men)
  self.assertEqual(B['result_completeness']([men],DAY)['counts'],{'complete':1})
  self.assertEqual(men,before)
  self.assertEqual(B['result_completeness']([{**men,'halfScores':None}],DAY)['counts'],{'missing_halves':1})
  self.assertEqual(B['result_completeness']([{**men,'provider':'Unknown'}],DAY)['counts'],{'format_unverified':1})
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp)/'dist';d.mkdir();p=d/'sports-daily'/'basketball'/(DAY+'.json.gz')
   B['M']['save'](p,G['board']())
   result=B['publish'](d,[G['game']()],DAY,STAMP)
   self.assertEqual(result['resultCompleteness']['completePct'],100.0)
   p.unlink()
   self.assertEqual(B['publish'](d,[],DAY,STAMP)['resultCompleteness']['status'],'canonical_unavailable')
 def test_verified_multi_overtime_result_completeness(self):
  base=G['board']()['matches'][0]
  for league,competition,gender in [('nba','NBA','men'),('wnba','WNBA','women'),('womens-college-basketball',"NCAA Women's Basketball",'women')]:
   source='https://www.espn.com/'+league+'/game/_/gameId/123'
   row={**base,'id':'espn-basketball-123','competition':competition,'gender':gender,
        'provider':'ESPN','source':source,'checkedAt':STAMP.isoformat(),'aId':'1','bId':'2',
        'statusDetail':'Final/2OT','periodScores':[['20','20','20','20','10','9'],['20','20','20','20','10','7']],
        'score':['99','97'],'winner':1,'halfScores':[[40,40],[40,40]],'fieldEvidence':{}}
   row['sourceContexts']=[{'provider':'ESPN','feed':'basketball/'+league,'leagueSlug':league,'teamIds':['1','2'],'source':source}]
   before=copy.deepcopy(row)
   self.assertEqual(B['result_completeness']([row],DAY)['counts'],{'complete':1})
   self.assertEqual(row,before)
   self.assertEqual(B['result_completeness']([{**row,'halfScores':None}],DAY)['counts'],{'missing_halves':1})
   self.assertEqual(B['result_completeness']([{**row,'halfScores':[[39,40],[41,40]]}],DAY)['counts'],{'conflict_review':1})
   self.assertEqual(B['result_completeness']([{**row,'statusDetail':'Final/OT'}],DAY)['counts'],{'format_unverified':1})
   self.assertEqual(B['result_completeness']([{**row,'sourceContexts':None}],DAY)['counts'],{'format_unverified':1})
   self.assertEqual(B['result_completeness']([{**row,'periodScores':[['20','20','20','19','11','9'],['20','20','20','20','10','7']]}],DAY)['counts'],{'format_unverified':1})
 def test_basketball_coverage_history_actual_observations(self):
  history=runpy.run_path(str(ROOT/'scripts/report-basketball-recovery-health.py'))['coverage_history']
  summary={'days':[{'date':DAY,'canonicalStatus':'ok','completedRows':10,'completeRows':8}]}
  first=history(None,summary,STAMP)
  self.assertEqual(len(first['points']),1)
  self.assertEqual(first['points'][0]['date'],DAY)
  self.assertEqual(first['points'][0]['completeRows'],8)
  later=STAMP+dt.timedelta(minutes=15)
  second=history(first,{'days':[{'date':DAY,'canonicalStatus':'ok','completedRows':20,'completeRows':19}]},later)
  self.assertEqual(len(second['points']),1)
  self.assertEqual(second['points'][0]['completeRows'],19)
  self.assertEqual(second['points'][0]['observedAt'],later.isoformat())
  gap=history(second,{'days':[]},later+dt.timedelta(hours=2))
  self.assertEqual(len(gap['points']),2)
  self.assertIsNone(gap['points'][-1]['completedRows'])
  self.assertIsNone(gap['points'][-1]['completeRows'])
  next_day=history(gap,{'days':[{'date':DAY,'canonicalStatus':'ok','completedRows':999,'completeRows':999},{'date':'2026-12-02','canonicalStatus':'ok','completedRows':5,'completeRows':3}]},STAMP+dt.timedelta(days=1))
  self.assertEqual(len(next_day['points']),3)
  self.assertEqual(next_day['points'][-1]['completedRows'],5)
  self.assertEqual(next_day['points'][-1]['date'],'2026-12-02')
  expired=history(next_day,{'days':[]},STAMP+dt.timedelta(days=32))
  self.assertEqual(len(expired['points']),1)
  self.assertIsNone(expired['points'][0]['completeRows'])
  invalid={**first,'points':[{'observedAt':STAMP.isoformat(),'date':'2026-11-30','completedRows':999,'completeRows':999},{'observedAt':(STAMP+dt.timedelta(hours=1)).isoformat(),'date':DAY,'completedRows':5,'completeRows':5}]}
  self.assertEqual(history(invalid,summary,STAMP)['points'],first['points'])
 def test_actionable_recovery_health_alerts(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=pathlib.Path(tmp);d=root/'dist';p=d/'sports-daily'/'basketball'/(DAY+'.json.gz')
   g=G['game']();g['teams']['home']['id']=1;g['teams']['away']['id']=2
   B['M']['save'](p,G['board']())
   B['publish'](d,[g],DAY,STAMP)
   monitor=runpy.run_path(str(ROOT/'scripts/report-basketball-recovery-health.py'))['build']
   now=STAMP+dt.timedelta(hours=1)
   # Synthetic successful public readback isolates the recovery alert test
   # from the independent publication health monitor.
   proof={'currentDayPublicationVerified':True,'readbackAt':now.isoformat(),'sportsDaily':{'basketball':{'date':now.astimezone(__import__('zoneinfo').ZoneInfo('Asia/Bangkok')).date().isoformat(),'matches':1,'readbackVerified':True}},'basketballDashboard':{'allDashboardAssetsVerified':True}}
   B['M']['save'](root/'data'/'github-readback.json',proof)
   first=monitor(root,now,False)
   self.assertEqual(first['activeAlerts'],{})
   self.assertEqual(first['days'][DAY]['trackedFields'],4)
   board=B['M']['read'](p,{});row=board['matches'][0];row.pop('halfScores')
   B['M']['save'](p,board)
   report={'sports':{'basketball':{'mode':'approved_supplement','attemptedAt':now.isoformat(),'status':'failed','sourceBoard':{'recoveryVerification':{'status':'canonical_readback_failed'}}}}}
   B['M']['save'](root/'data'/'api-sports-extra-probe-report.json',report)
   first=monitor(root,now,False)
   expected={'recovered_field_integrity_review|'+DAY,'completed_result_coverage_below_95pct|'+DAY,'verified_recovered_fields_missing|'+DAY,'collector_failed|collector','canonical_readback_failed|collector:sourceBoard'}
   self.assertEqual(set(first['newAlertKeys']),expected)
   self.assertEqual(set(first['activeAlerts']),expected)
   public=B['M']['read'](d/'basketball-api'/'recovery-health.json.gz',{})
   self.assertEqual(public['activeAlertCount'],5)
   self.assertEqual(first['days'][DAY]['fieldIntegrity']['missingFields'],1)
   self.assertEqual(first['activeAlerts']['verified_recovered_fields_missing|'+DAY]['count'],1)
   self.assertEqual(first['days'][DAY]['resultCompleteness']['completePct'],0)
   self.assertEqual(public['days'][-1]['reviewFields'],1)
   # Main also publishes the allowlisted aggregate period priority report.
   expected_public={'schema','sport','checkedAt','lastStoredSourceObservationAt','activeAlertCount','newAlertCount','days','scope','collectorEfficiency'}
   report_module=runpy.run_path(str(ROOT/'scripts/report-basketball-recovery-health.py'))
   if 'period_recovery_priority' in report_module:
    expected_public.add('periodRecoveryPriority')
    self.assertEqual(public['periodRecoveryPriority'],report_module['period_recovery_priority'](public['days']))
   expected_public.add('publicationHealth')
   self.assertEqual(public['publicationHealth']['state'],'within_two_hours')
   self.assertEqual(public['publicationHealth']['publishedRows'],1)
   if 'upcoming_market_coverage' in report_module:
    expected_public.add('upcomingMarketCoverage')
    self.assertEqual(public['upcomingMarketCoverage'],report_module['upcoming_market_coverage'](d,now))
   self.assertEqual(set(public),expected_public)
   self.assertNotIn('canonicalId',str(public))
   self.assertNotIn('sourceMatchId',str(public))
   self.assertNotIn('collector_failed',str(public))
   now+=dt.timedelta(minutes=1)
   self.assertEqual(monitor(root,now,False)['newAlertKeys'],[])
   # A private probe never produces a provider failure warning.
   report['sports']['basketball']['mode']='private_probe'
   B['M']['save'](root/'data'/'api-sports-extra-probe-report.json',report)
   self.assertEqual(set(monitor(root,now,False)['activeAlerts']),{'recovered_field_integrity_review|'+DAY,'completed_result_coverage_below_95pct|'+DAY,'verified_recovered_fields_missing|'+DAY})
   # Malformed state is retained for inspection.
   state=root/'data'/'basketball-recovery-health.json';state.write_text('{bad')
   out=monitor(root,now,False)
   self.assertIn('monitor_state_unavailable|monitor',out['activeAlerts'])
   self.assertEqual(state.read_text(),'{bad')
 def test_hourly_canonical_board_freshness(self):
  mod=runpy.run_path(str(ROOT/'scripts/report-basketball-recovery-health.py'))
  freshness=mod['board_freshness'];now=STAMP+dt.timedelta(hours=1)
  board=G['board']();board['attemptedAt']=STAMP.isoformat()
  self.assertEqual(freshness(board,'ok',DAY,now)['state'],'within_one_hour')
  self.assertEqual(freshness(board,'ok',DAY,now)['ageMinutes'],60)
  self.assertEqual(freshness(board,'ok',DAY,now+dt.timedelta(seconds=1))['state'],'over_one_hour')
  self.assertEqual(freshness(board,'ok',DAY,STAMP-dt.timedelta(seconds=1))['state'],'invalid_timestamp')
  self.assertEqual(freshness({},'ok',DAY,now)['state'],'unknown')
  self.assertEqual(freshness({},'missing',DAY,now)['state'],'board_unavailable')
  self.assertEqual(freshness(board,'ok',DAY,now+dt.timedelta(days=1))['state'],'not_applicable')
  with tempfile.TemporaryDirectory() as tmp:
   root=pathlib.Path(tmp);d=root/'dist';p=d/'sports-daily'/'basketball'/(DAY+'.json.gz')
   B['M']['save'](p,board)
   first=mod['build'](root,now,False)
   key='canonical_board_refresh_over_1h|'+DAY
   self.assertNotIn(key,first['activeAlerts'])
   later=now+dt.timedelta(minutes=5);before=p.read_bytes()
   out=mod['build'](root,later,False)
   self.assertIn(key,out['newAlertKeys'])
   self.assertEqual(out['days'][DAY]['boardFreshness']['ageMinutes'],65)
   self.assertNotIn(key,mod['build'](root,later+dt.timedelta(minutes=1),False)['newAlertKeys'])
   self.assertEqual(p.read_bytes(),before)
   public=B['M']['read'](d/'basketball-api'/'recovery-health.json.gz',{})
   self.assertEqual(public['days'][-1]['boardFreshness']['state'],'over_one_hour')
   board['attemptedAt']=later.isoformat();B['M']['save'](p,board)
   self.assertNotIn(key,mod['build'](root,later+dt.timedelta(minutes=2),False)['activeAlerts'])
   board['attemptedAt']='bad';B['M']['save'](p,board)
   self.assertIn('canonical_board_timestamp_invalid|'+DAY,mod['build'](root,later+dt.timedelta(minutes=3),False)['activeAlerts'])
 def test_collector_efficiency(self):
  mod=runpy.run_path(str(ROOT/'scripts/report-basketball-recovery-health.py'))
  measure=mod['collector_efficiency']
  report={'mode':'approved_supplement','attemptedAt':STAMP.isoformat(),'requests':2,'status':'ok',
          'counts':{'accepted':20,'newRecords':8},
          'sourceBoard':{'normalized':12,'matched':9,'recoveryVerification':{'status':'verified','canonicalSaved':True,'readbackVerified':True},'crossRunIntegrity':{'newReceiptFields':3}}}
  now=STAMP+dt.timedelta(hours=1)
  out=measure(report,now)
  self.assertEqual(out['state'],'recent');self.assertEqual(out['sourceRows'],12);self.assertEqual(out['matchedRows'],9)
  self.assertEqual(out['verifiedRecoveredFields'],3);self.assertEqual(out['newOddsRecordsPerRequest'],4)
  self.assertEqual(measure(report,now+dt.timedelta(hours=3))['state'],'stale')
  self.assertEqual(measure({**report,'mode':'private_probe'},now)['state'],'unavailable')
  self.assertIsNone(measure({**report,'requests':True},now)['requests'])
  self.assertIsNone(measure(report,STAMP-dt.timedelta(seconds=1))['requests'])
  self.assertIsNone(measure({**report,'counts':{'accepted':1,'newRecords':2}},now)['newOddsRecordsPerRequest'])
  self.assertIsNone(measure({**report,'status':'failed'},now)['newOddsArchiveRecords'])
  bad=copy.deepcopy(report);bad['sourceBoard']['recoveryVerification']['readbackVerified']=False
  self.assertIsNone(measure(bad,now)['verifiedRecoveredFields'])
  self.assertEqual(measure({**report,'counts':{}},now)['newOddsArchiveRecords'],0)
  with tempfile.TemporaryDirectory() as tmp:
   root=pathlib.Path(tmp)
   B['M']['save'](root/'data'/'api-sports-extra-probe-report.json',{'sports':{'basketball':report}})
   mod['build'](root,now,False)
   public=B['M']['read'](root/'dist'/'basketball-api'/'recovery-health.json.gz',{})
   self.assertEqual(public['collectorEfficiency'],out)
 def test_field_loss_diagnostics(self):
  mod=runpy.run_path(str(ROOT/'scripts/report-basketball-recovery-health.py'))
  with tempfile.TemporaryDirectory() as tmp:
   root=pathlib.Path(tmp);d=root/'dist';p=d/'sports-daily'/'basketball'/(DAY+'.json.gz')
   g=G['game']();g['teams']['home']['id']=1;g['teams']['away']['id']=2
   B['M']['save'](p,G['board']())
   B['publish'](d,[g],DAY,STAMP)
   now=STAMP+dt.timedelta(minutes=10)
   def measured():
    out=mod['build'](root,now,False)
    private=out['days'][DAY]['fieldIntegrity']
    public=B['M']['read'](d/'basketball-api'/'recovery-health.json.gz',{})['days'][-1]['fieldIntegrity']
    self.assertEqual(public,private)
    self.assertNotIn('canonicalId',str(public))
    return private
   full=measured()
   self.assertEqual((full['trackedFields'],full['retainedFields'],full['missingFields'],full['reviewFields']),(4,4,0,0))
   board=B['M']['read'](p,{});row=board['matches'][0]
   row.pop('halfScores');row['fieldEvidence'].pop('country')
   B['M']['save'](p,board);before=p.read_bytes()
   damaged=measured()
   self.assertEqual((damaged['missingFields'],damaged['reviewFields'],damaged['retainedFields']),(1,1,2))
   self.assertEqual(damaged['counts']['field_missing'],1)
   self.assertEqual(damaged['counts']['provenance_changed_review'],1)
   self.assertEqual(p.read_bytes(),before)
   board['matches']=[];B['M']['save'](p,board)
   self.assertEqual(measured()['counts']['fixture_missing'],4)
   p.unlink()
   unknown=measured()
   self.assertEqual(unknown['state'],'canonical_unavailable')
   self.assertEqual(unknown['unverifiedFields'],4)
   self.assertIsNone(unknown['missingFields'])
   B['recovery_receipt_path'](d,DAY).write_text('{bad')
   invalid=measured()
   self.assertEqual(invalid['state'],'receipt_unavailable')
   self.assertIsNone(invalid['trackedFields'])
   self.assertIsNone(invalid['missingFields'])
 def test_recovery_gap_count_reconciliation(self):
  mod=runpy.run_path(str(ROOT/'scripts/report-basketball-recovery-health.py'))
  gaps=mod['gap_counts'];reasons=mod['GAP_REASONS']
  c={'status':'ok','completedRows':10,'completeRows':7,'counts':{'complete':7,'missing_halves':2,'invalid_final':1}}
  expected={k:0 for k in reasons};expected.update(missing_halves=2,invalid_final=1)
  self.assertEqual(gaps(c),expected)
  self.assertIsNone(gaps({**c,'counts':{'complete':7,'missing_halves':1}}))
  self.assertIsNone(gaps({**c,'counts':{'complete':7,'unexpected':3}}))
  self.assertIsNone(gaps({**c,'counts':{'complete':7,'missing_halves':True,'invalid_final':2}}))
  self.assertIsNone(gaps({'status':'canonical_unavailable'}))
  self.assertEqual(gaps({'status':'ok','completedRows':0,'completeRows':0,'counts':{}}),{k:0 for k in reasons})
 def test_games_date_cooldown_health_alerts(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=pathlib.Path(tmp);data=root/'data'
   now=STAMP+dt.timedelta(hours=1)
   today=now.astimezone(dt.timezone(dt.timedelta(hours=7))).date()
   day=today.isoformat();tomorrow=(today+dt.timedelta(days=1)).isoformat()
   monitor=runpy.run_path(str(ROOT/'scripts/report-basketball-recovery-health.py'))['build']
   report={'sports':{'basketball':{'mode':'approved_supplement','attemptedAt':now.isoformat(),'status':'stopped','reason':'games_dates_in_cooldown'}}}
   B['M']['save'](data/'api-sports-extra-probe-report.json',report)
   entry={'reason':'provider_error_or_invalid_schema','checkedAt':now.isoformat()}
   state={day:entry,tomorrow:entry,'2020-01-01':entry}
   path=data/'api-basketball-games-date-cooldown.json'
   B['M']['save'](path,state)
   keys={'games_date_response_cooldown|'+day,'games_date_response_cooldown|'+tomorrow}
   original=path.read_bytes()
   out=monitor(root,now,False)
   self.assertEqual(set(out['activeAlerts']) & keys,keys)
   self.assertEqual(set(out['newAlertKeys']) & keys,keys)
   self.assertEqual(set(monitor(root,now+dt.timedelta(minutes=1),False)['newAlertKeys']) & keys,set())
   self.assertEqual(set(monitor(root,now+dt.timedelta(hours=3),False)['activeAlerts']) & keys,set())
   self.assertEqual(path.read_bytes(),original)
   # Ignore future observations and entries from before local midnight.
   midnight=dt.datetime.combine(today,dt.time.min,dt.timezone(dt.timedelta(hours=7)))
   B['M']['save'](path,{day:{**entry,'checkedAt':(midnight-dt.timedelta(minutes=1)).isoformat()},tomorrow:{**entry,'checkedAt':(midnight+dt.timedelta(minutes=1)).isoformat()}})
   B['M']['save'](data/'basketball-recovery-health.json',{'version':1,'checkedAt':midnight.isoformat(),'activeAlerts':{}})
   self.assertEqual(set(monitor(root,midnight,False)['activeAlerts']) & keys,set())
   B['M']['save'](path,state)
   report['sports']['basketball']['mode']='private_probe'
   B['M']['save'](data/'api-sports-extra-probe-report.json',report)
   self.assertEqual(set(monitor(root,now,False)['activeAlerts']) & keys,set())
   report['sports']['basketball']['mode']='approved_supplement'
   B['M']['save'](data/'api-sports-extra-probe-report.json',report)
   path.write_text('{bad')
   self.assertIn('games_date_cooldown_state_unavailable|collector',monitor(root,now,False)['activeAlerts'])
   self.assertEqual(path.read_text(),'{bad')
 def test_cross_run_recovery_receipts(self):
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp)/'dist';p=d/'sports-daily'/'basketball'/(DAY+'.json.gz')
   g=G['game']();g['teams']['home']['id']=1;g['teams']['away']['id']=2
   B['M']['save'](p,G['board']())
   first=B['publish'](d,[g],DAY,STAMP)
   self.assertEqual(first['crossRunIntegrity']['newReceiptFields'],4)
   self.assertEqual(first['crossRunIntegrity']['after']['counts'],{'retained':4})
   path=B['recovery_receipt_path'](d,DAY);original=path.read_bytes()
   later=STAMP+dt.timedelta(hours=1)
   second=B['publish'](d,[g],DAY,later)
   self.assertEqual(second['crossRunIntegrity']['before']['retainedFields'],4)
   self.assertEqual(second['crossRunIntegrity']['newReceiptFields'],0)
   self.assertEqual(path.read_bytes(),original)
   receipts,status=B['read_recovery_receipts'](d,DAY)
   board=B['M']['read'](p,{});row=board['matches'][0]
   review=B['audit_recovery_receipts']
   self.assertEqual(review(receipts,status,[],later)['counts'],{'fixture_missing':4})
   self.assertEqual(review(receipts,status,[row,row],later)['counts'],{'duplicate_fixture_review':4})
   self.assertEqual(review(receipts,status,[{**row,'winner':2}],later)['counts'],{'identity_or_result_review':4})
   changed=copy.deepcopy(row);changed['fieldEvidence'].pop('halfScores')
   self.assertEqual(review(receipts,status,[changed],later)['counts'],{'provenance_changed_review':1,'retained':3})
   changed=copy.deepcopy(row);changed['halfScores']=[[41,30],[39,30]]
   self.assertEqual(review(receipts,status,[changed],later)['counts'],{'field_changed_review':1,'retained':3})
   row.pop('halfScores');row.pop('halfScoreBasis');row['fieldEvidence'].pop('halfScores')
   B['M']['save'](p,board)
   repaired=B['publish'](d,[],DAY,later)
   self.assertEqual(repaired['crossRunIntegrity']['before']['counts'],{'field_missing':1,'retained':3})
   self.assertEqual(repaired['recoveryVerification']['status'],'verified')
   # A new valid recovery has different provenance; retain the original receipt
   # for review rather than falsely reporting that the original proof survived.
   self.assertEqual(repaired['crossRunIntegrity']['after']['counts'],{'provenance_changed_review':1,'retained':3})
   self.assertEqual(path.read_bytes(),original)
   path.write_text('{bad')
   out=B['publish'](d,[],DAY,later)
   self.assertEqual(out['crossRunIntegrity']['after']['status'],'unreadable')
   self.assertEqual(path.read_text(),'{bad')
 def test_retained_backfill_receipt_guard(self):
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp)/'dist';p=d/'sports-daily'/'basketball'/(DAY+'.json.gz')
   src=d/'basketball-api'/(DAY+'.json.gz')
   g=G['game']();g['teams']['home']['id']=1;g['teams']['away']['id']=2
   board=G['board']()
   B['M']['save'](p,board);B['M']['save'](src,B['snapshot']([g],board['matches'],DAY,STAMP))
   run=runpy.run_path(str(ROOT/'scripts/backfill-basketball-retained-results.py'))['run']
   receipt=B['recovery_receipt_path'](d,DAY)
   receipt.parent.mkdir(parents=True,exist_ok=True);receipt.write_bytes(b'{bad')
   before=p.read_bytes();source_before=src.read_bytes()
   for apply in (False,True):
    out=run(DAY,d,apply,STAMP)
    self.assertEqual(out['status'],'receipt_state_unavailable')
    self.assertFalse(out['saved'])
    self.assertEqual(p.read_bytes(),before)
    self.assertEqual(receipt.read_bytes(),b'{bad')
   receipt.unlink()
   later=STAMP+dt.timedelta(hours=1)
   self.assertTrue(run(DAY,d,True,later)['saved'])
   receipt_before=receipt.read_bytes()
   B['M']['save'](p,board);before=p.read_bytes()
   for apply in (False,True):
    out=run(DAY,d,apply,STAMP)
    self.assertEqual(out['status'],'receipt_time_review')
    self.assertFalse(out['saved'])
    self.assertEqual(p.read_bytes(),before)
    self.assertEqual(receipt.read_bytes(),receipt_before)
   self.assertEqual(src.read_bytes(),source_before)
   self.assertTrue(run(DAY,d,True,later)['saved'])
 def test_backfill_cross_run_receipts(self):
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp)/'dist';p=d/'sports-daily'/'basketball'/(DAY+'.json.gz')
   path=d/'basketball-api'/(DAY+'.json.gz')
   g=G['game']();g['teams']['home']['id']=1;g['teams']['away']['id']=2
   board=G['board']()
   B['M']['save'](p,board);B['M']['save'](path,B['snapshot']([g],board['matches'],DAY,STAMP))
   run=runpy.run_path(str(ROOT/'scripts/backfill-basketball-retained-results.py'))['run']
   receipt=B['recovery_receipt_path'](d,DAY)
   later=STAMP+dt.timedelta(hours=1)
   preview=run(DAY,d,False,later)
   self.assertEqual(preview['crossRunIntegrity']['after']['trackedFields'],0)
   self.assertFalse(receipt.exists())
   applied=run(DAY,d,True,later)
   self.assertTrue(applied['readbackVerified'])
   self.assertEqual(applied['crossRunIntegrity']['newReceiptFields'],2)
   self.assertEqual(applied['crossRunIntegrity']['after']['retainedFields'],2)
   original=receipt.read_bytes()
   self.assertEqual(run(DAY,d,True,later)['crossRunIntegrity']['newReceiptFields'],0)
   self.assertEqual(receipt.read_bytes(),original)
 def test_backfill_revalidates_original_receipt(self):
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp)/'dist';p=d/'sports-daily'/'basketball'/(DAY+'.json.gz')
   source=d/'basketball-api'/(DAY+'.json.gz')
   g=G['game']();g['teams']['home']['id']=1;g['teams']['away']['id']=2
   B['M']['save'](p,G['board']());B['publish'](d,[g],DAY,STAMP)
   receipt=B['recovery_receipt_path'](d,DAY);original=receipt.read_bytes()
   source_before=source.read_bytes()
   full=B['M']['read'](p,{});broken=copy.deepcopy(full)
   broken['matches'][0].pop('halfScores')
   broken['matches'][0]['fieldEvidence'].pop('halfScores')
   B['M']['save'](p,broken);before=p.read_bytes()
   run=runpy.run_path(str(ROOT/'scripts/backfill-basketball-retained-results.py'))['run']
   later=STAMP+dt.timedelta(hours=1)
   preview=run(DAY,d,False,later)
   self.assertEqual(preview['receiptRecovery']['restoredFields'],1)
   self.assertEqual(preview['crossRunIntegrity']['after']['counts'],{'field_missing':1,'retained':3})
   self.assertEqual(p.read_bytes(),before)
   applied=run(DAY,d,True,later)
   self.assertTrue(applied['readbackVerified'])
   self.assertEqual(applied['crossRunIntegrity']['after']['counts'],{'retained':4})
   self.assertEqual(B['M']['read'](p,{}),full)
   self.assertEqual(receipt.read_bytes(),original)
   self.assertEqual(source.read_bytes(),source_before)
   self.assertFalse(run(DAY,d,True,later)['saved'])
   # A different historical value is a review, never a silent overwrite.
   state=B['M']['read'](receipt,{})
   state['fixtures']['m1']['fields']['halfScores']['value']=[[41,30],[39,30]]
   B['M']['save'](receipt,state);B['M']['save'](p,broken)
   before=p.read_bytes();old_receipt=receipt.read_bytes()
   rejected=run(DAY,d,True,later)
   self.assertEqual(rejected['status'],'receipt_value_or_identity_conflict')
   self.assertFalse(rejected['saved'])
   self.assertEqual(p.read_bytes(),before)
   self.assertEqual(receipt.read_bytes(),old_receipt)
 def test_recovery_write_verification(self):
  from unittest.mock import patch
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp)/'dist';p=d/'sports-daily'/'basketball'/(DAY+'.json.gz')
   B['M']['save'](p,G['board']())
   out=B['publish'](d,[G['game']()],DAY,STAMP)
   self.assertEqual(out['recoveryVerification'],{'status':'verified','protectedFieldsVerified':True,'readbackVerified':True,'canonicalSaved':True})
   self.assertEqual(B['publish'](d,[G['game']()],DAY,STAMP)['recoveryVerification']['status'],'no_change')
   B['M']['save'](p,G['board']());before=p.read_bytes()
   real_apply=B['G']['apply']
   def bad_apply(board,*args):
    counts=real_apply(board,*args)
    board['matches'][0]['prices']=[1.1,2.0]
    return counts
   with patch.dict(B['G'],{'apply':bad_apply}):
    out=B['publish'](d,[G['game']()],DAY,STAMP)
   self.assertEqual(out['recoveryVerification']['status'],'protected_field_validation_failed')
   self.assertFalse(out['recoveryVerification']['canonicalSaved'])
   self.assertEqual(p.read_bytes(),before)
   # Simulate a writer that silently fails to persist the proposed board.
   real_save=B['M']['save']
   def dropped_write(path,doc):
    if path!=p:real_save(path,doc)
   with patch.dict(B['M'],{'save':dropped_write}):
    out=B['publish'](d,[G['game']()],DAY,STAMP)
   self.assertEqual(out['recoveryVerification']['status'],'canonical_readback_failed')
   self.assertFalse(out['recoveryVerification']['canonicalSaved'])
   self.assertEqual(out['resultCompleteness']['completeRows'],0)
   self.assertEqual(p.read_bytes(),before)
   # The same missing details remain recoverable in the next normal run.
   out=B['publish'](d,[G['game']()],DAY,STAMP+dt.timedelta(minutes=1))
   self.assertEqual(out['recoveryVerification']['status'],'verified')
   self.assertEqual(out['resultCompleteness']['completeRows'],1)
 def test_recovery_delta_rejects_false_provenance(self):
  before=G['board']();after=copy.deepcopy(before)
  counts=B['G']['apply'](after,[G['game']()],STAMP)
  verify=B['verify_recovery_delta']
  self.assertTrue(verify(before,after,counts,{},STAMP,None,set()))
  self.assertFalse(verify(before,after,counts,{},STAMP,None,{'10'}))
  self.assertFalse(verify(before,after,{**counts,'halfScores':2},{},STAMP,None,set()))
  bad=copy.deepcopy(after)
  bad['matches'][0]['fieldEvidence']['halfScores']['checkedAt']=(STAMP+dt.timedelta(hours=1)).isoformat()
  self.assertFalse(verify(before,bad,counts,{},STAMP,None,set()))
  bad=copy.deepcopy(after);bad['matches'][0]['halfScores']=[[41,30],[39,30]]
  self.assertFalse(verify(before,bad,counts,{},STAMP,None,set()))
  bad=copy.deepcopy(after);bad['matches'][0]['winner']=2
  self.assertFalse(verify(before,bad,counts,{},STAMP,None,set()))
 def test_persist_halves_only_recovery(self):
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp)/'dist';d.mkdir();p=d/'sports-daily'/'basketball'/(DAY+'.json.gz')
   board=G['board']();r=board['matches'][0]
   r.update(country='Test Country',round='Round 1',periodScores=[['20']*4,['15']*4])
   B['M']['save'](p,board)
   out=B['publish'](d,[G['game']()],DAY,STAMP)
   counts=out['gameRecovery']
   self.assertEqual(counts['halfScores'],1)
   for field in ('country','round','periodScores'):
    self.assertNotIn(field,counts)
   saved=B['M']['read'](p,{})['matches'][0]
   self.assertEqual(saved['halfScores'],[[40,30],[40,30]])
   self.assertEqual(saved['halfScoreBasis'],'verified_quarter_sum')
   self.assertTrue(saved['fieldEvidence']['halfScores']['overtimeExcluded'])
   self.assertEqual(saved['score'],r['score'])
   self.assertEqual(saved['prices'],r['prices'])
   before=p.read_bytes()
   later=B['publish'](d,[G['game']()],DAY,STAMP+dt.timedelta(minutes=1))
   self.assertNotIn('halfScores',later['gameRecovery'])
   self.assertEqual(p.read_bytes(),before)
 def test_private_mapping_diagnostics(self):
  r=G['board']()['matches'][0];r['country']='Test Country'
  m={'a':'Alpha','b':'Beta','start':r['start'],'country':'Test Country','competition':'Test League','canonicalId':None}
  cases=[(m,'same_teams_exact_time_review'),
   ({**m,'start':'2026-11-30T17:00:30Z'},'same_teams_minute_rounding_review'),
   ({**m,'start':'2026-11-30T18:00:00Z'},'same_teams_other_time_review'),
   ({**m,'b':'Gamma'},'one_team_same_country_time_review'),
   ({**m,'a':'Gamma','b':'Delta'},'same_league_country_time_review'),
   ({**m,'a':'Gamma','b':'Delta','competition':'Other'},'no_exact_identity_candidate'),
   ({**m,'canonicalId':'m1'},'matched')]
  for match,reason in cases:
   result=B['mapping_diagnostics']([match],[r],DAY)
   self.assertEqual(result['counts'],{reason:1})
   self.assertTrue(result['reviewOnly'])
  for invalid in ({**r,'date':'2026-12-02'},{**r,'sourceConflicts':[{}]},{**r,'start':'2026-12-02T00:00:00+07:00'}):
   self.assertEqual(B['mapping_diagnostics']([m],[invalid],DAY)['counts'],{'no_exact_identity_candidate':1})
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp)/'dist';d.mkdir();p=d/'sports-daily'/'basketball'/(DAY+'.json.gz');B['M']['save'](p,G['board']())
   result=B['publish'](d,[G['game']()],DAY,STAMP)
   self.assertEqual(result['mappingDiagnostics']['counts'],{'matched':1})
   source=B['M']['read'](d/'basketball-api'/(DAY+'.json.gz'),{})
   self.assertNotIn('mappingDiagnostics',source)
 def test_partial_response_retains_good_snapshot(self):
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp)/'dist';d.mkdir();g=G['game']();extra=copy.deepcopy(g);extra['id']=20;extra['teams']['home']['name']='Gamma'
   B['publish'](d,[g,extra],DAY,STAMP)
   path=d/'basketball-api'/(DAY+'.json.gz');old=path.read_bytes()
   later=STAMP+dt.timedelta(minutes=10)
   result=B['publish'](d,[g,{'id':20}],DAY,later)
   self.assertEqual(result['sourceSnapshotStatus'],'partial_response_retained')
   self.assertFalse(result['saved']);self.assertEqual(path.read_bytes(),old)
   # A clean replacement is allowed: a fixture may legitimately disappear.
   result=B['publish'](d,[g],DAY,later)
   self.assertTrue(result['saved'])
   self.assertEqual(result['sourceSnapshotStatus'],'replace_snapshot')
   self.assertEqual(len(B['M']['read'](path,{})['matches']),1)
   newer=path.read_bytes()
   result=B['publish'](d,[g,extra],DAY,STAMP)
   self.assertEqual(result['sourceSnapshotStatus'],'newer_snapshot_retained')
   self.assertEqual(path.read_bytes(),newer)
 def test_partial_first_snapshot_and_independent_recovery(self):
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp)/'dist';d.mkdir();g=G['game']();extra=copy.deepcopy(g);extra['id']=20;extra['teams']['home']['name']='Gamma'
   # First observation can publish independently validated games.
   result=B['publish'](d,[g,{'id':20}],DAY,STAMP)
   self.assertTrue(result['saved'])
   B['publish'](d,[g,extra],DAY,STAMP+dt.timedelta(minutes=1))
   p=d/'sports-daily'/'basketball'/(DAY+'.json.gz');B['M']['save'](p,G['board']())
   result=B['publish'](d,[g,{'id':20}],DAY,STAMP+dt.timedelta(minutes=2))
   self.assertFalse(result['saved'])
   self.assertEqual(result['gameRecovery']['periodScores'],1)
 def test_corrupt_canonical_keeps_independent_source_board(self):
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp)/'dist';d.mkdir();p=d/'sports-daily'/'basketball'/(DAY+'.json.gz')
   p.parent.mkdir(parents=True);p.write_bytes(b'not gzip')
   out=B['publish'](d,[G['game']()],DAY,STAMP)
   self.assertEqual(out['canonicalInputStatus'],'unreadable')
   self.assertTrue(out['saved']);self.assertEqual(out['matched'],0)
   self.assertEqual(p.read_bytes(),b'not gzip')
   path=d/'basketball-api'/(DAY+'.json.gz')
   self.assertEqual(B['M']['read'](path,{})['matches'][0]['canonicalId'],None)
   for invalid in (None,{}, {'id':[]}, {'id':True}):
    bad=G['board']();bad['matches'].append(invalid)
    B['M']['save'](p,bad);original=p.read_bytes()
    out=B['publish'](d,[G['game']()],DAY,STAMP)
    self.assertEqual(out['canonicalInputStatus'],'invalid_rows')
    self.assertEqual(out['matched'],0);self.assertEqual(out['gameRecovery'],{})
    self.assertEqual(p.read_bytes(),original)
 def test_reserved_calendar_rotation(self):
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp)
   local=dt.datetime.fromisoformat(DAY+'T11:00:00+07:00')
   choose=B['reserved_calendar_date']
   self.assertEqual(choose(d,DAY,local),'2026-12-03')
   self.assertEqual(choose(d,DAY,local.replace(hour=3)),'2026-11-30')
   self.assertIsNone(choose(d,DAY,local.replace(hour=10)))
   self.assertEqual(choose(d,'2026-12-03',local),'2026-12-04')
   # Prioritize a new date over a successfully observed one.
   p=d/'basketball-api'/'2026-12-03.json.gz'
   B['M']['save'](p,{'sport':'basketball','date':'2026-12-03','provider':'API-Basketball','sourceOnly':True,'checkedAt':local.isoformat(),'matches':[{'id':'api-basketball-10'}]})
   self.assertEqual(choose(d,DAY,local.replace(hour=11,minute=30)),'2026-12-04')
   # Wrong-scope or corrupt input must not block rotation.
   p.write_bytes(b'bad gzip')
   self.assertEqual(choose(d,DAY,local.replace(hour=11,minute=30)),'2026-12-03')
   for h in range(24):
    self.assertEqual(choose(d,DAY,local.replace(hour=h)) is not None,h in (3,11,19))
 def test_reserved_calendar_date_backoff(self):
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp)/'dist';d.mkdir();choose=B['reserved_calendar_date']
   local=dt.datetime.fromisoformat(DAY+'T11:00:00+07:00')
   self.assertEqual(choose(d,DAY,local,blocked={'2026-12-03'}),'2026-12-04')
   self.assertEqual(choose(d,DAY,local,blocked={'2026-12-03','2026-12-04'}),'2026-12-05')
   near={(local.date()+dt.timedelta(days=i)).isoformat() for i in range(2,8)}
   self.assertIsNone(choose(d,DAY,local,blocked=near))
   self.assertIsNone(choose(d,DAY,local.replace(hour=3),blocked={'2026-11-30'}))
   for offset in (0,1):
    t=local.replace(hour=19)+dt.timedelta(days=offset)
    today=t.date();first=today.isoformat()
    lower,upper=(8,14) if today.toordinal()%2==0 else (15,30)
    blocked={(today+dt.timedelta(days=i)).isoformat() for i in range(lower,upper)}
    self.assertEqual(choose(d,first,t,blocked=blocked),(today+dt.timedelta(days=upper)).isoformat())
    blocked.add((today+dt.timedelta(days=upper)).isoformat())
    self.assertIsNone(choose(d,first,t,blocked=blocked))
 def test_calendar_attempts_prevent_starvation(self):
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp)/'dist';d.mkdir();local=dt.datetime.fromisoformat(DAY+'T11:00:00+07:00')
   choose=B['reserved_calendar_date'];record=B['record_calendar_attempt']
   self.assertEqual(choose(d,DAY,local),'2026-12-03')
   attempts=record({'2026-10-31':local.isoformat(),'2026-12-05':'invalid'},'2026-12-03',local)
   self.assertEqual(set(attempts),{'2026-12-03'})
   self.assertEqual(choose(d,DAY,local.replace(hour=11,minute=30),attempts),'2026-12-04')
   self.assertFalse((d/'basketball-api'/'2026-12-03.json.gz').exists())
   # Future or malformed attempts cannot suppress an eligible date.
   self.assertEqual(choose(d,DAY,local,{'2026-12-03':local.replace(hour=20).isoformat()}),'2026-12-03')
   self.assertEqual(choose(d,DAY,local,{'2026-12-03':'bad'}),'2026-12-03')
   self.assertEqual(choose(d,DAY,local,[]),'2026-12-03')
   # Once all have been attempted, revisit the oldest.
   attempts={f'2026-12-{i:02d}':local.replace(hour=i).isoformat() for i in range(3,9)}
   self.assertEqual(choose(d,DAY,local,attempts),'2026-12-03')
 def test_extended_calendar_windows_and_retention(self):
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp)/'dist';d.mkdir();choose=B['reserved_calendar_date'];record=B['record_calendar_attempt']
   local=dt.datetime.fromisoformat(DAY+'T19:00:00+07:00')
   for offset in (0,1):
    t=local+dt.timedelta(days=offset);today=t.date()
    lower,upper=(8,14) if today.toordinal()%2==0 else (15,30)
    day=choose(d,today.isoformat(),t)
    self.assertEqual(day,(today+dt.timedelta(days=lower)).isoformat())
    attempts=record({},day,t)
    self.assertIn(day,attempts)
    self.assertEqual(choose(d,today.isoformat(),t+dt.timedelta(minutes=15),attempts),(today+dt.timedelta(days=lower+1)).isoformat())
    self.assertEqual(choose(d,today.isoformat(),t.replace(hour=11)),(today+dt.timedelta(days=2)).isoformat())
    edge=(today+dt.timedelta(days=30)).isoformat()
    outside=(today+dt.timedelta(days=31)).isoformat()
    self.assertEqual(set(record({outside:t.isoformat()},edge,t)),{edge})
 def test_spare_historical_windows(self):
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp)/'dist';d.mkdir();choose=B['spare_history_date'];record=B['record_calendar_attempt']
   local=dt.datetime.fromisoformat(DAY+'T05:00:00+07:00')
   for hour,oldest in ((5,7),(13,14),(21,30)):
    t=local.replace(hour=hour)
    day=(t.date()-dt.timedelta(days=oldest)).isoformat()
    self.assertEqual(choose(d,DAY,t),day)
    attempts=record({},day,t)
    self.assertIn(day,attempts)
    self.assertEqual(choose(d,DAY,t,attempts),(t.date()-dt.timedelta(days=oldest-1)).isoformat())
    self.assertIsNone(choose(d,'2026-12-02',t,attempts))
    self.assertEqual(choose(d,DAY,t,{day:'malformed'}),day)
   for hour in set(range(24))-{5,13,21}:
    self.assertIsNone(choose(d,DAY,local.replace(hour=hour)))
   self.assertEqual(set(record({'2026-10-31':local.isoformat()},'2026-11-01',local)),{'2026-11-01'})
   self.assertEqual(B['reserved_calendar_date'](d,DAY,local.replace(hour=3)),'2026-11-30')
 def test_spare_history_discovery_priority(self):
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp)/'dist';local=dt.datetime.fromisoformat(DAY+'T05:00:00+07:00')
   choose=B['spare_history_date'];save=B['M']['save']
   large='2026-11-28';small='2026-11-27'
   def seed(day,n):
    rows=[{'id':f'betapilive-basketball-{i+1}','provider':'Betapilive','source':f'https://stats.betapilive.com/basketball/{i+1}','date':day,'start':day+'T10:00:00+07:00','checkedAt':day+'T13:00:00+07:00','a':'Alpha','b':'Beta','competition':'League','status':'completed','score':['80','60'],'winner':1,'periodScores':[[],[]]} for i in range(n)]
    save(d/'sports-daily'/'basketball'/(day+'.json.gz'),{'sport':'basketball','date':day,'matches':rows})
   seed(large,3);seed(small,1);seed('2026-11-20',10)
   before={p:p.read_bytes() for p in d.rglob('*.gz')}
   self.assertEqual(choose(d,DAY,local),large)
   self.assertEqual(choose(d,DAY,local,{large:local.isoformat()}),small)
   self.assertEqual(choose(d,DAY,local,{large:(local-dt.timedelta(hours=7)).isoformat()}),small)
   self.assertEqual(choose(d,DAY,local,blocked={large}),small)
   self.assertEqual(choose(d,DAY,local,blocked={large,small}),'2026-11-24')
   self.assertEqual(choose(d,DAY,local.replace(hour=13)),'2026-11-20')
   self.assertIsNone(choose(d,large,local))
   self.assertEqual({p:p.read_bytes() for p in d.rglob('*.gz')},before)
   # A known lifecycle retry outranks discovery even with fewer gaps.
   day='2026-11-29';start=day+'T10:00:00+07:00';stamp=day+'T08:00:00+07:00'
   f={'id':'api-basketball-10','sourceMatchId':'10','canonicalId':'m1','date':day,'provider':'API-Basketball','source':B['G']['SOURCE'],'checkedAt':stamp,'start':start,'sourceStatus':'NS','status':'scheduled'}
   c={'id':'m1','date':day,'start':start,'status':'completed','score':['80','60'],'winner':1}
   save(d/'basketball-api'/(day+'.json.gz'),{'sport':'basketball','date':day,'provider':'API-Basketball','source':B['G']['SOURCE'],'sourceOnly':True,'checkedAt':stamp,'matches':[f]})
   save(d/'sports-daily'/'basketball'/(day+'.json.gz'),{'sport':'basketball','date':day,'matches':[c]})
   self.assertEqual(choose(d,DAY,local),day)
 def test_spare_history_evidence_priority(self):
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp)/'dist';d.mkdir();local=dt.datetime.fromisoformat(DAY+'T05:00:00+07:00')
   day='2026-11-29';start=day+'T10:00:00+07:00';stamp=day+'T08:00:00+07:00'
   source=B['G']['SOURCE']
   f={'id':'api-basketball-10','sourceMatchId':'10','canonicalId':'m1','date':day,'provider':'API-Basketball','source':source,'checkedAt':stamp,'start':start,'sourceStatus':'NS','status':'scheduled'}
   c={'id':'m1','date':day,'start':start,'status':'completed','score':['80','60'],'winner':1}
   doc={'sport':'basketball','date':day,'provider':'API-Basketball','source':source,'sourceOnly':True,'checkedAt':stamp,'matches':[f]}
   board={'sport':'basketball','date':day,'matches':[c]}
   sp=d/'basketball-api'/(day+'.json.gz');cp=d/'sports-daily'/'basketball'/(day+'.json.gz')
   save=B['M']['save'];count=B['historical_refresh_candidate_count'];choose=B['spare_history_date']
   save(sp,doc);save(cp,board)
   self.assertEqual(count(d,day,local),1)
   self.assertEqual(choose(d,DAY,local),day)
   self.assertEqual(choose(d,DAY,local,{day:local.isoformat()}),'2026-11-24')
   self.assertEqual(count(d,day,local,{day:local.isoformat()}),0)
   self.assertEqual(count(d,day,local+dt.timedelta(hours=6),{day:local.isoformat()}),1)
   self.assertEqual(count(d,day,local,{day:'invalid'}),1)
   self.assertIsNone(choose(d,DAY,local.replace(hour=6)))
   for bad in ({**c,'winner':2},{**c,'sourceConflicts':['test']},{**c,'start':day+'T10:01:00+07:00'}):
    save(cp,{**board,'matches':[bad]});self.assertEqual(count(d,day,local),0)
   save(cp,{**board,'matches':[c,c]});self.assertEqual(count(d,day,local),0)
   save(cp,board)
   save(sp,{**doc,'matches':[f,f]});self.assertEqual(count(d,day,local),0)
   save(sp,{**doc,'matches':[f,{**f,'id':'api-basketball-11','sourceMatchId':'11'}]});self.assertEqual(count(d,day,local),0)
   save(sp,{**doc,'checkedAt':start,'matches':[{**f,'checkedAt':start}]});self.assertEqual(count(d,day,local),0)
   save(sp,doc);before=(sp.read_bytes(),cp.read_bytes())
   self.assertEqual(choose(d,DAY,local),day)
   self.assertEqual(choose(d,DAY,local,blocked={day}),'2026-11-24')
   self.assertEqual(choose(d,DAY,local,blocked={day,'2026-11-24'}),'2026-11-25')
   blocked={(local.date()-dt.timedelta(days=i)).isoformat() for i in range(2,8)}
   self.assertIsNone(choose(d,DAY,local,blocked=blocked))
   self.assertEqual((sp.read_bytes(),cp.read_bytes()),before)
 def test_recent_result_retry_lifecycle(self):
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp)/'dist';d.mkdir();local=dt.datetime.fromisoformat(DAY+'T10:00:00+07:00')
   day='2026-11-30';start=day+'T10:00:00+07:00';stamp=day+'T08:00:00+07:00'
   source=B['G']['SOURCE']
   f={'id':'api-basketball-10','sourceMatchId':'10','canonicalId':'m1','date':day,'provider':'API-Basketball','source':source,'checkedAt':stamp,'start':start,'sourceStatus':'NS','status':'scheduled'}
   c={'id':'m1','date':day,'start':start,'status':'completed','score':['80','60'],'winner':1}
   doc={'sport':'basketball','date':day,'provider':'API-Basketball','source':source,'sourceOnly':True,'checkedAt':stamp,'matches':[f]}
   board={'sport':'basketball','date':day,'matches':[c]}
   sp=d/'basketball-api'/(day+'.json.gz');cp=d/'sports-daily'/'basketball'/(day+'.json.gz')
   save=B['M']['save'];choose=B['recent_result_retry_date'];count=B['pending_result_count']
   save(sp,doc);save(cp,board)
   self.assertEqual(count(d,day,local),1)
   self.assertEqual(choose(d,DAY,local),day)
   self.assertIsNone(choose(d,DAY,local,{day:local.isoformat()}))
   self.assertEqual(choose(d,DAY,local+dt.timedelta(hours=6),{day:local.isoformat()}),day)
   self.assertIsNone(choose(d,DAY,local,blocked={day}))
   self.assertIsNone(choose(d,day,local))
   older='2026-11-29'
   older_start=older+'T10:00:00+07:00';older_stamp=older+'T08:00:00+07:00'
   older_sp=d/'basketball-api'/(older+'.json.gz');older_cp=d/'sports-daily'/'basketball'/(older+'.json.gz')
   save(older_sp,{**doc,'date':older,'checkedAt':older_stamp,'matches':[{**f,'date':older,'start':older_start,'checkedAt':older_stamp}]})
   save(older_cp,{**board,'date':older,'matches':[{**c,'date':older,'start':older_start}]})
   self.assertEqual(choose(d,DAY,local),day)
   self.assertEqual(choose(d,DAY,local,{day:(local-dt.timedelta(hours=7)).isoformat()}),older)
   self.assertEqual(choose(d,DAY,local,{day:(local-dt.timedelta(hours=8)).isoformat(),older:(local-dt.timedelta(hours=7)).isoformat()}),day)
   older_sp.unlink();older_cp.unlink()
   next_day=local+dt.timedelta(days=1)
   self.assertEqual(choose(d,next_day.date().isoformat(),next_day),day)
   third_day=local+dt.timedelta(days=2)
   self.assertIsNone(choose(d,third_day.date().isoformat(),third_day))
   live_stamp=day+'T11:00:00+07:00'
   live={**f,'sourceStatus':'Q2','status':'live','checkedAt':live_stamp}
   save(sp,{**doc,'checkedAt':live_stamp,'matches':[live]})
   self.assertEqual(count(d,day,local),1)
   save(sp,{**doc,'matches':[f,{**f,'id':'api-basketball-11','sourceMatchId':'11'}]})
   self.assertEqual(count(d,day,local),0)
   save(sp,doc);save(cp,{**board,'matches':[{**c,'sourceConflicts':['test']}]})
   self.assertEqual(count(d,day,local),0)
   save(cp,board)
   final_stamp=local.isoformat()
   save(sp,{**doc,'checkedAt':final_stamp,'matches':[{**f,'sourceStatus':'FT','status':'completed','score':[80,60],'checkedAt':final_stamp}]})
   self.assertEqual(count(d,day,local),0)
   self.assertIsNone(choose(d,DAY,local+dt.timedelta(hours=6),{day:local.isoformat()}))
   before=(sp.read_bytes(),cp.read_bytes());choose(d,DAY,local)
   self.assertEqual((sp.read_bytes(),cp.read_bytes()),before)
 def test_unlinked_ncaa_retry_after_lifecycle_refresh(self):
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp)/'dist';d.mkdir();now=dt.datetime.fromisoformat(DAY+'T10:00:00+07:00')
   day='2026-11-30';start=day+'T10:00:00+07:00';stamp=day+'T12:00:00+07:00'
   source=B['G']['SOURCE']
   f={'id':'api-basketball-10','sourceMatchId':'10','canonicalId':None,'date':day,'provider':'API-Basketball','source':source,'checkedAt':stamp,'start':start,'sourceStatus':'NS','status':'scheduled','a':'Dayton','b':'Alpha','aId':184,'bId':9999,'country':'USA','leagueId':'116','competition':'NCAA','season':'2026-2027'}
   slug='mens-college-basketball';name="NCAA Men's Basketball"
   c={'id':'espn-basketball-123','date':day,'start':start,'status':'completed','score':['80','60'],'winner':1,'a':'Dayton Flyers','b':'Alpha','gender':'men','competition':name,'sourceContexts':[{'provider':'ESPN','feed':'basketball/'+slug,'leagueSlug':slug,'leagueName':name,'seasonYear':2027,'tableKey':'ESPN|basketball/'+slug+'|2027','teamIds':['2168','9999']}]}
   doc={'sport':'basketball','date':day,'provider':'API-Basketball','source':source,'sourceOnly':True,'checkedAt':stamp,'matches':[f]}
   board={'sport':'basketball','date':day,'matches':[c]}
   sp=d/'basketball-api'/(day+'.json.gz');cp=d/'sports-daily'/'basketball'/(day+'.json.gz')
   save=B['M']['save'];count=B['pending_result_count'];choose=B['recent_result_retry_date']
   save(sp,doc);save(cp,board)
   before=(sp.read_bytes(),cp.read_bytes())
   self.assertEqual(count(d,day,now),1)
   self.assertEqual(choose(d,DAY,now),day)
   self.assertIsNone(choose(d,DAY,now,{day:now.isoformat()}))
   historical_now=now+dt.timedelta(days=3)
   self.assertEqual(B['historical_refresh_candidate_count'](d,day,historical_now),1)
   self.assertEqual(B['historical_refresh_candidate_count'](d,day,historical_now,{day:historical_now.isoformat()}),0)
   self.assertEqual(B['historical_refresh_candidate_count'](d,day,historical_now+dt.timedelta(hours=6),{day:historical_now.isoformat()}),1)
   self.assertEqual((sp.read_bytes(),cp.read_bytes()),before)
   for bad in ({**c,'gender':'women'},{**c,'start':day+'T10:01:00+07:00'},{**c,'winner':2},{**c,'sourceConflicts':['test']}):
    save(cp,{**board,'matches':[bad]});self.assertEqual(count(d,day,now),0)
   save(cp,{**board,'matches':[c,{**c,'id':'espn-basketball-456'}]});self.assertEqual(count(d,day,now),0)
   save(cp,board)
   for bad in ({**f,'season':'2025-2026'},{**f,'a':'Unknown'},{**f,'sourceStatus':'FT','status':'completed'}):
    save(sp,{**doc,'matches':[bad]});self.assertEqual(count(d,day,now),0)
   occupied={**f,'id':'api-basketball-11','sourceMatchId':'11','canonicalId':c['id']}
   save(sp,{**doc,'matches':[f,occupied]})
   # Count only the existing retained link, not its unlinked competitor.
   self.assertEqual(count(d,day,now),1)
   duplicate={**f,'id':'api-basketball-11','sourceMatchId':'11'}
   save(sp,{**doc,'matches':[f,duplicate]});self.assertEqual(count(d,day,now),0)
 def test_unlinked_international_retry(self):
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp)/'dist';d.mkdir();now=dt.datetime.fromisoformat(DAY+'T10:00:00+07:00')
   day='2026-11-30';start=day+'T10:00:00+07:00';stamp=day+'T12:00:00+07:00'
   source=B['G']['SOURCE']
   f={'id':'api-basketball-10','sourceMatchId':'10','canonicalId':None,'date':day,'provider':'API-Basketball','source':source,'checkedAt':stamp,'start':start,'sourceStatus':'NS','status':'scheduled','a':'Salon Vilpas','b':'Alpha','aId':495,'bId':9999,'country':'Finland','leagueId':'37','competition':'Korisliiga','season':'2026-2027'}
   c={'id':'m1','date':day,'start':start,'status':'completed','score':['80','60'],'winner':1,'a':'Salon Vilpas Vikings','b':'Alpha','gender':'men','competition':'Finland. Korisliiga','country':'Finland'}
   doc={'sport':'basketball','date':day,'provider':'API-Basketball','source':source,'sourceOnly':True,'checkedAt':stamp,'matches':[f]}
   board={'sport':'basketball','date':day,'matches':[c]}
   sp=d/'basketball-api'/(day+'.json.gz');cp=d/'sports-daily'/'basketball'/(day+'.json.gz')
   save=B['M']['save'];count=B['pending_result_count'];choose=B['recent_result_retry_date']
   save(sp,doc);save(cp,board)
   before=(sp.read_bytes(),cp.read_bytes())
   self.assertEqual(count(d,day,now),1)
   self.assertEqual(choose(d,DAY,now),day)
   self.assertEqual(B['historical_refresh_candidate_count'](d,day,now+dt.timedelta(days=3)),1)
   self.assertEqual((sp.read_bytes(),cp.read_bytes()),before)
   for bad in ({**c,'gender':'women'},{**c,'country':'Sweden'},{**c,'competition':'Finland. Other League'},{**c,'winner':2},{**c,'sourceConflicts':['test']},{**c,'start':day+'T10:01:00+07:00'}):
    save(cp,{**board,'matches':[bad]});self.assertEqual(count(d,day,now),0)
   save(cp,{**board,'matches':[c,{**c,'id':'m2','competition':'Finland. Other League'}]});self.assertEqual(count(d,day,now),0)
   save(cp,board)
   for bad in ({**f,'aId':9998},{**f,'a':'Unknown'},{**f,'sourceStatus':'FT','status':'completed'}):
    save(sp,{**doc,'matches':[bad]});self.assertEqual(count(d,day,now),0)
   save(sp,{**doc,'matches':[f,{**f,'id':'api-basketball-11','sourceMatchId':'11'}]});self.assertEqual(count(d,day,now),0)
   save(sp,{**doc,'matches':[f,{**f,'id':'api-basketball-11','sourceMatchId':'11','canonicalId':'m1'}]});self.assertEqual(count(d,day,now),1)
   save(sp,{**doc,'matches':[{**f,'a':'Salon Vilpas Vikings','sourceStatus':'Q2','status':'live'}]});self.assertEqual(count(d,day,now),1)
 def test_completed_detail_automatic_retry(self):
  with tempfile.TemporaryDirectory() as tmp:
   d=pathlib.Path(tmp)/'dist';d.mkdir();now=dt.datetime.fromisoformat(DAY+'T10:00:00+07:00')
   day='2026-11-30';start=day+'T10:00:00+07:00';stamp=day+'T12:00:00+07:00'
   source=B['G']['SOURCE']
   f={'id':'api-basketball-10','sourceMatchId':'10','canonicalId':'m1','date':day,'provider':'API-Basketball','source':source,'checkedAt':stamp,'start':start,'sourceStatus':'FT','status':'completed','score':[80,60],'winner':1,'scoreBasis':'provider_reported','periodScores':None,'a':'Alpha','b':'Beta','aId':1,'bId':2,'country':'Finland','leagueId':'37','competition':'Korisliiga','season':'2026-2027'}
   c={'id':'m1','date':day,'start':start,'status':'completed','score':['80','60'],'winner':1,'a':'Alpha','b':'Beta','gender':'men','competition':'Finland. Korisliiga','country':'Finland','periodScores':[[],[]]}
   doc={'sport':'basketball','date':day,'provider':'API-Basketball','source':source,'sourceOnly':True,'checkedAt':stamp,'matches':[f]}
   board={'sport':'basketball','date':day,'matches':[c]}
   sp=d/'basketball-api'/(day+'.json.gz');cp=d/'sports-daily'/'basketball'/(day+'.json.gz')
   save=B['M']['save'];count=B['pending_result_count'];choose=B['recent_result_retry_date']
   save(sp,doc);save(cp,board);before=(sp.read_bytes(),cp.read_bytes())
   self.assertEqual(count(d,day,now),1)
   self.assertEqual(choose(d,DAY,now),day)
   self.assertIsNone(choose(d,DAY,now,{day:now.isoformat()}))
   self.assertEqual(B['historical_refresh_candidate_count'](d,day,now+dt.timedelta(days=3)),1)
   self.assertEqual((sp.read_bytes(),cp.read_bytes()),before)
   self.assertEqual(B['result_completeness']([c],day)['counts'],{'missing_or_invalid_periods':1})
   for bad in ({**c,'score':['81','60']},{**c,'periodScoreConflict':True},{**c,'competition':'Finland. Other League'},{**c,'a':'Unknown'},{**c,'periodScores':[['1'],['2']]}):
    save(cp,{**board,'matches':[bad]});self.assertEqual(count(d,day,now),0)
   full={**c,'periodScores':[['20']*4,['15']*4],'halfScores':[[40,30],[40,30]]}
   save(cp,{**board,'matches':[full]});self.assertEqual(count(d,day,now),0)
   save(cp,board)
   for bad in ({**f,'periodScores':[[20]*4,[15]*4]},{**f,'periodScores':[[1],[2]]},{**f,'scoreBasis':'complete_period_sum'},{**f,'canonicalId':None}):
    save(sp,{**doc,'matches':[bad]});self.assertEqual(count(d,day,now),0)
 def test_rotation(self):
  local=dt.datetime.fromisoformat(DAY+'T10:00:00+07:00')
  self.assertEqual(B['secondary_date'](DAY,local),'2026-12-02')
  self.assertEqual(B['secondary_date']('2026-12-02',local),DAY)
  self.assertEqual(B['secondary_date'](DAY,local.replace(hour=12)),'2026-11-30')
  self.assertEqual(B['secondary_date'](DAY,local.replace(hour=23)),'2026-12-08')
if __name__=='__main__':unittest.main(verbosity=2)
