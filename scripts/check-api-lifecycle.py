"""Offline lifecycle and independent fallback regression."""
import datetime as dt,json,pathlib,runpy,tempfile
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
