"""Offline lifecycle and independent fallback regression."""
import datetime as dt,json,os,pathlib,runpy,tempfile
P=runpy.run_path(str(pathlib.Path(__file__).with_name('api-lifecycle.py')))
now=dt.datetime(2026,12,5,8,tzinfo=dt.timezone.utc)
config={'sportradar_badminton':{'plan':'trial','startsAt':'2026-12-05T07:00:00Z','expiresAt':'2027-01-04T07:00:00Z'},
        'sportsapi_badminton':{'plan':'trial','expiresAt':'2026-12-05T08:00:00Z'},
        'api_sports':{'plan':'free','enabled':False},
        'badmintonapi':{'plan':'free','expiresAt':'2026-12-08T08:00:00Z'}}
env={name[2]:'synthetic-secret' for name in P['ACCOUNTS'].values()}
env.update(RALLYBOOK_API_LIFECYCLE_JSON=json.dumps(config),BADMINTONAPI_PUBLICATION_APPROVED='true',OTHER_SOURCE_KEY='other-synthetic-secret')
safe,rows=P['apply'](env,now);a={r['id']:r for r in rows}
assert a['sportradar_badminton']['state']=='manual_trial_only'
assert a['sportsapi_badminton']['state']=='expired' and a['sportsapi_badminton']['daysRemaining']==0
assert a['api_sports']['state']=='disabled' and a['api_sports']['sports']==['football','basketball','volleyball']
assert a['badmintonapi']['warning']=='expires_within_3_days'
assert 'SPORTRADAR_BADMINTON_API_KEY' not in safe and 'SPORTSAPI_BADMINTON_KEY' not in safe and 'API_SPORTS_FREE_KEY' not in safe
assert safe['BADMINTONAPI_FREE_KEY']==env['BADMINTONAPI_FREE_KEY'] and safe['BADMINTONAPI_PUBLICATION_APPROVED']=='true'
assert safe['OTHER_SOURCE_KEY']==env['OTHER_SOURCE_KEY'] and env['SPORTSAPI_BADMINTON_KEY']=='synthetic-secret'
assert P['evaluate']('sportradar_badminton',{},now)['state']=='expiry_unconfirmed'
assert P['evaluate']('sportradar_badminton',config['sportradar_badminton'],dt.datetime(2027,1,4,7,tzinfo=dt.timezone.utc))['state']=='expired'
for n in (1,3,7):
 assert P['evaluate']('badmintonapi',{'expiresAt':(now+dt.timedelta(days=n)).isoformat()},now)['warning']=='expires_within_'+str(n)+'_days'
assert P['evaluate']('badmintonapi',{'expiresAt':(now+dt.timedelta(days=8)).isoformat()},now)['warning'] is None
assert P['evaluate']('badmintonapi',{'startsAt':'2026-12-06T00:00:00Z'},now)['state']=='not_started'
for bad in ({'expiresAt':'2026-12-05'}, {'expiresAt':'2026-12-05T15:00:00'}, {'enabled':'true'}, {'plan':'arbitrary'}, {'startsAt':'2027-01-01T00:00:00Z','expiresAt':'2026-01-01T00:00:00Z'}):
 assert P['evaluate']('badmintonapi',bad,now)['state']=='invalid_policy'
assert P['policy']('broken')[1] and P['policy']('{"typo":{}}')[1]
default,defaults=P['apply']({k:v for k,v in env.items() if k!='RALLYBOOK_API_LIFECYCLE_JSON'},now)
assert default['SPORTSAPI_BADMINTON_KEY']==env['SPORTSAPI_BADMINTON_KEY']
assert 'SPORTRADAR_BADMINTON_API_KEY' not in default
bad_env,bad_rows=P['apply'](dict(env,RALLYBOOK_API_LIFECYCLE_JSON='broken'),now)
assert all(not r['automaticRequestsAllowed'] for r in bad_rows)
assert bad_env['OTHER_SOURCE_KEY']==env['OTHER_SOURCE_KEY']
with tempfile.TemporaryDirectory() as tmp:
 root=pathlib.Path(tmp);(root/'dist/sports-daily').mkdir(parents=True);(root/'data').mkdir()
 (root/'dist/sports-daily/index.json').write_text(json.dumps({'sports':{'badminton':{'lastAttemptAt':now.isoformat(),'sources':[{'provider':'Scores24','date':'2026-12-05','status':'ok','error':'synthetic-secret'},{'provider':'SportsAPI','date':'2026-12-05','status':'deferred'},{'provider':'Scores24','date':'2026-12-04','status':'failed'}]}}}))
 (root/'data/badmintonapi-free-quota.json').write_text('{"date":"2026-12-05","attempts":16}')
 (root/'data/badminton-sportsapi-quota.json').write_text('{"date":"2026-12-04","attempts":20}')
 report=P['write_report'](rows,now,root)
 assert len(report['sports'])==5 and report['sports']['badminton']['todaySourceReports']==[{'name':'Scores24','states':['ok']},{'name':'SportsAPI','states':['deferred']}]
 aa={r['id']:r for r in report['accounts']}
 assert aa['badmintonapi']['localQuota']=={'scope':'UTC day','limit':45,'used':16,'remaining':29}
 assert aa['sportsapi_badminton']['localQuota']['used'] is None
 assert 'synthetic-secret' not in (root/'dist/api-management.json').read_text()
 assert 'other-synthetic-secret' not in json.dumps(report)
print('PASS: lifecycle expiry, warnings, shared account scope, independent fallbacks, quota and redaction')

# Quota reservations are independent of successful requests; UTC boundaries
# and rolling windows must not be treated as interchangeable.
q=P['reservation_quotas']
ledger={'slots':{'2026-11-30T23':['badminton'],'2026-12-04T23':['tennis'],'2026-12-05T07':['football','basketball'],'2026-12-05T08':['volleyball']}}
assert [x['used'] for x in q('moviodds',ledger,now)]==[3,4,1]
assert [x['remaining'] for x in q('moviodds',ledger,now)]==[117,3996,4]
assert [x['used'] for x in q('sportapi_ai',{'slots':{'2026-12-04T23':4,'2026-12-05T08':3}},now)]==[3,7,3]
for bad in (None,{}, {'slots':{'2026-12-05T09':['tennis']}}, {'slots':{'2026-12-05T08':['tennis','tennis']}}, {'slots':{'2026-12-05T08':['unknown']}}):
 assert all(x['used'] is None and x['remaining'] is None for x in q('moviodds',bad,now))
assert all(x['used'] is None for x in q('sportapi_ai',{'slots':{'2026-12-05T08':True}},now))
rolling={'version':1,'reservations':[{'at':(now-dt.timedelta(hours=24)).isoformat(),'count':2},{'at':(now-dt.timedelta(hours=1)).isoformat(),'count':2},{'at':(now-dt.timedelta(minutes=5)).isoformat(),'count':1}]}
assert [x['used'] for x in q('tennis_rapidapi',rolling,now)]==[3,1]
assert all(x['used'] is None for x in q('tennis_rapidapi',None,now))
assert all(x['used'] is None for x in q('tennis_rapidapi',{'version':1,'reservations':[{'at':(now+dt.timedelta(seconds=1)).isoformat(),'count':1}]},now))
with tempfile.TemporaryDirectory() as tmp:
 root=pathlib.Path(tmp);(root/'data').mkdir()
 (root/'data/free-odds-quota.json').write_text(json.dumps(ledger))
 report=P['write_report'](rows,now,root)
 a={r['id']:r for r in report['accounts']}
 assert a['moviodds']['localQuotas'][0]['used']==3
 assert a['tennis_rapidapi']['localQuotas'][0]['used'] is None
print('PASS: daily, monthly, hourly and rolling reservation balances; absent and malformed ledgers remain unknown')

# History counts dated source board snapshots, not refresh invocations or
# individual network requests. A repeated timestamp must not inflate counts.
def board_at(t,states):
 return {'sports':{'badminton':{'lastAttemptAt':t.isoformat(),'sources':[{'provider':'Scores24','date':t.astimezone(P['TZ']).date().isoformat(),'status':v,'error':'synthetic-private-value'} for v in states]}}}
with tempfile.TemporaryDirectory() as tmp:
 root=pathlib.Path(tmp);p=root/'dist/sports-daily/index.json';p.parent.mkdir(parents=True)
 p.write_text(json.dumps(board_at(now,['ok','ok'])))
 first=P['write_report'](rows,now,root)
 assert len(first['sourceHistory'])==1
 assert first['sourceHistorySummary'][0]['okOnly']==1
 assert P['write_report'](rows,now+dt.timedelta(minutes=5),root)['sourceHistory']==first['sourceHistory']
 for n,states in [(1,['failed']),(2,['ok','failed']),(3,['deferred','not_configured'])]:
  t=now+dt.timedelta(hours=n)
  p.write_text(json.dumps(board_at(t,states)))
  latest=P['write_report'](rows,t,root)
 summary=latest['sourceHistorySummary'][0]
 assert [summary[k] for k in ('snapshots','okOnly','failedOnly','partialOrMixed','deferredOrUnconfigured')]==[4,1,1,1,1]
 assert summary['lastStates']==['deferred','not_configured']
 assert 'synthetic-private-value' not in json.dumps(latest)
 # A retained previous-day snapshot keeps its own Bangkok board date.
 next_day=now+dt.timedelta(days=1)
 assert P['write_report'](rows,next_day,root)['sourceHistory']==latest['sourceHistory']
 assert not P['write_report'](rows,now+dt.timedelta(days=8),root)['sourceHistory']
# Only allow listed sources and states in retained history.
raw={'sport':'badminton','boardDate':'2026-12-05','sourceSnapshotAt':now.isoformat(),'todaySourceReports':[{'name':'Scores24','states':['ok','synthetic-private-value']},{'name':'unknown','states':['ok']}],'secret':'synthetic-private-value'}
sample=P['history_sample']('badminton',raw,now)
assert sample['todaySourceReports']==[{'name':'Scores24','states':['ok']}]
assert 'synthetic-private-value' not in json.dumps(sample)
assert P['history_sample']('badminton',dict(raw,boardDate='2026-12-04'),now) is None
assert P['history_sample']('badminton',dict(raw,sourceSnapshotAt=(now+dt.timedelta(seconds=1)).isoformat()),now) is None
many=[dict(raw,sourceSnapshotAt=(now-dt.timedelta(minutes=i)).isoformat(),boardDate=(now-dt.timedelta(minutes=i)).astimezone(P['TZ']).date().isoformat()) for i in range(180)]
assert len(P['source_history']({'sourceHistory':many},{'sports':{}},now))==168
print('PASS: bounded source snapshot history, failure categories, date binding, deduplication and redaction')

# Tennis listing source evidence is scoped to the exact refresh attempt
# and source-date listing, not a claim of global or Bangkok fixture coverage.
start=now-dt.timedelta(minutes=2);finish=now-dt.timedelta(minutes=1)
url='https://www.tennisexplorer.com/matches/?type=all&year=2026&month=12&day=5'
idx={'lastAttemptAt':start.isoformat()}
proof={'url':url,'sourceDate':'2026-12-05','checkedAt':finish.isoformat(),'sha256':'a'*64,'rawMatches':20,'matches':20}
rec={'startedAt':start.isoformat(),'finishedAt':finish.isoformat(),'timezone':'Asia/Bangkok','today':{'date':'2026-12-05'},'sourcePages':[proof],'sourceFailures':[]}
T=P['tennis_board']
assert T(idx,rec,now)['sources']==[{'provider':'TennisExplorer listing','date':'2026-12-05','status':'ok'}]
assert T(idx,dict(rec,sourcePages=[dict(proof,matches=19)]),now)['sources'][0]['status']=='partial'
assert T(idx,dict(rec,sourcePages=[],sourceFailures=[{'url':url,'error':'synthetic-secret'}]),now)['sources'][0]['status']=='failed'
assert not T(idx,dict(rec,sourcePages=[dict(proof,url=url.replace('day=5','day=4'))]),now)
assert not T({'lastAttemptAt':now.isoformat()},rec,now)
assert not T(idx,dict(rec,finishedAt=(now+dt.timedelta(seconds=1)).isoformat()),now)
for bad in ({'checkedAt':(start-dt.timedelta(seconds=1)).isoformat()},{'sourceDate':'2026-12-04'},{'rawMatches':True},{'matches':21},{'sha256':'not-a-digest'}):
 assert T(idx,dict(rec,sourcePages=[dict(proof,**bad)]),now)['sources'][0]['status']=='failed'
with tempfile.TemporaryDirectory() as tmp:
 root=pathlib.Path(tmp);p=root/'dist/daily';p.mkdir(parents=True)
 (p/'index.json').write_text(json.dumps(idx));(p/'reconciliation-report.json').write_text(json.dumps(rec))
 report=P['write_report'](rows,now,root)
 assert report['sports']['tennis']['todaySourceReports'][0]['name']=='TennisExplorer listing'
 assert report['sourceHistorySummary'][0]['sport']=='tennis' and report['sourceHistorySummary'][0]['okOnly']==1
 assert len(P['write_report'](rows,now+dt.timedelta(minutes=1),root)['sourceHistory'])==1
print('PASS: TennisExplorer listing source history, exact attempt and source date, failure and partial evidence')

# Recovery needs an observed all-ok snapshot after an explicit failure.
# Deferrals, mixed reports and gaps must not close an open episode.
def recovery_sample(offset,states,provider='Scores24',sport='badminton'):
 t=now+dt.timedelta(minutes=offset)
 return {'sport':sport,'sourceSnapshotAt':t.isoformat(),'boardDate':t.astimezone(P['TZ']).date().isoformat(),'todaySourceReports':[{'name':provider,'states':states}]}
samples=[recovery_sample(-60,['failed']),recovery_sample(-50,['failed']),recovery_sample(-40,['deferred']),recovery_sample(-30,['failed','ok']),recovery_sample(-20,['ok']),recovery_sample(-10,['failed']),recovery_sample(-5,['partial'])]
R=P['recovery_summary']
a=R(list(reversed(samples)),now)[0]
assert a['failureEpisodes']==2 and a['observedRecoveries']==1 and a['openFailure']
assert a['failureEpisodeStartedAt']==samples[5]['sourceSnapshotAt']
assert a['lastRecoveryAt']==samples[4]['sourceSnapshotAt']
assert a['lastSuccessfulAt']==samples[4]['sourceSnapshotAt']
assert a['monitorStatus']=='recovery_unconfirmed' and a['snapshotAgeMinutes']==5
a=R(samples+[recovery_sample(0,['ok'])],now)[0]
assert a['observedRecoveries']==2 and not a['openFailure'] and a['monitorStatus']=='observed_ok'
assert a['failureEpisodeStartedAt'] is None
a=R(samples,now+dt.timedelta(hours=3))[0]
assert a['stale'] and a['openFailure'] and a['monitorStatus']=='stale_observation'
a=R([recovery_sample(-1,['partial'])],now)[0]
assert a['failureEpisodes']==0 and a['monitorStatus']=='not_fully_verified'
a=R([recovery_sample(-5,['failed']),recovery_sample(-2,['ok'],sport='tennis')],now)
assert len(a)==2 and a[0]['sport']=='badminton' and a[0]['openFailure']
assert not R([],now)
print('PASS: independent failure episodes, observed recovery, deferred/mixed safeguards and staleness')

# The payment cooldown is separate from subscription expiry or quota balance.
until=(now+dt.timedelta(hours=24)).isoformat()
assert P['sportsapi_cooldown']({'cooldownUntil':until,'cooldownReason':'payment_required'},now)=={'reason':'payment_required','until':until}
assert P['sportsapi_cooldown']({'cooldownUntil':until},now)['reason']=='rate_limit'
assert P['sportsapi_cooldown']({'cooldownUntil':now.isoformat()},now) is None
assert P['sportsapi_cooldown']({'cooldownUntil':'invalid'},now) is None
with tempfile.TemporaryDirectory() as tmp:
 root=pathlib.Path(tmp);(root/'data').mkdir()
 (root/'data/badminton-sportsapi-quota.json').write_text(json.dumps({'date':'2026-12-05','attempts':1,'cooldownUntil':until,'cooldownReason':'payment_required','private':'synthetic-secret'}))
 report=P['write_report'](rows,now,root)
 a=next(x for x in report['accounts'] if x['id']=='sportsapi_badminton')
 assert a['providerCooldown']['reason']=='payment_required'
 assert a['localQuota']['used']==1
 assert 'synthetic-secret' not in json.dumps(report)
print('PASS: sanitized payment-required cooldown reporting')

# Daily performance uses seven local calendar dates, not a rolling
# 168-hour denominator. Missing dates never become zero-success days.
D=P['performance_by_day']
sample_day=lambda t,states,provider='Scores24',sport='badminton':{'sport':sport,'sourceSnapshotAt':t.isoformat(),'boardDate':t.astimezone(P['TZ']).date().isoformat(),'todaySourceReports':[{'name':provider,'states':states}]}
boundary=dt.datetime(2026,12,5,17,tzinfo=dt.timezone.utc)
daily_samples=[sample_day(boundary-dt.timedelta(seconds=1),['ok']),sample_day(boundary,['failed']),sample_day(boundary+dt.timedelta(minutes=1),['ok','failed']),sample_day(boundary+dt.timedelta(minutes=2),['deferred']),sample_day(boundary+dt.timedelta(minutes=3),['ok'],sport='football'),sample_day(boundary-dt.timedelta(days=7),['failed'])]
daily=D(daily_samples,boundary+dt.timedelta(hours=1))
assert len(daily)==3
assert daily[0]['date']=='2026-12-05' and daily[0]['okOnly']==1
assert daily[1]['date']=='2026-12-06' and daily[1]['snapshots']==3
assert [daily[1][k] for k in ('okOnly','partialOrMixed','failedOnly','deferredOrUnconfigured')]==[0,1,1,1]
assert daily[2]['sport']=='football' and daily[2]['okOnly']==1
assert not D([],boundary)
for row in daily:
 assert sum(row[k] for k in ('okOnly','partialOrMixed','failedOnly','deferredOrUnconfigured'))==row['snapshots']
print('PASS: seven local calendar dates, source/sport isolation, status counts and missing-day handling')

# Compare each scope independently; no worldwide coverage or union estimate.
C=P['coverage_comparison']
scope_day=now.astimezone(P['TZ']).date().isoformat()
def scope(provider,status,**kw):return dict(provider=provider,status=status,date=scope_day,**kw)
comparison={'sports':{'basketball':{'lastAttemptAt':now.isoformat(),'sources':[
 scope('ESPN','ok',feed='basketball/nba',events=10,accepted=10),
 scope('ESPN','partial',feed='basketball/wnba',events=5,accepted=4),
 scope('ESPN','ok',feed='basketball/mens-college-basketball',events=0,accepted=0),
 scope('ESPN','ok',feed='private-value',events=3,accepted=3),
 scope('Scores24','ok',matches=0),scope('Betapilive','deferred',matches=0),
 scope('SportsAPI','partial',matches=2),scope('SportsAPI','partial',matches=3)]},
 'tennis':T(idx,rec,now)}}
result=C(comparison,now)
by={(x['provider'],x['scope']):x for x in result}
assert by['ESPN','basketball/nba']['acceptedPercent']==100
assert by['ESPN','basketball/wnba']['acceptedPercent']==80
assert by['ESPN','basketball/mens-college-basketball']['acceptedPercent'] is None
assert by['Scores24','dated_board']['acceptedRows']==0 and by['Scores24','dated_board']['observedRawRows'] is None
assert by['Betapilive','dated_board']['acceptedRows'] is None
assert by['SportsAPI','dated_board']['status']=='conflicting_reports' and by['SportsAPI','dated_board']['acceptedRows'] is None
assert by['TennisExplorer listing','source_date_listing']['acceptedPercent']==100
assert 'private-value' not in json.dumps(result)
assert not C({'sports':{'badminton':{'lastAttemptAt':(now+dt.timedelta(seconds=1)).isoformat(),'sources':[scope('Scores24','ok',matches=1)]}}},now)
print('PASS: independent source scopes, observed-only denominators, true zero versus missing, conflicts and tennis listing counts')

# Monthly quota pacing is a read-only scenario with explicit UTC reset.
Q=P['quota_pacing']
def pacing_account(used=500,today=20,limit=4000,cap=120):
 return {'id':'moviodds','localQuotas':[{'scope':'UTC month reservations','limit':limit,'used':used},{'scope':'UTC day reservations','limit':cap,'used':today}]}
stamp=dt.datetime(2026,12,6,0,tzinfo=dt.timezone.utc)
p=Q([pacing_account()],stamp)[0]
assert p['month']=='2026-12' and p['resetAt']=='2027-01-01T00:00:00+00:00'
assert p['remainingDays']==26 and p['monthlyRemaining']==3500
assert p['remainingPerDay']==round(3500/26,2) and p['linearScenario']==3100
assert p['maxCapScenario']==3600 and p['status']=='within_scenario'
p=Q([pacing_account(used=1000)],stamp)[0]
assert p['status']=='pace_above_limit' and p['linearScenario']==6200
p=Q([pacing_account(used=500,limit=3500)],stamp)[0]
assert p['status']=='daily_cap_scenario_above_limit'
assert Q([pacing_account(used=4000)],stamp)[0]['status']=='at_limit'
assert Q([pacing_account(used=None)],stamp)[0]['status']=='unknown'
assert Q([pacing_account(used=5,today=6)],stamp)[0]['monthlyRemaining'] is None
p=Q([pacing_account(used=1,today=1)],dt.datetime(2028,2,1,12,tzinfo=dt.timezone.utc))[0]
assert p['linearScenario'] is None and p['remainingDays']==28.5
assert p['resetAt']=='2028-03-01T00:00:00+00:00'
assert not Q([{'id':'sportsapi_badminton'}],stamp)
print('PASS: UTC monthly pacing, leap month, unknown ledgers, hypothetical cap and first-day guard')

# Current alert set is actionable and deduplicated, not a notification
# delivery log. Hourly quota exhaustion is normal pacing, not an incident.
A=P['actionable_alerts']
future=(now+dt.timedelta(hours=24)).isoformat()
accounts=[
 {'id':'sportsapi_badminton','sports':['badminton'],'state':'eligible_under_existing_gates','providerCooldown':{'reason':'payment_required','until':future},'localQuota':{'scope':'UTC day','limit':90,'used':9}},
 {'id':'sportradar_badminton','sports':['badminton'],'state':'expiry_unconfirmed'},
 {'id':'moviodds','sports':['tennis','football'],'state':'eligible_under_existing_gates','localQuotas':[{'scope':'UTC hour reservations','limit':5,'used':5},{'scope':'UTC day reservations','limit':120,'used':96},{'scope':'UTC month reservations','limit':4000,'used':None}]},
 {'id':'badmintonapi','sports':['badminton'],'state':'eligible_under_existing_gates','warning':'expires_within_1_days','daysRemaining':1,'expiresAt':future},
 {'id':'tennis_rapidapi','sports':['tennis'],'state':'disabled','warning':'expires_within_1_days','daysRemaining':1,'expiresAt':future}]
recovery=[{'sport':'badminton','provider':'SportsAPI','openFailure':True,'stale':False,'lastSuccessfulAt':None,'lastSnapshotAt':now.isoformat()},
 {'sport':'football','provider':'ESPN','openFailure':False,'stale':True,'lastSuccessfulAt':None,'lastSnapshotAt':now.isoformat()},
 {'sport':'tennis','provider':'TennisExplorer listing','openFailure':True,'stale':True,'lastSuccessfulAt':None,'lastSnapshotAt':now.isoformat()}]
alerts=A({'accounts':accounts,'sourceRecoverySummary':recovery})
by={x['id']:x for x in alerts}
assert len(alerts)==6
assert by['sportsapi_badminton:cooldown']['code']=='payment_required'
assert by['badmintonapi:expiry']['severity']=='critical'
assert by['moviodds:quota:UTC day reservations']['code']=='quota_near_limit'
assert 'moviodds:quota:UTC hour reservations' not in by
assert 'badminton:SportsAPI:recovery' not in by
assert 'tennis_rapidapi:expiry' not in by
assert by['football:ESPN:stale']['code']=='stale_observation'
assert by['tennis:TennisExplorer listing:recovery']['code']=='recovery_unconfirmed'
assert len({x['id'] for x in alerts})==len(alerts)
assert A({'accounts':[]})==[]
assert A({'accounts':[{'id':'badmintonapi','sports':['badminton'],'state':'expired'}]})[0]['severity']=='critical'
print('PASS: actionable alerts, normal hourly pacing excluded, payment deduplication, expiry and source evidence')

# Historical health evidence is descriptive, not provider uptime.
# Pure deferred reports are excluded, mixed states remain non-successes,
# and five evaluated samples spanning two local dates are required.
H=P['source_health_scores']
history=[recovery_sample(-i,['ok']) for i in (1,2,3,4,5)]
assert H(history,R(history,now),[])[0]['score'] is None
history=[recovery_sample(-1440,['ok']),recovery_sample(-1430,['partial']),recovery_sample(-1420,['failed']),recovery_sample(-10,['ok','deferred']),recovery_sample(-5,['ok']),recovery_sample(-2,['deferred'])]
h=H(history,R(history,now),[])[0]
assert (h['evaluated'],h['allOk'],h['excluded'],h['evaluatedDays'],h['score'])==(5,2,1,2,40.0)
assert h['evidenceStatus']=='latest_not_all_ok'
h=H(history[:4],R(history[:4],now),[])[0]
assert h['score'] is None and h['evidenceStatus']=='unresolved_failure'
history2=[recovery_sample(-1440,['ok'],provider='SportsAPI'),recovery_sample(-1,['ok'],provider='SportsAPI')]
h=H(history2,R(history2,now),[{'id':'sportsapi_badminton','automaticRequestsAllowed':True,'providerCooldown':{'reason':'payment_required'}}])[0]
assert h['score'] is None and h['evidenceStatus']=='account_restricted'
h=H(history2,R(history2,now+dt.timedelta(hours=3)),[])[0]
assert h['evidenceStatus']=='stale_or_unknown'
h=H([recovery_sample(-1,['deferred'])],R([recovery_sample(-1,['deferred'])],now),[])[0]
assert h['evaluated']==0 and h['score'] is None
assert H([],[],[])==[]
print('PASS: conservative health score, minimum sample, mixed and deferred states, independent current restrictions')

# Priority review never equates an empty successful response with usable
# fixture evidence, never overrides restrictions, and never sums scopes.
V=P['priority_review']
def priority_health(name,state='observed_ok',sport='badminton',score=100,states=None):
 return {'sport':sport,'provider':name,'evidenceStatus':state,'score':score,'lastStates':states or ['ok'],'lastSnapshotAt':now.isoformat()}
def priority_scope(name,count,status='ok',stamp=now,sport='badminton'):
 return {'sport':sport,'provider':name,'date':stamp.astimezone(P['TZ']).date().isoformat(),'snapshotAt':stamp.isoformat(),'status':status,'acceptedRows':count}
review={'accounts':[{'id':'sportsapi_badminton','automaticRequestsAllowed':True,'providerCooldown':{'reason':'payment_required'}}],
 'sourceHealthScores':[priority_health('Scores24'),priority_health('Betapilive','insufficient_history',score=None),priority_health('SportsAPI'),priority_health('Badminton API')],
 'sourceCoverageComparison':[priority_scope('Scores24',0),priority_scope('Betapilive',3),priority_scope('SportsAPI',20),priority_scope('Badminton API',5,stamp=now-dt.timedelta(hours=3))]}
g=next(x for x in V(review,now) if x['sport']=='badminton')
assert g['nonemptyObservedCount']==1
assert g['reviewCandidates'][0]['provider']=='Betapilive'
states={x['provider']:x['state'] for x in g['reviewCandidates']}
assert states=={'Betapilive':'nonempty_observed','Scores24':'empty_observed','SportsAPI':'restricted','Badminton API':'unverified','BWF import':'unverified'}
review['sourceHealthScores'][1]['evidenceStatus']='unresolved_failure'
g=next(x for x in V(review,now) if x['sport']=='badminton')
assert g['nonemptyObservedCount']==0
assert next(x for x in g['reviewCandidates'] if x['provider']=='Betapilive')['state']=='failure_unresolved'
review['accounts']=[{'id':'sportsapi_badminton','automaticRequestsAllowed':True,'localQuota':{'limit':90,'used':90}}]
assert next(x for x in next(y for y in V(review,now) if y['sport']=='badminton')['reviewCandidates'] if x['provider']=='SportsAPI')['state']=='restricted'
assert len(V({'accounts':[]},now))==5
assert all(g['nonemptyObservedCount']==0 for g in V({'accounts':[]},now))
print('PASS: evidence review order, empty and stale observations, restrictions and no fabricated readiness')

# Stage guard: expiry between reservation and collection removes the key
# even when the process started with a valid plan. An initially blocked
# account must not become active in the middle of the same job.
stage_config={'sportsapi_badminton':{'plan':'free','expiresAt':(now+dt.timedelta(minutes=1)).isoformat()},
 'badmintonapi':{'plan':'free','startsAt':(now+dt.timedelta(minutes=1)).isoformat()}}
stage_env=dict(env,RALLYBOOK_API_LIFECYCLE_JSON=json.dumps(stage_config))
first,initial=P['apply'](stage_env,now)
assert 'SPORTSAPI_BADMINTON_KEY' in first and 'BADMINTONAPI_FREE_KEY' not in first
later=now+dt.timedelta(minutes=1)
safe,final=P['stage_environment'](first,initial,later)
assert 'SPORTSAPI_BADMINTON_KEY' not in safe and 'BADMINTONAPI_FREE_KEY' not in safe
by={r['id']:r for r in final}
assert by['sportsapi_badminton']['state']=='expired'
assert by['badmintonapi']['state']=='deferred_until_next_refresh' and not by['badmintonapi']['automaticRequestsAllowed']
assert safe['OTHER_SOURCE_KEY']==stage_env['OTHER_SOURCE_KEY']
# Next independent refresh may evaluate the newly started plan normally.
fresh,_=P['apply'](stage_env,later)
assert fresh['BADMINTONAPI_FREE_KEY']==stage_env['BADMINTONAPI_FREE_KEY']
# All subprocess launches in the orchestrator must use the guarded boundary.
import ast
tree=ast.parse(pathlib.Path(__file__).with_name('run-github-refresh.py').read_text())
raw=[n for n in ast.walk(tree) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and isinstance(n.func.value,ast.Name) and n.func.value.id=='subprocess' and n.func.attr=='run']
guard=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='guarded_run')
assert len(raw)==1 and raw[0] in list(ast.walk(guard))
assert any(k.arg=='env' for k in raw[0].keywords)
print('PASS: stage-boundary expiry, no mid-job activation, and guarded orchestrator subprocesses')

# Real adapter network boundaries are exercised offline with a policy
# that has already expired. No quota reservation and no I/O are allowed.
from unittest.mock import patch
expired_config={'sportsapi_badminton':{'plan':'free','expiresAt':'2000-01-01T00:00:00Z'},'badmintonapi':{'plan':'free','expiresAt':'2000-01-01T00:00:00Z'}}
test_env={'SPORTSAPI_BADMINTON_KEY':'synthetic','SPORTSAPI_BADMINTON_PUBLICATION_APPROVED':'true','BADMINTONAPI_FREE_KEY':'synthetic','BADMINTONAPI_PUBLICATION_APPROVED':'true','RALLYBOOK_API_LIFECYCLE_JSON':json.dumps(expired_config)}
S=runpy.run_path(str(pathlib.Path(__file__).with_name('badminton-sportsapi.py')))
B=runpy.run_path(str(pathlib.Path(__file__).with_name('badminton-yesterday-results.py')))
assert not P['request_allowed']('sportsapi_badminton',test_env,now)
assert P['request_allowed']('sportsapi_badminton',dict(test_env,RALLYBOOK_API_LIFECYCLE_JSON='{}'),now)
assert not P['request_allowed']('sportsapi_badminton',{},now)
assert not P['request_allowed']('unknown',test_env,now)
with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,test_env,clear=True),patch('urllib.request.urlopen',side_effect=AssertionError('Unexpected network')) as net:
 root=pathlib.Path(tmp);ledger=root/'sportsapi.json'
 data,reports=S['collect'](['2026-12-05','2026-12-06'],quota_path=ledger)
 assert not data and reports[0]['status']=='deferred' and not ledger.exists()
 data,report=B['collect'](now,['2026-12-05'])
 assert not data and report['status']=='deferred'
 ledger=root/'badmintonapi.json'
 data,reports=B['collect_free'](now,['2026-12-05'],calendar_path=root/'calendar.json',ledger_path=ledger)
 assert not data and reports[0]['status']=='deferred' and not ledger.exists()
 assert net.call_count==0
print('PASS: request-boundary policy blocks expired badminton adapters without network or reservation')

# Exercise real MoviOdds/API-Football boundaries with synthetic tickets.
# The already reserved quota must not be refunded or spent again.
M=runpy.run_path(str(pathlib.Path(__file__).with_name('free-odds-supplement.py')))
F=runpy.run_path(str(pathlib.Path(__file__).with_name('api-football-supplement.py')))
from unittest.mock import patch
expired={'moviodds':{'expiresAt':'2000-01-01T00:00:00Z'},'api_sports':{'expiresAt':'2000-01-01T00:00:00Z'}}
test_env={'MOVIODDS_FREE_KEY':'synthetic','MOVIODDS_FREE_AND_PUBLICATION_APPROVED':'yes','API_SPORTS_FREE_KEY':'synthetic','GITHUB_ACTIONS':'true','GITHUB_REF':'refs/heads/main','GITHUB_RUN_ID':'offline','GITHUB_RUN_ATTEMPT':'1','RALLYBOOK_API_LIFECYCLE_JSON':json.dumps(expired)}
with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,test_env,clear=True),patch('urllib.request.urlopen',side_effect=AssertionError('Unexpected network')) as net,patch('urllib.request.build_opener',side_effect=AssertionError('Unexpected network')) as opener,patch('subprocess.run',side_effect=AssertionError('Unexpected git')) as git:
 root=pathlib.Path(tmp)
 mg=M['collect'].__globals__;fg=F['fetch'].__globals__
 with patch.dict(mg,{'TICKET':root/'movi-ticket.json','now':lambda:now}),patch.dict(fg,{'TICKET':root/'football-ticket.json','now':lambda:now}):
  M['reserve']();F['reserve']()
  assert not list(root.iterdir())
  M['save'](mg['TICKET'],{'slot':M['slot'](now),'sports':['football','badminton'],'run':'offline','attempt':'1'})
  result=M['collect']()
  assert result['deferReason']=='lifecycle_policy' and result['deferredSports']==['football','badminton']
  assert result['sports']=={} and not mg['TICKET'].exists()
  report={'hour':F['hour'](now),'requests':0,'reserved':1}
  try:F['fetch']('/odds',{},report)
  except F['Stop'] as e:assert e.reason=='lifecycle_policy'
  else:raise AssertionError('Expired API-Football request was not stopped')
  assert report['requests']==0
  assert net.call_count==opener.call_count==git.call_count==0
print('PASS: expired MoviOdds and API-Football reservations and network boundaries')

# Expired SportAPI.ai credentials cannot reserve or spend a synthetic
# ticket. Existing offline cache/form recovery may continue independently.
AI=runpy.run_path(str(pathlib.Path(__file__).with_name('sportapi-ai-private-fixtures.py')))
g=AI['collect'].__globals__
test_env={'SPORTAPI_AI_FREE_KEY':'sk_live_synthetic_test_only','SPORTAPI_AI_PRIVATE_COLLECTION_ENABLED':'yes','GITHUB_ACTIONS':'true','GITHUB_REF':'refs/heads/main','GITHUB_RUN_ID':'offline','GITHUB_RUN_ATTEMPT':'1','RALLYBOOK_API_LIFECYCLE_JSON':json.dumps({'sportapi_ai':{'expiresAt':'2000-01-01T00:00:00Z'}})}
with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,test_env,clear=True),patch('urllib.request.build_opener',side_effect=AssertionError('Unexpected network')) as net:
 root=pathlib.Path(tmp)
 overrides={k:root/(k.lower()+'.json') for k in ('TICKET','CACHE','RESULTS','REPORT','TABLES','LEDGER')}
 overrides.update(now=lambda:now,refresh_observed_form=lambda:None,reserve_remote=lambda *a:(_ for _ in ()).throw(AssertionError('Unexpected reservation')))
 with patch.dict(g,overrides):
  AI['reserve']()
  assert not overrides['TICKET'].exists() and not overrides['LEDGER'].exists()
  AI['save'](overrides['TICKET'],{'hour':AI['hour'](now),'count':4,'run':'offline','attempt':'1'})
  AI['collect']()
  report=AI['read'](overrides['REPORT'],{})
  assert report['requests']==0 and report['stopReason']=='lifecycle_policy'
  assert report['standingsSkipReason']=='lifecycle_policy' and not overrides['TICKET'].exists()
  assert not overrides['LEDGER'].exists()
  assert net.call_count==0
print('PASS: expired SportAPI.ai reservation, fixture and standings request boundaries')

# Football-Data.org lifecycle denial must not consume a new attempt,
# overwrite an existing verified cache, or send a request.
FD=runpy.run_path(str(pathlib.Path(__file__).with_name('football-data-free-recovery.py')))
g=FD['main'].__globals__
test_env={'FOOTBALLDATA':'synthetic-test-only','FOOTBALLDATA_PUBLICATION_APPROVED':'yes','RALLYBOOK_API_LIFECYCLE_JSON':json.dumps({'football_data':{'expiresAt':'2000-01-01T00:00:00Z'}})}
with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,test_env,clear=True),patch('urllib.request.build_opener',side_effect=AssertionError('Unexpected network')) as net:
 root=pathlib.Path(tmp)
 paths={k:root/(k.lower()+'.json') for k in ('OUT','MATCHES','STATE')}
 for k in ('OUT','MATCHES'):paths[k].write_text('{"retained":true}')
 with patch.dict(g,paths):
  state={}
  FD['refresh_match_feed']('synthetic-test-only',state,now,now.date())
  assert not state and not paths['STATE'].exists()
  FD['main']()
  result=FD['read'](paths['STATE'],{})
  assert result['latestCheck']['status']=='lifecycle_policy'
  assert 'matchFeed' not in result and 'attemptedAt' not in result
  assert all(paths[k].read_text()=='{"retained":true}' for k in ('OUT','MATCHES'))
  assert net.call_count==0
print('PASS: Football-Data.org expired policy preserves cache and defers without request reservation')
