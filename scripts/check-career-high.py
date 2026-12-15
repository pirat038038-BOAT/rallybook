import runpy,pathlib,json
M=runpy.run_path(str(pathlib.Path(__file__).with_name('refresh-career-high.py')))
def body(pid,rank,date):
 return '<script type="application/ld+json">'+json.dumps({'@type':'Person','@id':f'https://www.wtatennis.com/players/{pid}/name','url':f'https://www.wtatennis.com/players/{pid}/name','name':'Test'})+'</script><div data-player-stats=\''+json.dumps({'career':{'singles':{'rank':rank,'highRankDate':date}}})+'\'></div>'
a=M['parse'](body(1,4,'28 Oct 24'),1);assert a['records']['singles']['date']=='2024-10-28'
assert M['parse'](body(1,4,'unknown'),1)['records']['singles']['date'] is None
for args in [(body(1,4,'28 Oct 24'),2),(body(1,0,'28 Oct 24'),1)]:
 try:M['parse'](*args);raise AssertionError('Invalid identity/rank accepted')
 except ValueError:pass
print('Career highs: official identity, discipline, date, unknown and zero-rank checks passed')

E=runpy.run_path(str(pathlib.Path(__file__).with_name('refresh-explorer-career-high.py')))
url='https://www.tennisexplorer.com/player/heliovaara/'
p={'name':'Harri Heliövaara','explorerUrl':url,'birthDate':'1989-06-04'}
sample='<table class="plDetail"><tr><td><h3>Heliövaara Harri</h3>Age: 37 (4. 6. 1989)Current/Highest rank - singles: - / 194.Current/Highest rank - doubles: 1. / 1.Sex: man</td></tr></table>'
result=E['parse'](sample,p,'men',url)
assert result['records']['singles']['rank']==194 and result['records']['doubles']['rank']==1
assert result['records']['singles']['date'] is None and result['records']['doubles']['date'] is None
for bad,person,tour,source in [(sample,{**p,'name':'Wrong Player'},'men',url),(sample,p,'women',url),(sample,{**p,'birthDate':'1990-06-04'},'men',url),(sample,p,'men','https://www.tennisexplorer.com/player/other/'),('<p>Access denied</p>',p,'men',url)]:
 try:E['parse'](bad,person,tour,source);raise AssertionError('Invalid profile accepted')
 except ValueError:pass
assert E['parse'](sample.replace('- / 194.','- / -'),p,'men',url)['records'].keys()=={'doubles'}
assert E['parse'](sample.replace('1. / 1.','1. / 9.'),p,'men',url)['records'].keys()=={'singles'}
print('TennisExplorer exact identity, two disciplines, unranked current, absent dates and invalid source checks passed')

assert E['parse'](sample,p,None,url)['tour']=='men'
assert E['parse'](sample.replace('Sex: man','Sex: woman'),p,None,url)['tour']=='women'
# Report the actual repository roster denominator, without accessing the source.
queue=E['roster']()
assert queue and all(E['url_key'](u)==u for u in queue)
assert any(t=='men' for _,t in queue.values()) and any(t=='women' for _,t in queue.values())
print('CAREER_HIGH_ROSTER',json.dumps({'total':len(queue),**{str(t):sum(g==t for _,g in queue.values()) for t in ('men','women',None)}}))

# Coverage must never count a mismatched player, tour, source or invalid rank.
other='https://www.tennisexplorer.com/player/other/'
unknown='https://www.tennisexplorer.com/player/unknown/'
fixture={url:(p,'men'),other:({'name':'Other','explorerUrl':other},'women'),unknown:({'name':'Unknown','explorerUrl':unknown},None)}
bad_record={**result,'source':other,'tour':'women'}
report=E['coverage_report'](fixture,{url:result,other:bad_record},{url:1,other:2})
assert report['men']['bothRanks']==1 and report['men']['atLeastOneRank']==1
assert report['women']['missingBothRanks']==1 and report['women']['attemptedProfiles']==1
assert report['unconfirmed']['eligibleProfiles']==1
assert E['validated_record']({**result,'records':{'singles':{'rank':True},'doubles':{'rank':0}}},p,'men',url)=={}
print('Verified all-roster coverage and rejection of invalid retained records passed')

# Date evidence is an observed archived date, not a first career achievement.
import tempfile,gzip,datetime as dt
with tempfile.TemporaryDirectory() as folder:
 folder=pathlib.Path(folder)
 candidates={url:(p,'men')}
 records={url:result}
 def publication(day,rank,kind='singles',complete=True,name=p['name']):
  players={'https://www.tennisexplorer.com/player/sample-'+str(i)+'/':{'rank':i+1,'name':'Sample '+str(i)} for i in range(100)}
  players[url]={'rank':rank,'name':name}
  pub={'date':day,'gender':'men','discipline':kind,'complete':complete,'source':'https://www.tennisexplorer.com/ranking/atp-men/?date='+day+'&t='+kind,'players':players}
  (folder/(day+'-men-'+kind+'.json.gz')).write_bytes(gzip.compress(json.dumps(pub).encode()))
 publication('2026-01-05',194)
 publication('2026-02-02',194)
 publication('2025-12-01',194,complete=False)
 publication('2025-11-03',194,name='Different Name')
 publication('2026-03-02',1,'doubles')
 publication('2027-01-04',194)
 assert E['apply_observed_dates'](candidates,records,folder,dt.date(2026,12,9))==2
 assert result['records']['singles']['observedHigh']['date']=='2026-01-05'
 assert result['records']['singles']['date'] is None
 assert result['records']['doubles']['observedHigh']['date']=='2026-03-02'
 publication('2026-04-06',100)
 assert E['apply_observed_dates'](candidates,records,folder,dt.date(2026,12,9))==1
 assert 'observedHigh' not in result['records']['singles']
print('Archived career-high date observations: exact match, earliest retained, partial/future exclusion, conflicting better rank exclusion passed')

# A provider pause must prohibit network requests but not block local recovery.
from unittest.mock import patch
with tempfile.TemporaryDirectory() as temp:
 root=pathlib.Path(temp)
 folder=root/'daily'/'rankings';folder.mkdir(parents=True)
 publication('2026-01-05',194)
 out=root/'career-high.json'
 out.write_text(json.dumps({'players':{},'explorerPlayers':{url:result},'explorerAttempts':{},'explorerRetryAfter':10**12}))
 main=E['main']
 with patch.dict(main.__globals__,{'D':root,'OUT':out,'MARKET':root/'missing.json.gz','roster':lambda cohorts=None:{url:(p,'men')}}), patch('urllib.request.urlopen',side_effect=AssertionError('Network call during pause')):
  main()
 saved=json.loads(out.read_text())
 assert saved['explorerCoverage']['sourcePaused'] is True
 assert saved['explorerCoverage']['archiveObservedDateFields']==1
 assert saved['explorerPlayers'][url]['records']['singles']['observedHigh']['date']=='2026-01-05'
 assert saved['explorerAttempts']=={}
 assert saved['playerProfileCoverage']['byRosterSource']['unclassified']['profiles']==1
 assert saved['playerProfileCoverage']['byRosterSource']['careerOnly']['fields']['birthDate']['coveragePct'] is None
print('Provider cooldown still permits verified local date enrichment without network calls')
# V92: count exact field transitions without counting new roster entries as recoveries.
assert saved['profileRefreshAudit']['sourcePaused'] is True
assert saved['profileRefreshAudit']['comparedProfiles']==1
assert saved['profileRefreshAudit']['rankLookupSuccesses']==0
delta=E['profile_gap_changes']({'a':['birthDate','heightCm'],'b':['country'],'removed':['weightKg']},{'a':['weightKg'],'b':['country'],'added':[]})
assert delta['comparedProfiles']==2 and delta['addedProfiles']==1 and delta['removedProfiles']==1
assert delta['profilesImproved']==1 and delta['profilesRegressed']==1
assert delta['fields']['birthDate']['newlyAvailable']==1
assert delta['fields']['weightKg']['newlyMissing']==1
assert delta['fields']['country']['missingAfter']==1
assert delta['fields']['heightCm']['netAvailable']==1
for field in delta['fields'].values():
 assert field['missingBefore']-field['missingAfter']==field['netAvailable']
assert E['profile_gap_changes']({}, {})['comparedProfiles']==0
print('TENNIS_PROFILE_REFRESH_DELTA_REGRESSION passed',flush=True)


# Distinguish verified official first dates from an archive observation and avoid double counting.
wurl='https://www.tennisexplorer.com/player/sample-woman/'
wp={'id':42,'name':'Sample Woman','birthDate':'1995-01-01'}
wr={'provider':'WTA','explorerUrl':wurl,'name':'Sample Woman','birthDate':'1995-01-01','records':{'singles':{'rank':5,'date':'2020-01-06'},'doubles':{'rank':10,'date':None}}}
we={'provider':'TennisExplorer','source':wurl,'tour':'women','name':'Sample Woman','birthDate':'1995-01-01','records':{'singles':{'rank':5},'doubles':{'rank':10,'observedHigh':{'rank':10,'date':'2022-03-07'}}}}
cov=E['combined_coverage']({wurl:(wp,'women')},{wurl:we},{'women:42':wr},dt.date(2026,12,9))['women']
assert cov['eligibleProfiles']==1 and cov['singlesRank']==1 and cov['doublesRank']==1
assert cov['singlesOfficialDate']==1 and cov['doublesArchiveDateOnly']==1
assert cov['allFourOfficialFields']==0 and cov['allFourIncludingArchiveDates']==1
cov=E['combined_coverage']({wurl:(wp,'women')},{wurl:we},{'women:99':wr},dt.date(2026,12,9))['women']
assert cov['singlesOfficialDate']==0 and cov['allFourIncludingArchiveDates']==0
wr['records']['doubles']={'rank':9,'date':None}
cov=E['combined_coverage']({wurl:(wp,'women')},{wurl:we},{'women:42':wr},dt.date(2026,12,9))['women']
assert cov['rankConflicts']==1 and cov['doublesArchiveDateOnly']==0
print('Combined career-high coverage separates official and observed dates, excludes wrong IDs and flags rank conflicts')

# Classify only fixed safe diagnostic labels and distinguish never checked from legacy attempts.
import urllib.error
assert E['attempt_reason'](urllib.error.HTTPError(url,403,'Forbidden',{},None))=='access_denied'
assert E['attempt_reason'](urllib.error.HTTPError(url,429,'Too many requests',{},None))=='rate_limited'
assert E['attempt_reason'](urllib.error.HTTPError(url,404,'Not found',{},None))=='profile_not_found'
assert E['attempt_reason'](ValueError('Player name mismatch'))=='name_mismatch'
assert E['attempt_reason'](ValueError('No explicit career high'))=='no_verified_high'
assert E['attempt_reason'](TimeoutError())=='timeout'
assert E['attempt_reason'](ValueError('unexpected provider payload'))=='parse_error'
summary=E['summarize_attempts'](fixture,{url:1,other:2},{url:{'reason':'verified_both'}})
assert summary['men']['outcomes']=={'verified_both':1}
assert summary['women']['outcomes']=={'legacy_unknown':1}
assert summary['unconfirmed']['neverAttempted']==1
with tempfile.TemporaryDirectory() as temp:
 root=pathlib.Path(temp);out=root/'career-high.json'
 out.write_text(json.dumps({'players':{},'explorerPlayers':{url:result},'explorerAttempts':{url:__import__('time').time()}}))
 main=E['main']
 with patch.dict(main.__globals__,{'D':root,'OUT':out,'MARKET':root/'missing.json.gz','roster':lambda cohorts=None:{url:(p,'men'),other:({'name':'Other','explorerUrl':other},'women')}}),patch('urllib.request.urlopen',side_effect=urllib.error.HTTPError(url,429,'Rate limited',{'Retry-After':'7200'},None)) as mock:
  main()
 saved=json.loads(out.read_text())
 assert mock.call_count==1
 assert saved['explorerCoverage']['sourcePaused'] is True
 assert saved['explorerRetryAfter']>saved['explorerAttempts'][other]+7100
 assert saved['explorerAttemptOutcomes'][other]['reason']=='rate_limited'
 assert saved['explorerAttemptCoverage']['byTour']['women']['outcomes']=={'rate_limited':1}
 assert saved['explorerPlayers'][url]['records']['singles']['rank']==194
 assert url not in saved['explorerAttemptOutcomes']
print('Attempt diagnostics and mid-cycle provider pause preserve verified data and defer unattempted profiles')

# Queue balances first-time men, women and unclassified historical profiles.
many={}
for group in ('men','women',None):
 for i in range(10):
  u='https://www.tennisexplorer.com/player/'+str(group).lower()+'-'+str(i)+'/'
  many[u]=({'name':str(group)+str(i),'rank':i+1},group)
verified={u:{} for u in many}
jobs=E['select_jobs'](many,verified,{},{},10**9)
assert len(jobs)==8 and len({j[0] for j in jobs})==8
assert all(sum(j[2]==g for j in jobs)>=2 for g in ('men','women',None))
first=jobs[0][0]
jobs=E['select_jobs'](many,verified,{first:10**9-100},{},10**9)
assert first not in [j[0] for j in jobs]
assert jobs[0][2]=='women'
one={first:many[first]}
assert E['select_jobs'](one,verified,{first:10**9-2*86400},{first:{'reason':'profile_not_found'}},10**9)==[]
assert len(E['select_jobs'](one,verified,{first:10**9-2*86400},{first:{'reason':'timeout'}},10**9))==1
print('Balanced all-player queue, request cap, retry cooldown and rotation passed')

# A ranking archive can fill an explicitly labeled observation without any career-high profile.
with tempfile.TemporaryDirectory() as temp:
 folder=pathlib.Path(temp)
 publication('2026-01-05',200)
 publication('2026-02-02',194)
 publication('2026-03-02',194)
 publication('2025-12-01',100,complete=False)
 publication('2025-11-03',90,name='Different Name')
 publication('2027-01-04',1)
 publication('2026-04-06',4,'doubles')
 archive=E['archive_best_ranks']({url:(p,None)},folder,dt.date(2026,12,9))
 assert archive[url]['tour']=='men'
 assert archive[url]['records']['singles']['rank']==194
 assert archive[url]['records']['singles']['date']=='2026-02-02'
 assert archive[url]['records']['doubles']['rank']==4
 assert 'not confirmed career high' in archive[url]['records']['singles']['basis']
 assert E['observed_high_dates']({url:(p,None)},{},folder,dt.date(2026,12,9),archive)=={}
 assert E['archive_best_ranks']({url:(p,'women')},folder,dt.date(2026,12,9))=={}
print('Bulk archive best ranks require complete publications and exact identity, and never imply career highs')
# Recover complete publication rows even when a stored player name has a middle
# name, initials, punctuation or a year suffix. URL and tour remain mandatory.
for short,full,dob in [
 ('Machado M.','Miguel Angel Machado','2006-06-10'),
 ('Goncalves Ceolin J.','Joao Vitor Goncalves Ceolin','1999-05-03'),
 ('Igor Ribeiro Marcondes','Marcondes Igor','1997-06-16'),
 ('Mateus Alves','Alves Mateus (2001)','2001-01-23'),
 ('Stefano Dagostino',"D'Agostino Stefano",'2003-11-03'),
]:
 player={'name':short,'birthDate':dob}
 row={'name':full}
 assert E['archive_name_compatible'](player,row,'men','men')
 assert not E['archive_name_compatible'](player,row,'women','men')
 assert not E['archive_name_compatible'](player,row,None,'men')
 assert not E['archive_name_compatible'](player,{'name':'Unrelated Person'},'men','men')
 assert not E['archive_name_compatible'](player,{**row,'birthDate':'1990-01-01'},'men','men')
assert not E['archive_name_compatible']({'name':'Mateus Alves','birthDate':'2002-01-23'},{'name':'Alves Mateus (2001)'},'men','men')
with tempfile.TemporaryDirectory() as temp:
 folder=pathlib.Path(temp)
 publication('2026-01-05',300,name='Heliovaara H.')
 publication('2026-02-02',250,name='Harri Middle Heliovaara')
 publication('2026-03-02',10,name='Unrelated Person')
 publication('2026-04-06',2,'doubles',name='Heliovaara H.')
 recovered=E['archive_best_ranks']({url:(p,'men')},folder,dt.date(2026,12,9))
 assert recovered[url]['records']['singles']['rank']==250
 assert recovered[url]['records']['doubles']['rank']==2
 assert recovered[url]['name']==p['name']
 assert 'not confirmed career high' in recovered[url]['records']['singles']['basis']


# V4.2: positive local observations for directly checked daily fixture identities.
with tempfile.TemporaryDirectory() as temp:
 folder=pathlib.Path(temp)
 registry=folder/'registry.json'
 person={'name':'Heliovaara H.','sourceName':'Heliovaara H.','url':url,'profileSource':url,'profileChecked':'2026-01-01','gender':'men','country':'Finland','birthDate':'1989-06-04'}
 def fixture_registry(p):
  registry.write_text(json.dumps({'players':{'player/heliovaara':p}}))
 fixture_registry(person)
 codes={'finland':'FI','fi':'FI','se':'SE'}
 day='2026-02-02'
 publication(day,194,name='Heliovaara Harri')
 file=folder/(day+'-men-singles.json.gz')
 pub=json.loads(gzip.decompress(file.read_bytes()))
 pub['players'][url]['country']='FI'
 def write_pub():
  file.write_bytes(gzip.compress(json.dumps(pub).encode()))
 write_pub()
 today=dt.date(2026,12,9)
 def recover(a=None,c=None):
  a={} if a is None else a
  s=E['supplement_daily_registry_archive']({} if c is None else c,a,registry,folder,today,codes)
  return a,s
 a,s=recover()
 assert s['addedFields']==1 and a[url]['records']['singles']['rank']==194
 assert 'not confirmed career high' in a[url]['records']['singles']['basis']
 assert recover(a)[1]['addedFields']==0
 assert recover(c={url:({'name':'Other Person'},'men')})[1]['addedFields']==0
 assert recover(c={url:({'name':p['name'],'birthDate':'1990-01-01'},'men')})[1]['addedFields']==0
 for bad in ({**person,'profileSource':other},{**person,'profileChecked':'2027-01-01'},{**person,'gender':'women'},{**person,'sourceName':'Other X.'},{**person,'country':'Unknown'}):
  fixture_registry(bad);assert recover()[1]['addedFields']==0
 fixture_registry(person)
 for bad in ({'country':'SE'},{'name':'Wrong Name'},{'birthDate':'1990-01-01'}):
  original=pub['players'][url].copy();pub['players'][url].update(bad);write_pub()
  assert recover()[1]['addedFields']==0
  pub['players'][url]=original
  write_pub()
 pub['complete']=False;write_pub();assert recover()[1]['addedFields']==0
print('PASS DB v4.2 daily registry observed archive recovery, immutable ranks and URL/tour/date/country/name/DOB guards')

# Separate verified career highs from provisional archive fallback and count actual missing cells.
today=dt.date(2026,12,9)
audit=E['combined_coverage']({url:(p,None)},{},{},today,archive)['men']
assert audit['eligibleProfiles']==1
assert audit['singlesRank']==0 and audit['doublesRank']==0
assert audit['singlesArchiveRankOnly']==1 and audit['doublesArchiveRankOnly']==1
assert audit['singlesMissingDate']==0 and audit['doublesMissingRank']==0
assert audit['allFourIncludingArchiveFallback']==1 and audit['allFourOfficialFields']==0
audit=E['combined_coverage']({url:(p,'men')},{url:result},{},today,archive)['men']
assert audit['singlesRank']==1 and audit['singlesArchiveDateOnly']==1
assert audit['doublesRank']==1 and audit['doublesArchiveDateOnly']==0
assert audit['doublesMissingDate']==1
assert audit['allFourIncludingArchiveFallback']==0
# Audit the real retained repository data without network access or mutation.
root=E['D']
actual_roster=E['roster']()
actual=json.loads((root/'career-high.json').read_text())
actual_archive=E['archive_best_ranks'](actual_roster,root/'daily/rankings',dt.datetime.now(dt.timezone.utc).date())
actual_coverage=E['combined_coverage'](actual_roster,actual.get('explorerPlayers',{}),actual.get('players',{}),dt.datetime.now(dt.timezone.utc).date(),actual_archive)
assert sum(r['eligibleProfiles'] for r in actual_coverage.values())==len(actual_roster)
for row in actual_coverage.values():
 for k in ('singles','doubles'):
  assert row[k+'Rank']+row[k+'ArchiveRankOnly']+row[k+'MissingRank']==row['eligibleProfiles']
  assert row[k+'OfficialDate']+row[k+'ArchiveDateOnly']+row[k+'ArchiveRankOnly']+row[k+'MissingDate']==row['eligibleProfiles']
print('CAREER_HIGH_REAL_ARCHIVE_AUDIT '+json.dumps({'archiveProfiles':len(actual_archive),'byTour':actual_coverage},sort_keys=True),flush=True)

# Read-only preview against the actual published archive. Do not rewrite data in CI.
preview=json.loads(json.dumps(actual.get('archiveBestPlayers',{})))
preview_roster=dict(actual_roster)
E['ranking_exception_roster'](preview_roster,{},root)
preview_roster,_=E['daily_roster_candidates'](preview_roster,root/'daily/dates',dt.datetime.now(dt.timezone(dt.timedelta(hours=7))).date())
codes=json.loads((root.parent/'scripts/data/country-codes.json').read_text())
preview_stats=E['supplement_daily_registry_archive'](preview_roster,preview,root/'daily/upcoming-registry.json',root/'daily/rankings',dt.datetime.now(dt.timezone.utc).date(),codes)
old_archive=actual.get('archiveBestPlayers',{})
assert all(preview[u]['records'][k]==r for u,p in old_archive.items() for k,r in p['records'].items())
assert preview_stats['addedFields']==sum(k not in old_archive.get(u,{}).get('records',{}) for u,p in preview.items() for k in p['records'])
print('TENNIS_DB_V42_REAL_PREVIEW '+json.dumps(preview_stats,sort_keys=True),flush=True)

# ATP rank-one milestones are strictly URL/name/tour bound, and counted once.
seeds=E['atp_seed_records'](actual_roster,dt.date(2026,12,9))
assert len(seeds)>=3
assert all(r['provider']=='ATP' and r['tour']=='men' for r in seeds.values())
assert all(v['rank']==1 and v['source'].startswith('https://www.atptour.com/') for r in seeds.values() for v in r['records'].values())
assert not E['atp_seed_records']({url:(p,'women')},dt.date(2026,12,9))
assert not E['atp_seed_records']({url:({'name':'Wrong Player'},'men')},dt.date(2026,12,9))
assert not E['atp_seed_records']({url:(p,'men')},dt.date(2026,6,7))
audit=E['combined_coverage'](actual_roster,actual.get('explorerPlayers',{}),actual.get('players',{}),dt.date(2026,12,9),actual_archive,seeds)
assert audit['men']['singlesOfficialDate']>=3
print('ATP_OFFICIAL_SEED_AUDIT '+json.dumps({'profiles':len(seeds),'byTour':audit},sort_keys=True))

# Reviewed ATP evidence: exact URL, independently matching birth date, explicit discipline.
with tempfile.TemporaryDirectory() as temp:
 path=pathlib.Path(temp)/'atp.json'
 row={'name':p['name'],'explorerUrl':url,'birthDate':p['birthDate'],'discipline':'singles','rank':194,'date':'2011-12-05','reviewedAt':'2026-12-09','source':'https://www.atptour.com/en/players/harri-heliovaara/h808/overview','basis':'explicit ATP career high and first attainment'}
 path.write_text(json.dumps([row]))
 assert E['import_atp_evidence']({url:(p,'men')},path,today,{})=={}
 imported=E['import_atp_evidence']({url:(p,'men')},path,today,{url:result})
 assert imported[url]['records']['singles']['rank']==194
 path.write_text(json.dumps([row,{**row,'date':'2011-12-12'}]))
 assert E['import_atp_evidence']({url:(p,'men')},path,today,{url:result})=={}
 path.write_text(json.dumps([{**row,'birthDate':'1990-01-01'},{**row,'source':'https://untrusted.example/atp'}]))
 assert E['import_atp_evidence']({url:(p,'men')},path,today,{url:result})=={}
actual_import=E['import_atp_evidence'](actual_roster,E['ROOT']/'data/atp-career-high-evidence.json',today,actual.get('explorerPlayers',{}))
assert len(actual_import)>=1
print('ATP_REVIEWED_IMPORT_AUDIT '+json.dumps({'profiles':len(actual_import),'fields':sum(len(v['records']) for v in actual_import.values())}))

# Keep review-pending and conflicting evidence visible, never count it as published.
with tempfile.TemporaryDirectory() as temp:
 path=pathlib.Path(temp)/'atp.json'
 path.write_text(json.dumps([row]))
 pending={}
 assert E['import_atp_evidence']({url:(p,'men')},path,today,{},pending)=={}
 assert pending['outcomes']=={'awaiting_profile_corroboration':1}
 assert pending['acceptedFields']==0
 conflicting={**result,'records':{'singles':{'rank':193}}}
 audit={}
 assert E['import_atp_evidence']({url:(p,'men')},path,today,{url:conflicting},audit)=={}
 assert audit['outcomes']=={'rank_conflict':1}
 audit={}
 assert E['import_atp_evidence']({url:(p,'men')},path,today,{url:result},audit)[url]['records']['singles']['rank']==194
 assert audit['acceptedFields']==1
atp_audit={}
actual_import=E['import_atp_evidence'](actual_roster,E['ROOT']/'data/atp-career-high-evidence.json',today,actual.get('explorerPlayers',{}),atp_audit)
assert atp_audit['inputRows']==5
assert atp_audit['acceptedFields']>=1
print('ATP_EVIDENCE_REVIEW_AUDIT '+json.dumps(atp_audit,sort_keys=True))

# ATP explicit overview parser: matching heading and DOB, unique career rank/date.
fixture_html='<html><h1>Harri Heliovaara</h1><div>Singles Doubles</div><div>194 Career High Rank (2011.12.05)</div><div>Age 37 (1989/06/04)</div></html>'
assert E['parse_atp_overview'](fixture_html,p)=={'rank':194,'date':'2011-12-05'}
for bad in [fixture_html.replace('Harri Heliovaara','Wrong Player'),fixture_html.replace('1989/06/04','1990/06/04'),fixture_html.replace('Singles Doubles','Doubles'),fixture_html.replace('</html>','<div>1 Career High Rank (2026.01.01)</div></html>')]:
 try:E['parse_atp_overview'](bad,p);raise AssertionError('Invalid ATP overview accepted')
 except ValueError:pass
print('ATP explicit overview parser: identity, birth date and unique discipline statement passed')

# Pending ATP evidence gets one existing slot, not additional requests.
with tempfile.TemporaryDirectory() as temp:
 evidence=pathlib.Path(temp)/'pending.json'
 sample_pending={'name':p['name'],'birthDate':p['birthDate'],'explorerUrl':url,'discipline':'singles','rank':194,'date':'2011-12-05'}
 evidence.write_text(json.dumps([sample_pending]))
 assert E['atp_pending_urls']({url:(p,'men')},{url:{}},evidence,today)=={url}
 assert E['atp_pending_urls']({url:(p,'men')},{url:result['records']},evidence,today)==set()
 assert E['atp_pending_urls']({url:({**p,'birthDate':'1990-01-01'},'men')},{url:{}},evidence,today)==set()
all_candidates={**many,url:(p,'men')}
all_verified={u:{} for u in all_candidates}
priority_jobs=E['select_jobs'](all_candidates,all_verified,{},{},10**9,pending={url})
assert len(priority_jobs)==8 and priority_jobs[0][0]==url
assert len({j[0] for j in priority_jobs})==8
assert all(any(j[2]==group for j in priority_jobs) for group in ('men','women',None))
deferred=E['select_jobs'](all_candidates,all_verified,{url:10**9-100},{},10**9,pending={url})
assert len(deferred)==8 and url not in {j[0] for j in deferred}
print('ATP corroboration slot: identity bound, no duplicate, balanced queue, cooldown and unchanged cap passed')

# Positive-only WTA archived rank rows can add evidence, but not prove career highs.
with tempfile.TemporaryDirectory() as temp:
 folder=pathlib.Path(temp)
 testday='2026-12-07'
 wp={'id':123,'name':'Example Player','birthDate':'1998-01-02'}
 wu='https://www.tennisexplorer.com/player/example-wta/'
 wp2={'id':124,'name':'Example Other','birthDate':'1999-01-02'}
 wu2='https://www.tennisexplorer.com/player/example-other/'
 row={'rank':42,'name':wp['name'],'birthDate':wp['birthDate'],'officialId':123,'date':testday,'provider':'WTA Official','source':'https://www.wtatennis.com/rankings/doubles','publicationSource':'https://api.wtatennis.com/tennis/players/ranked?pageSize=100&type=rankDoubles&metric=DOUBLES&sort=asc'}
 pub={'date':testday,'complete':False,'players':{wu:row,wu2:{**row,'officialId':124,'name':wp2['name']}}}
 (folder/(testday+'.json.gz')).write_bytes(gzip.compress(json.dumps(pub).encode()))
 c={wu:(wp,'women'),wu2:(wp2,'women')}
 ar={}
 stats=E['add_wta_doubles_archive'](c,ar,folder,today)
 assert stats['addedProfiles']==1 and stats['addedFields']==1
 assert ar[wu]['records']['doubles']['rank']==42 and wu2 not in ar
 assert 'not confirmed career high' in ar[wu]['records']['doubles']['basis']
 ar[wu]['records']['doubles']['rank']=43
 stats=E['add_wta_doubles_archive'](c,ar,folder,today)
 assert stats['sameDateConflicts']==1 and ar[wu]['records']['doubles']['rank']==43
 ar[wu]['records']['doubles']['date']='2026-11-30'
 stats=E['add_wta_doubles_archive'](c,ar,folder,today)
 assert stats['improvedFields']==1 and ar[wu]['records']['doubles']['rank']==42
 assert E['add_wta_doubles_archive'](c,{},folder,dt.date(2026,12,6))['matchedProfiles']==0
archive_before=len(actual_archive)
wta_supplement=E['add_wta_doubles_archive'](actual_roster,actual_archive,root/'doubles-data/official-rankings',today)
assert len(actual_archive)==archive_before+wta_supplement['addedProfiles']
assert wta_supplement['matchedProfiles']>0
print('WTA_ARCHIVE_SUPPLEMENT_AUDIT '+json.dumps(wta_supplement,sort_keys=True),flush=True)

# A valid player profile may identify a player even when both career-high ranks are absent.
empty_profile=sample.replace('- / 194.','- / -').replace('1. / 1.','- / -')
identity=E['parse'](empty_profile,p,None,url,allow_empty=True)
assert identity['tour']=='men' and identity['birthDate']==p['birthDate'] and identity['records']=={}
try:E['parse'](empty_profile,p,None,url);raise AssertionError('Empty rank profile counted as career high')
except ValueError:pass
unclassified={url:({'name':p['name'],'explorerUrl':url},None)}
recovered,stats=E['recover_identities'](unclassified,{url:identity},{})
assert stats['resolvedMen']==1 and stats['unconfirmedAfter']==0
assert recovered[url][1]=='men' and recovered[url][0]['birthDate']==p['birthDate']
assert E['validated_record'](identity,*recovered[url],url)=={}
recovered,stats=E['recover_identities'](unclassified,{url:identity},{url:{**identity,'tour':'women'}})
assert stats['conflicts']==1 and recovered[url][1] is None
recovered,stats=E['recover_identities'](unclassified,{url:{**identity,'name':'Different Player'}},{})
assert stats['unconfirmedAfter']==1
real_recovered,real_identity_stats=E['recover_identities'](actual_roster,actual.get('explorerIdentities',{}),actual.get('explorerPlayers',{}))
assert len(real_recovered)==len(actual_roster)
assert real_identity_stats['unconfirmedBefore']==real_identity_stats['resolvedMen']+real_identity_stats['resolvedWomen']+real_identity_stats['unconfirmedAfter']
print('TENNIS_PROFILE_IDENTITY_AUDIT '+json.dumps(real_identity_stats,sort_keys=True),flush=True)

# Match category is separate from verified player identity; require played events and exact URL/name.
import hashlib
with tempfile.TemporaryDirectory() as temp:
 folder=pathlib.Path(temp);year=folder/'2026';year.mkdir()
 pid=hashlib.sha256(url.encode()).hexdigest()[:20]
 def gzwrite(path,value):path.write_bytes(gzip.compress(json.dumps(value).encode()))
 events={'a':{'url':'https://www.tennisexplorer.com/atp-men/example-a/'},'b':{'url':'https://www.tennisexplorer.com/atp-men/example-b/'},'c':{'url':'https://www.tennisexplorer.com/wta-women/example-c/'},'d':{'url':'https://www.tennisexplorer.com/mix/example/'}}
 gzwrite(folder/'index.json.gz',{'players':{pid:{'url':url,'name':p['name']}},'events':events})
 row={'event':'a','discipline':'singles','gender':'men','finished':1,'last':'2026-10-01'}
 rows=[row,{**row,'event':'b'},{**row,'event':'d','gender':'mixed'}]
 shard=year/(pid[:2]+'.json.gz')
 gzwrite(shard,{pid:rows})
 observed,stats=E['competition_evidence'](unclassified,folder,today)
 assert observed[url]['category']=='men' and observed[url]['distinctEvents']==2
 assert stats['matchedMen']==1 and stats['insufficient']==0
 gzwrite(shard,{pid:rows+[{**row,'event':'c','gender':'women'}]})
 observed,stats=E['competition_evidence'](unclassified,folder,today)
 assert not observed and stats['conflicts']==1
 gzwrite(shard,{pid:[row,{**row,'event':'b','finished':0}]})
 assert E['competition_evidence'](unclassified,folder,today)[0]=={}
 gzwrite(shard,{pid:rows})
 assert E['competition_evidence']({url:({'name':'Wrong Person'},None)},folder,today)[0]=={}
 assert E['competition_evidence']({url:(p,'men')},folder,today)[0]=={}
actual_categories,category_stats=E['competition_evidence'](real_recovered,root/'careers',today)
assert category_stats['unconfirmedProfiles']==category_stats['matchedMen']+category_stats['matchedWomen']+category_stats['conflicts']+category_stats['insufficient']
assert all(real_recovered[u][1] is None for u in actual_categories)
print('TENNIS_COMPETITION_CATEGORY_AUDIT '+json.dumps(category_stats,sort_keys=True),flush=True)

# Physical profile fields require explicit values and matching identity.
physical_sample=sample.replace('Sex: man','Sex: man Height / Weight: 188 cm / 82 kg Plays: right')
physical_record=E['parse'](physical_sample,p,'men',url)
assert physical_record['physical']=={'heightCm':188,'weightKg':82.0,'hand':'right'}

# V98: carry only genuinely absent physical fields for the same full-date identity.
blank=E['parse'](sample,p,'men',url,allow_empty=True)
assert E['retain_partial_physical'](blank,physical_record,physical_record,p,'men',url)==3
assert blank['physical']==physical_record['physical'] and '_absentPhysical' not in blank
partial=E['parse'](sample.replace('Sex: man','Sex: man Height / Weight: 189 cm / - Plays: -'),p,'men',url,allow_empty=True)
assert E['retain_partial_physical'](partial,physical_record,physical_record,p,'men',url)==2
assert partial['physical']=={'heightCm':189,'weightKg':82.0,'hand':'right'}
invalid=E['parse'](sample.replace('Sex: man','Sex: man Height / Weight: 20 cm / 5 kg Plays: unknown'),p,'men',url,allow_empty=True)
assert E['retain_partial_physical'](invalid,physical_record,physical_record,p,'men',url)==0
assert invalid['physical']=={}
ambiguous=E['parse'](sample,p,'men',url,allow_empty=True)
different={**physical_record,'physical':{'heightCm':190}}
assert E['retain_partial_physical'](ambiguous,physical_record,different,p,'men',url)==2
assert 'heightCm' not in ambiguous['physical']
wrong_birth={**physical_record,'birthDate':'1990-06-04'}
fresh=E['parse'](sample,p,'men',url,allow_empty=True)
assert E['retain_partial_physical'](fresh,wrong_birth,None,p,'men',url)==0
no_birth=E['parse'](sample.replace('Age: 37 (4. 6. 1989)','Age: 37'),{'name':p['name'],'explorerUrl':url},'men',url,allow_empty=True)
assert E['retain_partial_physical'](no_birth,physical_record,None,{'name':p['name']},'men',url)==0
print('TENNIS_EXPLORER_PHYSICAL_RETENTION_REGRESSION passed',flush=True)

assert E['profile_fields']('Height / Weight: 20 cm / 5 kg Plays: unknown')=={}
assert E['profile_fields']('Height / Weight: 188 cm / 82 kg Height / Weight: 190 cm / 84 kg Plays: left Plays: right')=={}
candidates={url:(p,'men')}
catalog_fixture={url:{'name':p['name'],'gender':'men','birthDate':p['birthDate'],'country':'FI'}}
supplements,stats=E['supplement_profile_fields'](candidates,{}, {url:physical_record},{},catalog_fixture,today)
assert supplements[url]['fields']['heightCm']['value']==188 and supplements[url]['fields']['country']['value']=='FI'
assert 'birthDate' not in supplements[url]['fields']
supplements,stats=E['supplement_profile_fields'](candidates,{}, {url:physical_record},{url:{'heightCm':190}},catalog_fixture,today)
assert stats['conflicts']['heightCm']==1 and 'heightCm' not in supplements[url]['fields']
supplements,stats=E['supplement_profile_fields'](candidates,{}, {},{url:{'heightCm':190}},{url:{'name':'Wrong Player'}},today)
assert not supplements
legacy_profiles,profile_catalog=E['local_profile_sources']()
actual_supplements,profile_stats=E['supplement_profile_fields'](real_recovered,actual.get('explorerIdentities',{}),actual.get('explorerPlayers',{}),legacy_profiles,profile_catalog,today)
assert profile_stats['profiles']==len(actual_supplements)
assert all(u in real_recovered for u in actual_supplements)
print('TENNIS_PROFILE_FIELD_AUDIT '+json.dumps(profile_stats,sort_keys=True),flush=True)

# Field availability is a partition: original, recovered, supplemented, or missing.
base={url:({'name':p['name'],'country':'FI'},None)}
recovered={url:({'name':p['name'],'country':'FI','birthDate':p['birthDate']},'men')}
extra={url:{'source':url,'name':p['name'],'fields':{'birthDate':{'value':p['birthDate']},'heightCm':{'value':188},'hand':{'value':'right'}}}}
report=E['profile_coverage'](base,recovered,extra,{},today)
assert report['total']['profiles']==1 and report['byTour']['men']['profiles']==1
assert report['total']['fields']['birthDate']['recovered']==1 and report['total']['fields']['birthDate']['supplemented']==0
assert report['total']['fields']['heightCm']['supplemented']==1
assert report['total']['fields']['country']['original']==1
assert report['total']['fields']['weightKg']['missing']==1
assert report['total']['allFiveAvailable']==0
combined_real=E['combined_coverage'](real_recovered,actual.get('explorerPlayers',{}),actual.get('players',{}),today,actual_archive,seeds)
report=E['profile_coverage'](actual_roster,real_recovered,actual_supplements,combined_real,today)
assert report['total']['profiles']==len(actual_roster)==report['careerHighProfiles']
for group in [report['total'],*report['byTour'].values()]:
 for x in group['fields'].values():
  assert x['original']+x['recovered']+x['supplemented']==x['available']
  assert x['available']+x['missing']==group['profiles']
  assert 0<=x['coveragePct']<=100
print('TENNIS_PROFILE_COVERAGE_AUDIT '+json.dumps(report,sort_keys=True),flush=True)

# V88: exclusive roster provenance, including historical and doubles-index players.
source_groups={}
assert E['roster'](source_groups)==actual_roster
assert set(source_groups)==set(actual_roster)
assert set(source_groups.values())<= {'singlesDirectory','doublesOnly','careerOnly'}
source_report=E['profile_coverage'](actual_roster,real_recovered,actual_supplements,combined_real,today,source_groups)
segments=source_report['byRosterSource']
assert sum(g['profiles'] for g in segments.values())==len(actual_roster)
for key in ('birthDate','heightCm','weightKg','hand','country'):
 for count in ('original','recovered','supplemented','available','missing'):
  assert sum(g['fields'][key][count] for g in segments.values())==source_report['total']['fields'][key][count]
 for g in segments.values():
  row=g['fields'][key]
  assert row['available']+row['missing']==g['profiles']
  assert row['coveragePct'] is None if not g['profiles'] else 0<=row['coveragePct']<=100
assert segments['unclassified']['profiles']==0
sample=E['profile_coverage'](base,recovered,extra,{},today,{url:'doublesOnly'})
assert sample['byRosterSource']['doublesOnly']['fields']['heightCm']['supplemented']==1
assert sample['byRosterSource']['careerOnly']['fields']['heightCm']['coveragePct'] is None
print('TENNIS_ROSTER_SOURCE_COVERAGE '+json.dumps(segments,sort_keys=True),flush=True)


# Missing field priority respects the request cap and the same provider cooldown.
gaps=E['missing_profile_fields']({url:(p,'men')},{},{},{url:physical_record},today)
assert set(gaps[url])=={'country'}
gaps=E['missing_profile_fields']({url:(p,'men')},{url:{'source':url,'name':p['name'],'fields':{'country':{'value':'FI','source':'retained profile catalog'}}}},{},{url:physical_record},today)
assert gaps[url]==[]
u1='https://www.tennisexplorer.com/player/test-one/'
u2='https://www.tennisexplorer.com/player/test-two/'
u3='https://www.tennisexplorer.com/player/test-three/'
c={u1:({'name':'One','rank':20},'men'),u2:({'name':'Two','rank':30},'men'),u3:({'name':'Three','rank':1000},'men')}
v={u:{} for u in c};g={u1:['heightCm'],u2:['heightCm','weightKg'],u3:['heightCm','weightKg','hand']}
assert E['select_jobs'](c,v,{},{},10**9,limit=2,gaps=g)[0][0]==u2
c={**all_candidates,**c};v={u:{} for u in c}
jobs=E['select_jobs'](c,v,{u1:10**9-2*86400},{u1:{'reason':'timeout'}},10**9,pending={url},gaps=g)
assert len(jobs)==8 and len({j[0] for j in jobs})==8 and jobs[0][0]==url and jobs[1][0]==u1
assert all(any(j[2]==t for j in jobs) for t in ('men','women',None))
jobs=E['select_jobs'](c,v,{u1:10**9-100},{u1:{'reason':'timeout'}},10**9,pending={url},gaps=g)
assert u1 not in {j[0] for j in jobs}
actual_verified={u:E['validated_record'](actual.get('explorerPlayers',{}).get(u),person,tour,u) for u,(person,tour) in real_recovered.items()}
actual_gaps=E['missing_profile_fields'](real_recovered,actual_supplements,actual.get('explorerIdentities',{}),actual.get('explorerPlayers',{}),today)
actual_jobs=E['select_jobs'](real_recovered,actual_verified,actual.get('explorerAttempts',{}),actual.get('explorerAttemptOutcomes',{}),__import__('time').time(),gaps=actual_gaps)
queue_report=E['recovery_queue_report'](actual_jobs,actual_gaps,actual_verified,actual.get('explorerAttempts',{}))
assert queue_report['selected']<=8
assert queue_report['selected']==queue_report['firstAttempts']+queue_report['retryAttempts']
print('TENNIS_MISSING_FIELD_QUEUE_AUDIT '+json.dumps(queue_report,sort_keys=True),flush=True)

# Explicit WTA metric units only; no inference from unitless numbers.
extract=runpy.run_path(str(E['ROOT']/'scripts/wta-physical-fields.py'))['physical_fields']
assert extract({'height':'180 cm','weight':{'value':70,'unitCode':'KGM'}})=={'heightCm':180,'weightKg':70}
assert extract({'height':180,'weight':70})=={}
assert extract({'heightCm':180,'height':'181 cm','weight':{'value':140,'unitCode':'LBR'}})=={}
wurl='https://www.tennisexplorer.com/player/example-wta/'
wp={'id':123,'name':'Example Player','birthDate':'1998-01-02'}
wc={wurl:(wp,'women')}
with tempfile.TemporaryDirectory() as temp:
 folder=pathlib.Path(temp)
 row={'rankedAt':'2026-12-07T00:00:00Z','player':{'id':123,'fullName':wp['name'],'dateOfBirth':wp['birthDate'],'heightCm':180,'weight':'70 kg'}}
 gzwrite(folder/'2026-12-07.json.gz',[row])
 evidence,stats=E['wta_physical_evidence'](wc,{},folder,today)
 assert stats['profilesWithMeasurements']==1 and evidence[wurl]['heightCm']['value']==180
 supplements,stats=E['supplement_profile_fields'](wc,{},{},{},{},today,evidence)
 assert supplements[wurl]['fields']['weightKg']['source']=='retained WTA ranking feed'
 gzwrite(folder/'2026-12-08.json.gz',[{**row,'rankedAt':'2026-12-08T00:00:00Z','player':{**row['player'],'heightCm':181}}])
 evidence,stats=E['wta_physical_evidence'](wc,{},folder,today)
 assert stats['conflicts']==1 and 'heightCm' not in evidence[wurl]
 assert not E['wta_physical_evidence']({wurl:({**wp,'birthDate':'1990-01-01'},'women')},{},folder,today)[0]
actual_wta,wta_stats=E['wta_physical_evidence'](real_recovered,actual.get('players',{}),E['ROOT']/'data/wta-ranking-feeds',today)
assert wta_stats['profilesWithMeasurements']==len(actual_wta)
assert wta_stats['matchedProfiles']>0
print('TENNIS_WTA_PHYSICAL_EVIDENCE_AUDIT '+json.dumps(wta_stats,sort_keys=True),flush=True)

# Wikidata CC0 physical measurements: exact profile join, explicit units and conflicts.
WD=runpy.run_path(str(E['ROOT']/'scripts/refresh-wikidata-tennis-physical.py'))
wdurl='https://www.tennisexplorer.com/player/example-wd/'
wdp={'name':'Example Woman','birthDate':'1998-02-03','id':123}
wdjobs=[(wdurl,wdp,'women')]
query=WD['make_query'](wdjobs)
assert 'wdt:P597' in query and 'wikibase:timePrecision 11' in query and 'Example Woman' in query
def wdrow(kind,amount,unit,person='Q12345',pid='123'):
 return {k:{'value':v} for k,v in {'url':wdurl,'person':'http://www.wikidata.org/entity/'+person,'id':pid,'kind':kind,'amount':str(amount),'unit':'http://www.wikidata.org/entity/'+unit}.items()}
height=wdrow('heightCm',1.8,'Q11573')
weight=wdrow('weightKg',70,'Q11570')
parsed=WD['parse_results']([height,weight],wdjobs)
assert parsed[wdurl]['fields']=={'heightCm':180.0,'weightKg':70.0}
assert WD['parse_results']([wdrow('heightCm',180,'Q11570')],wdjobs)=={}
assert WD['parse_results']([wdrow('heightCm',1.8,'Q11573',pid='999')],wdjobs)=={}
assert WD['parse_results']([height,wdrow('heightCm',1.81,'Q11573')],wdjobs)=={}
assert WD['parse_results']([height,wdrow('heightCm',1.8,'Q11573',person='Q99999')],wdjobs)=={}
wc={wdurl:(wdp,'women')}
matched=E['wikidata_measurements'](wc,{'records':parsed})
assert matched[wdurl]['heightCm']['source']=='matched Wikidata CC0'
assert E['wikidata_measurements']({wdurl:({**wdp,'birthDate':'1999-02-03'},'women')},{'records':parsed})=={}
supp,stats=E['supplement_profile_fields'](wc,{},{},{},{},today,{},matched)
assert supp[wdurl]['fields']['weightKg']['value']==70
supp,stats=E['supplement_profile_fields'](wc,{},{},{},{},today,{wdurl:{'heightCm':{'value':181,'source':'verified WTA profile'}}},matched)
assert stats['conflicts']['heightCm']==1 and 'heightCm' not in supp[wdurl]['fields']
print('TENNIS_WIKIDATA_PHYSICAL_REGRESSION exact WTA ID, date, units, conflicting QIDs and source conflict passed',flush=True)

# Real source supports centimetres as well as metres; equivalent units agree.
cm=wdrow('heightCm',180,'Q174728')
assert WD['parse_results']([cm,weight],wdjobs)[wdurl]['fields']=={'heightCm':180.0,'weightKg':70.0}
assert WD['parse_results']([height,cm],wdjobs)[wdurl]['fields']=={'heightCm':180.0}
assert WD['parse_results']([height,wdrow('heightCm',181,'Q174728')],wdjobs)=={}
# Probe uses fetch only and must not save production data.
from unittest.mock import patch
live_job=WD['smoke'].__globals__
with patch.dict(live_job,{'fetch_bindings':lambda jobs:[{k:{'value':v} for k,v in {'url':jobs[0][0],'person':'http://www.wikidata.org/entity/Q13534','id':'H808','kind':'heightCm','amount':'188','unit':'http://www.wikidata.org/entity/Q174728'}.items()}]}):
 assert WD['smoke']()['status']=='matched'
print('Wikidata centimetre normalization and read-only probe regression passed',flush=True)

# Playing hand uses sports-specific P741 only; two-handed backhand is not left/right.
assert 'wdt:P741' in WD['make_query'](wdjobs) and 'wdt:P1532' in WD['make_query'](wdjobs)
assert 'wdt:P8618' in WD['make_query'](wdjobs)
extra={**height,'hand':{'value':'http://www.wikidata.org/entity/Q3039938'},'sportCountry':{'value':'FI'},'itfId':{'value':'example-woman/123456789/fin'}}
new=WD['parse_results']([extra,weight],wdjobs)
assert new[wdurl]['fields']=={'heightCm':180.0,'weightKg':70.0,'hand':'right','country':'FI'}
assert new[wdurl]['externalIds']['itf']=='example-woman/123456789/fin'
assert WD['parse_results']([extra,{**height,'hand':{'value':'http://www.wikidata.org/entity/Q789447'}}],wdjobs)[wdurl]['fields'].get('hand') is None
assert WD['parse_results']([extra,{**height,'sportCountry':{'value':'US'}}],wdjobs)[wdurl]['fields'].get('country') is None
assert WD['parse_results']([{**height,'hand':{'value':'http://www.wikidata.org/entity/Q14420068'}}],wdjobs)[wdurl]['fields'].get('hand') is None
matched=E['wikidata_measurements'](wc,{'records':new})
assert matched[wdurl]['hand']['value']=='right' and matched[wdurl]['country']['value']=='FI'
supp,stats=E['supplement_profile_fields'](wc,{},{},{},{},today,{},matched)
assert supp[wdurl]['fields']['hand']['source']=='matched Wikidata CC0'
assert supp[wdurl]['fields']['country']['value']=='FI'
print('TENNIS_WIKIDATA_EXTENDED_PROFILE_REGRESSION sports-specific hand, country, ITF ID and conflicting observations passed',flush=True)

# Native IDs are unique within a tour, even across separately retained batches.
wdurl2='https://www.tennisexplorer.com/player/example-wd-second/'
wdp2={'name':'Example Second','birthDate':'1997-04-05','id':123}
second={**height,'url':{'value':wdurl2},'person':{'value':'http://www.wikidata.org/entity/Q23456'}}
assert WD['parse_results']([height,second],wdjobs+[(wdurl2,wdp2,'women')])=={}
second_record=WD['parse_results']([second],[(wdurl2,wdp2,'women')])
assert E['wikidata_measurements']({**wc,wdurl2:(wdp2,'women')},{'records':{**parsed,**second_record}})=={}
# Removed roster URLs must not block active valid profiles.
assert E['wikidata_measurements'](wc,{'records':{**parsed,**second_record}})==E['wikidata_measurements'](wc,{'records':parsed})
mp={'name':'Example Man','birthDate':'1996-01-02'}
mp2={'name':'Example Second Man','birthDate':'1995-01-02'}
menjobs=[(wdurl,mp,'men'),(wdurl2,mp2,'men')]
m1={**height,'id':{'value':'AB12'}}
m2={**second,'id':{'value':'ab12'}}
assert WD['parse_results']([m1,m2],menjobs)=={}
assert WD['parse_results']([m1,{**m1,'id':{'value':'ab12'}}],menjobs)[wdurl]['providerId']=='AB12'
mr1=WD['parse_results']([m1],menjobs[:1])
mr2=WD['parse_results']([m2],menjobs[1:])
mr2[wdurl2]['providerId']='ab12' # legacy stored casing
assert E['wikidata_measurements']({wdurl:(mp,'men'),wdurl2:(mp2,'men')},{'records':{**mr1,**mr2}})=={}
# Same textual identifier in distinct tour namespaces is not a collision.
crosswomen={**wdp2,'id':1234}
cross1={**m1,'id':{'value':'1234'}}
cross2={**second,'id':{'value':'1234'}}
crossjobs=[(wdurl,mp,'men'),(wdurl2,crosswomen,'women')]
cross=WD['parse_results']([cross1,cross2],crossjobs)
assert len(cross)==2
assert len(E['wikidata_measurements']({wdurl:(mp,'men'),wdurl2:(crosswomen,'women')},{'records':cross}))==2
print('TENNIS_WIKIDATA_NATIVE_ID_REGRESSION duplicate IDs, cross-batch collisions, case normalization and independent tour namespaces passed',flush=True)

# V87: recovered identities can enter the bounded Wikidata queue without a guessed WTA ID.
queue_now=40*86400
qurl='https://www.tennisexplorer.com/player/example-queue/'
qplayer={'name':'Example Queue','rank':1000}
qidentity={'source':qurl,'provider':'TennisExplorer','tour':'men','name':'Example Queue','birthDate':'1999-01-02'}
qbase={qurl:(qplayer,None)}
assert WD['select_jobs'](qbase,{},queue_now,today)==[]
qresolved,_=E['recover_identities'](qbase,{qurl:qidentity},{})
assert WD['select_jobs'](qresolved,{},queue_now,today)[0][0]==qurl
assert WD['select_jobs']({qurl:(qresolved[qurl][0],'women')},{},queue_now,today)==[]
qcomplete='https://www.tennisexplorer.com/player/example-complete/'
qcompletep={'name':'Example Complete','birthDate':'1998-01-02','rank':1,'country':'US','hand':'right','heightCm':180,'weightKg':70}
qboth={**qresolved,qcomplete:(qcompletep,'men')}
assert [j[0] for j in WD['select_jobs'](qboth,{},queue_now,today)]==[qurl,qcomplete]
assert [j[0] for j in WD['select_jobs'](qboth,{'attempts':{qurl:1}},queue_now,today)]==[qcomplete,qurl]
assert [j[0] for j in WD['select_jobs'](qboth,{'attempts':{qurl:queue_now-3600}},queue_now,today)]==[qcomplete]
duplicate='https://www.tennisexplorer.com/player/example-queue-copy/'
assert WD['select_jobs']({**qresolved,duplicate:qresolved[qurl]}, {},queue_now,today)==[]
large={}
for tour in ('men','women'):
 for i in range(25):
  u=f'https://www.tennisexplorer.com/player/queue-{tour}-{i}/'
  large[u]=({'name':f'Queue {tour} {i}','birthDate':'1999-01-02','rank':i+1,'id':1000+i},tour)
qjobs=WD['select_jobs'](large,{},queue_now,today)
assert len(qjobs)==30 and sum(j[2]=='women' for j in qjobs)==15
print('TENNIS_WIKIDATA_QUEUE_REGRESSION verified recovered identities, gap priority, cooldown, fairness and batch limits passed',flush=True)

# V89: observed competition levels are explicit, identity-bound and overlapping.
assert E['competition_level']('ATP Challenger 125','men')=='challenger'
assert E['competition_level']('WTA 125','women')=='wta125'
assert E['competition_level']('ITF_W50','women')=='itfWomen'
assert E['competition_level']('ITF_M100','men')=='itfMen'
assert E['competition_level']('ITF','women')=='itfUnspecified'
assert E['competition_level']('WTA 125','men') is None
assert E['competition_level']('UTR Series','women')=='utr'
assert E['competition_level']('Example ATP city','men') is None
with tempfile.TemporaryDirectory() as temp:
 folder=pathlib.Path(temp);year=folder/'2026';year.mkdir()
 pid=hashlib.sha256(url.encode()).hexdigest()[:20]
 events={'a':{'level':'ATP Challenger 125'},'b':{'level':'ITF M15'},'c':{'level':'WTA 125'},'d':{'level':'UTR Series'},'e':{'title':'ATP 250'}}
 gzwrite(folder/'index.json.gz',{'players':{pid:{'url':url,'name':p['name']}},'events':events})
 row={'event':'a','discipline':'singles','gender':'men','finished':1,'last':'2026-10-01'}
 gzwrite(year/(pid[:2]+'.json.gz'),{pid:[row,row,{**row,'event':'b'},{**row,'event':'c'},{**row,'event':'d','finished':0},{**row,'event':'e'}]})
 memberships,audit=E['observed_levels']({url:(p,'men')},folder,today)
 assert memberships=={url:{'challenger','itfMen','detail_atp_challenger_125','detail_itf_m15'}}
 assert audit['eligibleRows']==5 and audit['unclassifiedRows']==2
 assert E['observed_levels']({url:({'name':'Wrong Person'},'men')},folder,today)[0]=={}
 coverage=E['profile_coverage']({url:(p,'men')},{url:(p,'men')},{},{},today,levels=memberships)
 assert coverage['total']['profiles']==1
 assert coverage['byCompetitionLevel']['challenger']['profiles']==1
 assert coverage['byCompetitionLevel']['itfMen']['profiles']==1
 assert coverage['byCompetitionLevel']['noConfirmedLevel']['profiles']==0
 assert E['profile_coverage']({url:(p,'men')},{url:(p,'men')},{},{},today,levels={})['byCompetitionLevel']['noConfirmedLevel']['profiles']==1
actual_levels,level_audit=E['observed_levels'](real_recovered,root/'careers',today)
assert set(actual_levels)<=set(real_recovered)
level_report=E['profile_coverage'](actual_roster,real_recovered,actual_supplements,combined_real,today,levels=actual_levels)
assert level_report['total']['profiles']==len(actual_roster)
assert level_report['byCompetitionLevel']['noConfirmedLevel']['profiles']==len(actual_roster)-len(actual_levels)
print('TENNIS_COMPETITION_LEVEL_AUDIT '+json.dumps({'audit':level_audit,'groups':level_report['byCompetitionLevel']},sort_keys=True),flush=True)

# V90: sublevels do not increase unique totals or count unspecified parent labels as detailed.
assert E['competition_labels']('ITF_W25','women')=={'itfWomen','detail_itf_w25'}
assert E['competition_labels']('Challenger 75','men')=={'challenger','detail_atp_challenger_75'}
assert E['competition_labels']('ATP Challenger','men')=={'challenger'}
assert E['competition_labels']('ITF M100','women')==set()
assert E['competition_labels']('ITF','men')=={'itfUnspecified'}
assert E['competition_labels']('WTA 125','women')=={'wta125'}
assert coverage['byCompetitionDetail']['detail_atp_challenger_125']['profiles']==1
assert coverage['byCompetitionDetail']['detail_itf_m15']['profiles']==1
assert coverage['byCompetitionDetail']['detail_itf_w25']['profiles']==0
assert coverage['byCompetitionDetail']['detail_itf_w25']['fields']['birthDate']['coveragePct'] is None
for parent,labels in E['DETAIL_LEVELS'].items():
 for label in labels:
  detail=level_report['byCompetitionDetail'][E['detail_key'](label)]
  assert detail['profiles']<=level_report['byCompetitionLevel'][parent]['profiles']
  for field in detail['fields'].values():
   assert field['available']+field['missing']==detail['profiles']
print('TENNIS_COMPETITION_DETAIL_AUDIT '+json.dumps(level_report['byCompetitionDetail'],sort_keys=True),flush=True)

# V91: prioritize physical gaps using existing verified evidence, without changing request caps.
gap_url='https://www.tennisexplorer.com/player/physical-gap-test/'
complete_url='https://www.tennisexplorer.com/player/physical-complete-test/'
p1={'name':'Physical Complete Test','birthDate':'1990-01-01','rank':1}
p2={'name':'Physical Gap Test','birthDate':'1991-02-02','rank':100,'country':'US','hand':'right'}
physical_candidates={complete_url:(p1,'men'),gap_url:(p2,'men')}
physical_complete={complete_url:{'source':complete_url,'name':p1['name'],'fields':{
 'heightCm':{'value':188,'source':'verified TennisExplorer profile'},
 'weightKg':{'value':82,'source':'verified TennisExplorer profile'}}}}
now=40*86400
assert WD['select_jobs'](physical_candidates,{},now,today)[0][0]==complete_url
assert WD['select_jobs'](physical_candidates,{},now,today,physical_complete)[0][0]==gap_url
wrong={complete_url:{**physical_complete[complete_url],'name':'Wrong Person'}}
assert WD['select_jobs'](physical_candidates,{},now,today,wrong)[0][0]==complete_url
assert WD['select_jobs'](physical_candidates,{'attempts':{gap_url:1}},now,today,physical_complete)[0][0]==complete_url
assert len(WD['select_jobs'](large,{},now,today,{}))==30
print('TENNIS_PHYSICAL_PRIORITY_REGRESSION passed',flush=True)

# V94: measured daily coverage history, UTC day deduplication and bounded retention.
history_report={'checkedAt':'2026-12-09T10:00:00+00:00','total':{'profiles':10,'allFiveAvailable':2,'fields':{k:{'available':5} for k in ('birthDate','heightCm','weightKg','hand','country')}}}
h=E['profile_coverage_history']([],history_report)
assert len(h)==1 and h[0]['day']=='2026-12-09' and h[0]['available']['heightCm']==5
later={**history_report,'checkedAt':'2026-12-09T12:00:00Z','total':{**history_report['total'],'profiles':12}}
h=E['profile_coverage_history'](h,later)
assert len(h)==1 and h[0]['profiles']==12
assert E['profile_coverage_history'](h,history_report)==h
older={**history_report,'checkedAt':'2025-12-08T12:00:00Z'}
assert E['profile_coverage_history'](E['profile_coverage_history']([],older),later)==h
bad={**h[0],'profiles':1}
assert E['profile_coverage_history']([bad],{})==[]
next_day={**later,'checkedAt':'2026-12-10T08:00:00+07:00'}
h=E['profile_coverage_history'](h,next_day)
assert [x['day'] for x in h]==['2026-12-09','2026-12-10']
assert E['profile_coverage_history'](h,{})==h
print('TENNIS_PROFILE_COVERAGE_HISTORY_REGRESSION passed',flush=True)

# V95: separate measured group denominators and preserve old dates without invented groups.
group_fixture={**history_report,'byTour':{'men':history_report['total']},'byCompetitionLevel':{'itfMen':{**history_report['total'],'profiles':20}},'byCompetitionDetail':{'detail_itf_m15':{**history_report['total'],'profiles':8}}}
group_hist=E['grouped_profile_history']({},group_fixture)
assert set(group_hist)=={'men','itfMen','detail_itf_m15'}
assert group_hist['men'][0]['profiles']==10
assert group_hist['itfMen'][0]['profiles']==20
assert group_hist['detail_itf_m15'][0]['profiles']==8
new_group={**group_fixture,'checkedAt':'2026-12-10T00:00:00Z','byTour':{'women':history_report['total']},'byCompetitionLevel':{},'byCompetitionDetail':{}}
group_hist=E['grouped_profile_history'](group_hist,new_group)
assert len(group_hist['men'])==1 and group_hist['men'][0]['day']=='2026-12-09'
assert group_hist['women'][0]['day']=='2026-12-10'
assert E['grouped_profile_history'](group_hist,{'checkedAt':'2027-12-11T00:00:00Z'})=={}
assert E['grouped_profile_history']({},history_report)=={}
print('TENNIS_PROFILE_GROUP_HISTORY_REGRESSION passed',flush=True)

# V96: per-source field counts partition eligible evidence and never double-count selections.
su='https://www.tennisexplorer.com/player/source-audit-test/'
sp={'name':'Source Audit Test','birthDate':'1999-01-02','country':'TH'}
sc={su:(sp,'women')}
sr={'source':su,'name':sp['name'],'provider':'TennisExplorer','tour':'women','birthDate':sp['birthDate'],'physical':{'heightCm':175,'weightKg':65,'country':'TH'}}
sw={su:{'heightCm':{'value':175,'source':'verified WTA profile'},'weightKg':{'value':67,'source':'verified WTA profile'}}}
out,sa=E['supplement_profile_fields'](sc,{su:sr},{su:sr},{},{},today,sw)
te=sa['bySource']['verified TennisExplorer profile'];w=sa['bySource']['verified WTA profile']
assert te['fields']['heightCm']['observed']==1 and te['fields']['heightCm']['selected']==1
assert w['fields']['heightCm']['corroborated']==1 and w['fields']['heightCm']['selected']==0
assert te['fields']['weightKg']['conflicted']==1 and w['fields']['weightKg']['conflicted']==1
assert te['fields']['country']['alreadyPresent']==1
assert te['observedProfiles']==1 and te['selectedProfiles']==1 and w['selectedProfiles']==0
assert 'weightKg' not in out[su]['fields']
for k in sa['fields']:
 assert sum(s['fields'][k]['selected'] for s in sa['bySource'].values())==sa['fields'][k]
 for s in sa['bySource'].values():
  r=s['fields'][k]
  assert r['observed']==sum(r[x] for x in ('selected','corroborated','conflicted','alreadyPresent'))
assert E['supplement_profile_fields']({}, {}, {}, {}, {}, today)[1]['bySource']=={}
print('TENNIS_PROFILE_SOURCE_AUDIT_REGRESSION passed',flush=True)

# V97: absence is not a contradiction, but invalid/ambiguous observed identities must not survive.
import copy
retained_record=WD['parse_results']([height,weight],wdjobs)
state={'records':copy.deepcopy(retained_record)}
audit=WD['reconcile_batch'](wc,state,wdjobs,[],123)
assert state['records']==retained_record and state['attempts'][wdurl]==123
assert audit['lastPreservedNoBinding']==1 and audit['lastRemovedUnverified']==0
state={'records':copy.deepcopy(retained_record)}
audit=WD['reconcile_batch'](wc,state,wdjobs,[height,wdrow('heightCm',1.81,'Q11573',person='Q99999')],124)
assert state['records']=={} and audit['lastRemovedUnverified']==1
state={'records':copy.deepcopy(retained_record)}
audit=WD['reconcile_batch'](wc,state,wdjobs,[{}],125)
assert state['records']=={} and audit['lastMalformedBindings']
state={'records':copy.deepcopy(retained_record)}
audit=WD['reconcile_batch']({wdurl:({**wdp,'birthDate':'1999-01-01'},'women')},state,wdjobs,[],126)
assert state['records']=={} and audit['lastPreservedNoBinding']==0
state={'records':copy.deepcopy(retained_record)}
audit=WD['reconcile_batch'](wc,state,wdjobs,[wdrow('heightCm',1.81,'Q11573')],127)
assert state['records'][wdurl]['fields']=={'heightCm':181.0}
assert audit['lastMatched']==1 and audit['lastPreservedNoBinding']==0
# A new provider-ID collision with a retained no-binding record must invalidate the retained record.
other_candidate={**wdp2,'id':123}
other_jobs=[(wdurl2,other_candidate,'women')]
state={'records':copy.deepcopy(retained_record)}
audit=WD['reconcile_batch']({wdurl:(wdp,'women'),wdurl2:(other_candidate,'women')},state,wdjobs+other_jobs,[second],128)
assert set(state['records'])=={wdurl,wdurl2} and audit['lastPreservedNoBinding']==0
assert audit['lastCollisionProfiles']==2 and audit['lastAcceptedFresh']==0
assert E['wikidata_measurements']({wdurl:(wdp,'women'),wdurl2:(other_candidate,'women')},state)=={}
print('TENNIS_WIKIDATA_RETENTION_GUARD_REGRESSION passed',flush=True)

# V99: WTA physical fields retain only verified, genuinely missing measurements.
wta_url='https://www.tennisexplorer.com/player/test-wta-retention/'
wta_player={'id':123,'name':'WTA Test','birthDate':'1998-01-02','explorerUrl':wta_url}
def wta_retention_record(person_fields):
 person={'@type':'Person','@id':'https://www.wtatennis.com/players/123/test','url':'https://www.wtatennis.com/players/123/test','name':wta_player['name'],'birthDate':wta_player['birthDate'],**person_fields}
 stats={'career':{'singles':{'rank':12,'highRankDate':'28 Oct 24'}}}
 html='<script type="application/ld+json">'+json.dumps(person)+'</script><div data-player-stats=\''+json.dumps(stats)+'\'></div>'
 r=M['parse'](html,123)
 r['explorerUrl']=wta_url
 return r
wta_prior=wta_retention_record({'height':'180 cm','weight':'70 kg'})
wta_blank=wta_retention_record({})
assert M['retain_physical'](wta_blank,wta_prior,wta_player)==2
assert wta_blank['physical']=={'heightCm':180,'weightKg':70} and '_absentPhysical' not in wta_blank
wta_partial=wta_retention_record({'height':'181 cm','weight':None})
assert M['retain_physical'](wta_partial,wta_prior,wta_player)==1
assert wta_partial['physical']=={'heightCm':181,'weightKg':70}
wta_bad=wta_retention_record({'height':'181 inches','weight':{'value':71,'unitCode':'LBR'}})
assert M['retain_physical'](wta_bad,wta_prior,wta_player)==0 and wta_bad['physical']=={}
for bad in ({**wta_prior,'birthDate':'1999-01-02'},{**wta_prior,'explorerUrl':'https://www.tennisexplorer.com/player/other/'},{**wta_prior,'source':'https://www.wtatennis.com/players/124/test/stats'},{**wta_prior,'name':'Different Person'}):
 r=wta_retention_record({})
 assert M['retain_physical'](r,bad,wta_player)==0 and r['physical']=={}
r=wta_retention_record({})
assert M['retain_physical'](r,wta_prior,{**wta_player,'birthDate':None})==0
print('TENNIS_WTA_PHYSICAL_RETENTION_REGRESSION passed',flush=True)

# V101: an explicit ITF/UTR physical-gap reservation uses an existing slot, not extra requests.
level_candidates={}
level_gaps={}
level_memberships={}
for i in range(18):
 u=f'https://www.tennisexplorer.com/player/level-priority-{i}/'
 level_candidates[u]=({'name':f'Level Priority {i}','rank':i+1},'men')
 level_gaps[u]=['country','birthDate','hand']
target='https://www.tennisexplorer.com/player/level-priority-17/'
level_gaps[target]=['heightCm','weightKg']
level_memberships[target]={'itfMen','detail_itf_m15','utr'}
level_verified={u:{} for u in level_candidates}
baseline=E['select_jobs'](level_candidates,level_verified,{},{},10**9,gaps=level_gaps)
assert target not in [j[0] for j in baseline]
prioritized=E['select_jobs'](level_candidates,level_verified,{},{},10**9,gaps=level_gaps,levels=level_memberships)
assert prioritized[0][0]==target
assert len(prioritized)==8 and len({j[0] for j in prioritized})==8
assert target not in [j[0] for j in E['select_jobs'](level_candidates,level_verified,{target:10**9-100},{},10**9,gaps=level_gaps,levels=level_memberships)]
assert E['select_jobs'](level_candidates,level_verified,{},{},10**9,gaps=level_gaps,levels={target:{'challenger'}})==baseline
assert E['select_jobs'](level_candidates,level_verified,{},{},10**9,gaps=level_gaps,levels=level_memberships,limit=4)==E['select_jobs'](level_candidates,level_verified,{},{},10**9,gaps=level_gaps,limit=4)
print('TENNIS_ITF_UTR_PRIORITY_REGRESSION passed',flush=True)

# V102: explicit country evidence from an identity-bound doubles player index.
with tempfile.TemporaryDirectory() as temp:
 folder=pathlib.Path(temp);index=folder/'index.json.gz'
 du='https://www.tennisexplorer.com/player/doubles-country-test/'
 dp={'name':'Doubles Country Test','birthDate':'1998-01-02'}
 dc={du:(dp,'women')}
 did=hashlib.sha256(du.encode()).hexdigest()[:20]
 dr={'id':did,'url':du,'name':dp['name'],'gender':'women','birthDate':dp['birthDate'],'countryCode':'TH'}
 gzwrite(index,{'players':{did:dr}})
 evidence=E['doubles_country_evidence'](dc,index,today)
 assert evidence[du]['country']['value']=='TH'
 supplement,stats=E['supplement_profile_fields'](dc,{},{},{},{},today,doubles=evidence)
 assert supplement[du]['fields']['country']['source']=='retained doubles player index'
 assert stats['bySource']['retained doubles player index']['fields']['country']['selected']==1
 assert 'country' not in E['missing_profile_fields'](dc,supplement,{},{},today)[du]
 conflict={du:{'country':{'value':'FI','source':'matched Wikidata CC0'}}}
 supplement,stats=E['supplement_profile_fields'](dc,{},{},{},{},today,wikidata=conflict,doubles=evidence)
 assert not supplement and stats['conflicts']['country']==1
 for bad in ({**dr,'id':'wrong'},{**dr,'name':'Other Person'},{**dr,'birthDate':'1999-01-02'},{**dr,'gender':'men'},{**dr,'countryCode':'Thailand'},{**dr,'countryCode':None,'country':'Thailand'}):
  gzwrite(index,{'players':{did:bad}})
  assert not E['doubles_country_evidence'](dc,index,today)
 assert not E['doubles_country_evidence'](dc,folder/'missing.gz',today)
actual_doubles_country=E['doubles_country_evidence'](real_recovered,root/'doubles-data/index.json.gz',today)
actual_with_doubles,doubles_stats=E['supplement_profile_fields'](real_recovered,actual.get('explorerIdentities',{}),actual.get('explorerPlayers',{}),legacy_profiles,profile_catalog,today,doubles=actual_doubles_country)
print('TENNIS_DOUBLES_COUNTRY_AUDIT '+json.dumps({'eligibleProfiles':len(actual_doubles_country),'source':doubles_stats['bySource'].get('retained doubles player index',{})},sort_keys=True),flush=True)

# V103: distinguish equivalent country-code aliases from real conflicts.
alias_url='https://www.tennisexplorer.com/player/alias-country-test/'
alias_p={'name':'Alias Country Test','birthDate':'1998-01-02'}
alias_candidates={alias_url:(alias_p,'women')}
alias_catalog={alias_url:{'name':alias_p['name'],'gender':'women','birthDate':alias_p['birthDate'],'country':'USA'}}
alias_doubles={alias_url:{'country':{'value':'US','source':'retained doubles player index'}}}
alias_result,alias_stats=E['supplement_profile_fields'](alias_candidates,{},{},{},alias_catalog,today,doubles=alias_doubles)
assert alias_result[alias_url]['fields']['country']['value']=='USA'
assert alias_stats['countryAliasMatches']==1 and alias_stats['conflicts']['country']==0
assert alias_stats['bySource']['retained doubles player index']['fields']['country']['corroborated']==1
existing={alias_url:({**alias_p,'country':'US'},'women')}
alias_result,alias_stats=E['supplement_profile_fields'](existing,{},{},{},alias_catalog,today,doubles=alias_doubles)
assert not alias_result and alias_stats['countryAliasMatches']==1 and alias_stats['conflicts']['country']==0
assert alias_stats['bySource']['retained profile catalog']['fields']['country']['alreadyPresent']==1
wrong={alias_url:{'country':{'value':'FI','source':'retained doubles player index'}}}
alias_result,alias_stats=E['supplement_profile_fields'](alias_candidates,{},{},{},alias_catalog,today,doubles=wrong)
assert not alias_result and alias_stats['countryAliasMatches']==0 and alias_stats['conflicts']['country']==1
assert E['country_comparison_key']('ZZZ',{})=='ZZZ'
assert E['country_comparison_key']('USA',{'usa':'bad'})=='USA'
print('TENNIS_COUNTRY_ALIAS_REGRESSION passed',flush=True)
print('TENNIS_COUNTRY_ALIAS_AUDIT '+json.dumps({'equivalentAliasProfiles':doubles_stats['countryAliasMatches'],'countryConflicts':doubles_stats['conflicts']['country'],'source':doubles_stats['bySource'].get('retained doubles player index',{})},sort_keys=True),flush=True)

# V104: independently recover WTA IDs from retained official doubles archive.
with tempfile.TemporaryDirectory() as temp:
 folder=pathlib.Path(temp)
 au='https://www.tennisexplorer.com/player/archive-id-test/'
 ap={'name':'Archive ID Test','birthDate':'1998-01-02'}
 ac={au:(ap,'women')}
 day='2026-12-09'
 ar={'name':ap['name'],'birthDate':ap['birthDate'],'officialId':123,'rank':99,'provider':'WTA Official','source':'https://www.wtatennis.com/rankings/doubles','publicationSource':'https://api.wtatennis.com/tennis/players/ranked?pageSize=100&type=rankDoubles&metric=DOUBLES&sort=asc','date':day}
 gzwrite(folder/(day+'.json.gz'),{'date':day,'players':{au:ar}})
 recovered,audit=E['recover_wta_archive_ids'](ac,folder,today)
 assert recovered[au][0]['id']==123 and audit['addedIds']==1 and 'id' not in ap
 assert WD['select_jobs'](recovered,{},40*86400,today)[0][0]==au
 assert E['recover_wta_archive_ids']({au:({**ap,'birthDate':'1999-01-02'},'women')},folder,today)[1]['addedIds']==0
 assert E['recover_wta_archive_ids']({au:({**ap,'id':456},'women')},folder,today)[1]['ambiguousProfiles']==1
 other='https://www.tennisexplorer.com/player/archive-id-other/'
 assert E['recover_wta_archive_ids']({**ac,other:({'name':'Other','id':123},'women')},folder,today)[1]['addedIds']==0
 day2='2026-12-08'
 gzwrite(folder/(day2+'.json.gz'),{'date':day2,'players':{au:{**ar,'date':day2,'officialId':456}}})
 assert E['recover_wta_archive_ids'](ac,folder,today)[1]['ambiguousProfiles']==1
actual_ids,actual_id_audit=E['recover_wta_archive_ids'](real_recovered,root/'doubles-data/official-rankings',today)
assert len(actual_ids)==len(real_recovered)
print('TENNIS_WTA_ARCHIVE_ID_AUDIT '+json.dumps(actual_id_audit,sort_keys=True),flush=True)

# V105: reviewed ATP IDs use exact URL and full identity, not news articles or roster numeric IDs.
with tempfile.TemporaryDirectory() as temp:
 folder=pathlib.Path(temp);af=folder/'atp.json'
 au='https://www.tennisexplorer.com/player/atp-id-test/'
 ap={'name':'ATP ID Test','birthDate':'1998-01-02','id':345}
 ac={au:(ap,'men')}
 ar={'explorerUrl':au,'name':ap['name'],'birthDate':ap['birthDate'],'source':'https://www.atptour.com/en/players/atp-id-test/a123/overview','basis':'explicit ATP career high and first attainment','reviewedAt':'2026-12-09','date':'2024-01-01','discipline':'singles','rank':15}
 af.write_text(json.dumps([ar]))
 got,audit=E['recover_atp_reviewed_ids'](ac,af,today)
 assert got[au][0]['atpId']=='A123' and got[au][0]['id']==345 and audit['addedIds']==1
 assert E['recover_atp_reviewed_ids']({au:({**ap,'atpId':'B123'},'men')},af,today)[1]['ambiguousProfiles']==1
 assert E['recover_atp_reviewed_ids']({**ac,'https://www.tennisexplorer.com/player/other-atp/':({'name':'Other ATP','atpId':'A123'},'men')},af,today)[1]['addedIds']==0
 af.write_text(json.dumps([ar,{**ar,'source':'https://www.atptour.com/en/players/atp-id-test/b123/overview'}]))
 assert E['recover_atp_reviewed_ids'](ac,af,today)[1]['ambiguousProfiles']==1
 af.write_text(json.dumps([{**ar,'source':'https://www.atptour.com/en/news/atp-id-test'}]))
 assert E['recover_atp_reviewed_ids'](ac,af,today)[1]['addedIds']==0
 af.write_text(json.dumps([{**ar,'birthDate':'1999-01-02'}]))
 assert E['recover_atp_reviewed_ids'](ac,af,today)[1]['addedIds']==0
actual_atp_ids,atp_id_audit=E['recover_atp_reviewed_ids'](real_recovered,pathlib.Path(__file__).resolve().parents[1]/'data/atp-career-high-evidence.json',today)
print('TENNIS_ATP_REVIEWED_ID_AUDIT '+json.dumps(atp_id_audit,sort_keys=True),flush=True)

# V106: WTA queue combines roster snapshots without duplicate or conflicting identity jobs.
def qp(i,**kw):
 return {'id':i,'name':f'Queue Player {i}','explorerUrl':f'https://www.tennisexplorer.com/player/queue-{i}/','birthDate':'1998-01-02','rank':i,**kw}
queue_now='2026-12-10T02:50:00+00:00'
queue_players=[qp(i) for i in range(1,32)]
queue_old={'players':{'women:1':{'checkedAt':queue_now},'women:2':{'physical':{'heightCm':180,'weightKg':70}}},'attempts':{'3':'2026-12-09T00:00:00Z'}}
queue_jobs,queue_audit=M['select_profile_jobs'](queue_players+[qp(4),qp(5,name='Wrong Person'),qp(6,explorerUrl=qp(7)['explorerUrl'])],queue_old,queue_now)
assert len(queue_jobs)==24 and len({p['id'] for p in queue_jobs})==24
assert not {1,5,6,7}&{p['id'] for p in queue_jobs}
assert queue_audit['ambiguousIds']==3
assert queue_jobs[0]['id']==4
q,qa=M['select_profile_jobs']([qp(1,birthDate=None),qp(1),qp(2),qp(3)],{'players':{},'attempts':{'1':'2026-12-08','2':'2026-12-09'}},queue_now,limit=3)
assert [p['id'] for p in q]==[3,1,2] and q[1]['birthDate']=='1998-01-02'
assert M['select_profile_jobs']([qp(1),qp(1,birthDate='1999-01-02')],{},queue_now)[0]==[]
print('TENNIS_WTA_PROFILE_QUEUE_REGRESSION passed',flush=True)

# V107: profiles without career-high ranks can still provide explicit physical evidence.
person={'@type':'Person','@id':'https://www.wtatennis.com/players/123/test','url':'https://www.wtatennis.com/players/123/test','name':'WTA Test','birthDate':'1998-01-02','height':'180 cm'}
physical_only_html='<script type="application/ld+json">'+json.dumps(person)+'</script>'
r=M['parse'](physical_only_html,123,allow_physical_only=True)
assert r['records']=={} and r['physical']=={'heightCm':180}
for bad in (physical_only_html.replace('www.wtatennis.com','other.example'),physical_only_html+physical_only_html,physical_only_html.replace('180 cm','180 inches')):
 try:M['parse'](bad,123,allow_physical_only=True);raise AssertionError('Invalid physical-only response accepted')
 except ValueError:pass
try:M['parse'](physical_only_html,123);raise AssertionError('Strict rank parsing accepted rankless profile')
except ValueError:pass
r['explorerUrl']=wta_url
assert M['retain_missing_ranks'](r,wta_prior,wta_player)==1 and r['records']['singles']['rank']==12
r=M['parse'](physical_only_html,123,allow_physical_only=True);r['explorerUrl']=wta_url
assert M['retain_missing_ranks'](r,{**wta_prior,'birthDate':'1999-01-02'},wta_player)==0
assert r['records']=={}
print('TENNIS_WTA_PHYSICAL_ONLY_REGRESSION passed',flush=True)

# V108: ATP physical evidence uses a separately recovered native ID and exact full identity.
with tempfile.TemporaryDirectory() as temp:
 af=pathlib.Path(temp)/'physical.json';u='https://www.tennisexplorer.com/player/atp-physical-test/'
 p1={'name':'ATP Physical Test','birthDate':'1998-01-02','atpId':'A123'}
 c1={u:(p1,'men')}
 ar={'explorerUrl':u,'name':p1['name'],'birthDate':p1['birthDate'],'atpId':'A123','source':'https://www.atptour.com/en/players/test/a123/overview','reviewedAt':'2026-12-10','basis':'explicit ATP personal details, retained page excerpt','fields':{'heightCm':180,'weightKg':70,'hand':'right','country':'US'}}
 af.write_text(json.dumps([ar]))
 evidence,audit=E['atp_physical_evidence'](c1,af,dt.date(2026,12,10))
 assert audit['fields']==4 and evidence[u]['heightCm']['value']==180
 sup,stats=E['supplement_profile_fields'](c1,{},{},{},{},dt.date(2026,12,10),atp_physical=evidence)
 assert sup[u]['fields']['hand']['source']=='reviewed ATP profile'
 for p2 in ({**p1,'atpId':'B123'},{**p1,'birthDate':'1999-01-02'},{**p1,'name':'Wrong Player'}):
  assert E['atp_physical_evidence']({u:(p2,'men')},af,dt.date(2026,12,10))[0]=={}
 af.write_text(json.dumps([ar,{**ar,'fields':{'heightCm':181}}]))
 evidence,audit=E['atp_physical_evidence'](c1,af,dt.date(2026,12,10))
 assert 'heightCm' not in evidence[u] and audit['conflictingFields']==1
real_atp_ids,_=E['recover_atp_reviewed_ids'](real_recovered,pathlib.Path(__file__).resolve().parents[1]/'data/atp-career-high-evidence.json',dt.date(2026,12,10))
real_atp_physical,real_atp_audit=E['atp_physical_evidence'](real_atp_ids,pathlib.Path(__file__).resolve().parents[1]/'data/atp-physical-evidence.json',dt.date(2026,12,10))
print('TENNIS_ATP_PHYSICAL_EVIDENCE_AUDIT '+json.dumps(real_atp_audit,sort_keys=True),flush=True)

# V109: conservative ATP parser and bounded network refresh (offline fixtures).
from unittest.mock import patch,MagicMock
atp_u='https://www.tennisexplorer.com/player/atp-online-test/'
atp_p={'name':'ATP Online Test','birthDate':'1998-01-02','atpId':'A123'}
atp_url='https://www.atptour.com/en/players/test/a123/overview'
atp_html=b'<html><head><title>ATP Online Test | Overview | ATP Tour | Tennis</title></head><body><section><h3>Personal details</h3><ul><li>Age 28 (1998/01/02)</li><li>Height 6ft (180cm)</li><li>Weight 154 lbs (70kg)</li><li>Country United States</li><li>Birthplace City</li><li>Plays Right-Handed, Two-Handed Backhand</li></ul></section></body></html>'
atp_today=dt.date(2026,12,10)
parsed=E['parse_atp_physical_overview'](atp_html,atp_p,atp_u,atp_url,atp_today,{'unitedstates':'US'})
assert parsed['fields']=={'heightCm':180,'weightKg':70,'hand':'right','country':'US'}
for body,url in ((atp_html.replace(b'1998/01/02',b'1999/01/02'),atp_url),(atp_html,atp_url.replace('a123','b123')),(atp_html.replace(b'ATP Online Test',b'Other Player'),atp_url),(atp_html.replace(b'Personal details',b'Latest news'),atp_url)):
 try:E['parse_atp_physical_overview'](body,atp_p,atp_u,url,atp_today,{})
 except ValueError:pass
 else:raise AssertionError('Unverified ATP data accepted')
state={};epoch=1796868000
response=MagicMock();response.__enter__.return_value=response;response.geturl.return_value=atp_url;response.read.return_value=atp_html
with patch('urllib.request.urlopen',return_value=response) as mock:
 E['refresh_atp_online']({atp_u:(atp_p,'men')},state,epoch,atp_today)
 assert mock.call_count==1 and state['lastAccepted']==1
 E['refresh_atp_online']({atp_u:(atp_p,'men')},state,epoch+3600,atp_today)
 assert mock.call_count==1
online,_=E['atp_physical_evidence']({atp_u:(atp_p,'men')},None,atp_today,list(state['records'].values()),'verified ATP online profile')
assert online[atp_u]['heightCm']['source']=='verified ATP online profile'
with patch('urllib.request.urlopen',side_effect=urllib.error.HTTPError(atp_url,429,'Rate limited',{'Retry-After':'3600'},None)) as mock:
 E['refresh_atp_online']({atp_u:(atp_p,'men')},state,epoch+31*86400,atp_today)
 assert mock.call_count==1 and state['lastStatus']=='http_backoff' and atp_u in state['records']
print('TENNIS_ATP_ONLINE_REGRESSION passed',flush=True)

# V110: probe must not write production files; malformed visible fields are not retained.
probe_url='https://www.atptour.com/en/players/taylor-harry-fritz/fb98/overview'
probe_html=atp_html.replace(b'ATP Online Test',b'Taylor Fritz').replace(b'1998/01/02',b'1997/10/28')
response.geturl.return_value=probe_url;response.read.return_value=probe_html
with patch('urllib.request.urlopen',return_value=response) as mock,patch.dict(E['probe_atp_online'].__globals__,{'save':lambda *args: (_ for _ in ()).throw(AssertionError('Probe wrote production data'))}):
 report=E['probe_atp_online']()
 assert mock.call_count==1 and report['status']=='matched' and 'heightCm' in report['fields']
with patch('urllib.request.urlopen',side_effect=urllib.error.HTTPError(probe_url,403,'Blocked',{},None)) as mock:
 assert E['probe_atp_online']()['status']=='http_error' and mock.call_count==1
response.geturl.return_value=atp_url
response.read.return_value=atp_html.replace(b'Height 6ft (180cm)',b'Height unknown').replace(b'<li>Weight 154 lbs (70kg)</li>',b'')
with patch('urllib.request.urlopen',return_value=response):
 E['refresh_atp_online']({atp_u:(atp_p,'men')},state,epoch+63*86400,atp_today)
 assert state['records'][atp_u]['fields']['weightKg']==70
 assert 'heightCm' not in state['records'][atp_u]['fields']
 assert state['records'][atp_u]['source']==atp_url
print('TENNIS_ATP_PROBE_AND_OMISSION_REGRESSION passed',flush=True)

# V111: identity-only ATP evidence must not require or invent rank data.
with tempfile.TemporaryDirectory() as temp:
 af=pathlib.Path(temp)/'identity.json';u='https://www.tennisexplorer.com/player/identity-catalog-test/'
 p={'name':'Identity Catalog Test','birthDate':'1998-01-02','id':456}
 row={'explorerUrl':u,'name':p['name'],'birthDate':p['birthDate'],'atpId':'AB12','source':'https://www.atptour.com/en/players/test/ab12/overview','reviewedAt':'2026-12-10','basis':'reviewed ATP profile identity'}
 af.write_text(json.dumps([row]))
 got,audit=E['recover_atp_catalog_ids']({u:(p,'men')},af,dt.date(2026,12,10))
 assert got[u][0]['atpId']=='AB12' and got[u][0]['id']==456 and 'rank' not in got[u][0] and audit['addedIds']==1
 assert 'atpId' not in p
 for bad in ({**row,'birthDate':'1999-01-02'},{**row,'source':'https://other.example/en/players/test/ab12/overview'},{**row,'source':'https://www.atptour.com/en/players/test/zz99/overview'},{**row,'reviewedAt':'2026-12-11'}):
  af.write_text(json.dumps([bad]))
  assert E['recover_atp_catalog_ids']({u:(p,'men')},af,dt.date(2026,12,10))[1]['addedIds']==0
 af.write_text(json.dumps([row]))
 assert E['recover_atp_catalog_ids']({u:(p,'women')},af,dt.date(2026,12,10))[1]['addedIds']==0
 assert E['recover_atp_catalog_ids']({u:(p,'men'),'https://www.tennisexplorer.com/player/other/':({'atpId':'ab12'},'men')},af,dt.date(2026,12,10))[1]['ambiguousProfiles']==1
 assert E['recover_atp_catalog_ids']({u:({**p,'atpId':'ZZ99'},'men')},af,dt.date(2026,12,10))[1]['ambiguousProfiles']==1
print('TENNIS_ATP_IDENTITY_CATALOG_REGRESSION passed',flush=True)
actual_catalog_ids,actual_catalog_audit=E['recover_atp_catalog_ids'](actual_atp_ids,E['ROOT']/'data/atp-identity-catalog.json',dt.date(2026,12,10))
assert len(actual_catalog_ids)==len(actual_atp_ids)
print('TENNIS_ATP_IDENTITY_CATALOG_AUDIT '+json.dumps(actual_catalog_audit,sort_keys=True),flush=True)

# V112: cross-catalog disagreements and cross-player collisions must block identity use.
with tempfile.TemporaryDirectory() as temp:
 folder=pathlib.Path(temp);career_file=folder/'career.json';catalog_file=folder/'catalog.json'
 a='https://www.tennisexplorer.com/player/cross-atp-a/'
 b='https://www.tennisexplorer.com/player/cross-atp-b/'
 pa={'name':'Cross ATP Alpha','birthDate':'1998-01-02'}
 pb={'name':'Cross ATP Beta','birthDate':'1999-01-02'}
 ca={a:(pa,'men'),b:(pb,'men')}
 def ci(u,p,pid):
  return {'explorerUrl':u,'name':p['name'],'birthDate':p['birthDate'],'atpId':pid,'source':'https://www.atptour.com/en/players/test/'+pid.lower()+'/overview','reviewedAt':'2026-12-10','basis':'reviewed ATP profile identity'}
 def cr(u,p,pid):
  return {**ci(u,p,pid),'basis':'explicit ATP career high and first attainment','discipline':'singles','rank':20,'date':'2025-01-01'}
 career_file.write_text(json.dumps([cr(a,pa,'AB12')]))
 catalog_file.write_text(json.dumps([ci(a,pa,'AB12'),ci(b,pb,'CD34')]))
 got,audit=E['reconcile_atp_ids'](ca,career_file,catalog_file,dt.date(2026,12,10))
 assert audit['addedIds']==2 and audit['ambiguousProfiles']==0 and got[a][0]['atpId']=='AB12'
 catalog_file.write_text(json.dumps([ci(a,pa,'CD34'),ci(b,pb,'AB12')]))
 got,audit=E['reconcile_atp_ids'](ca,career_file,catalog_file,dt.date(2026,12,10))
 assert audit['addedIds']==0 and audit['ambiguousProfiles']==2
 assert all(p.get('atpIdentityConflict') and not p.get('atpId') for p,t in got.values())
 assert WD['select_jobs'](got,{},40*86400,dt.date(2026,12,10))==[]
 with patch('urllib.request.urlopen',side_effect=AssertionError('Disputed ATP identity requested')):
  E['refresh_atp_online'](got,{},40*86400,dt.date(2026,12,10))
 catalog_file.write_text(json.dumps([ci(a,pa,'CD34')]))
 got,audit=E['reconcile_atp_ids']({a:({**pa,'atpId':'AB12'},'men')},career_file,catalog_file,dt.date(2026,12,10))
 assert got[a][0]['atpId']=='AB12' and got[a][0]['atpIdentityConflict']
real_reconciled,real_atp_reconciliation=E['reconcile_atp_ids'](real_recovered,E['ROOT']/'data/atp-career-high-evidence.json',E['ROOT']/'data/atp-identity-catalog.json',dt.date(2026,12,10))
print('TENNIS_ATP_IDENTITY_RECONCILIATION_AUDIT '+json.dumps(real_atp_reconciliation,sort_keys=True),flush=True)

# V113: a cross-batch conflict cannot be resolved just by deleting the retained claimant.
cross_candidates={wdurl:(mp,'men'),wdurl2:(mp2,'men')}
cross_state={'records':copy.deepcopy(mr1)}
cross_audit=WD['reconcile_batch'](cross_candidates,cross_state,menjobs[1:],[m2],200)
assert set(cross_state['records'])=={wdurl,wdurl2}
assert cross_audit['lastCollisionProfiles']==2 and cross_audit['lastAcceptedFresh']==0
assert E['wikidata_measurements'](cross_candidates,cross_state)=={}
# Repeated no-binding response must not release a disputed identity.
cross_audit=WD['reconcile_batch'](cross_candidates,cross_state,menjobs[:1],[],201)
assert E['wikidata_measurements'](cross_candidates,cross_state)=={}
# A genuinely new independent provider ID resolves the previous collision.
fixed={**m2,'id':{'value':'CD34'}}
cross_audit=WD['reconcile_batch'](cross_candidates,cross_state,menjobs[1:],[fixed],202)
assert cross_audit['lastCollisionProfiles']==0
assert len(E['wikidata_measurements'](cross_candidates,cross_state))==2
print('TENNIS_WIKIDATA_COLLISION_QUARANTINE_REGRESSION passed',flush=True)

# V115: a conflicting WTA archive identity is not eligible for official supplements.
with tempfile.TemporaryDirectory() as temp:
 folder=pathlib.Path(temp)
 wa='https://www.tennisexplorer.com/player/wta-guard-a/'
 wb='https://www.tennisexplorer.com/player/wta-guard-b/'
 pa={'name':'WTA Guard Alpha','birthDate':'1998-01-02','id':123}
 pb={'name':'WTA Guard Beta','birthDate':'1999-01-02','id':123}
 day='2026-12-09'
 row={'name':pa['name'],'birthDate':pa['birthDate'],'officialId':123,'rank':99,'provider':'WTA Official','source':'https://www.wtatennis.com/rankings/doubles','publicationSource':'https://api.wtatennis.com/tennis/players/ranked?pageSize=100&type=rankDoubles&metric=DOUBLES&sort=asc','date':day}
 gzwrite(folder/(day+'.json.gz'),{'date':day,'players':{wa:row}})
 guarded,guard_audit=E['recover_wta_archive_ids']({wa:(pa,'women'),wb:(pb,'women')},folder,today)
 assert guard_audit['ambiguousProfiles']==2 and all(p.get('wtaIdentityConflict') for p,t in guarded.values())
 assert guarded[wa][0]['id']==123 and guarded[wb][0]['id']==123
 assert WD['select_jobs'](guarded,{},40*86400,today)==[]
 assert E['add_wta_doubles_archive'](guarded,{},folder,today)['matchedProfiles']==0
 single,ga=E['recover_wta_archive_ids']({wa:({**pa,'id':456},'women')},folder,today)
 assert ga['ambiguousProfiles']==1 and single[wa][0]['wtaIdentityConflict']
 assert WD['select_jobs'](single,{},40*86400,today)==[]
 clear,ga=E['recover_wta_archive_ids']({wa:(pa,'women')},folder,today)
 assert ga['ambiguousProfiles']==0 and not clear[wa][0].get('wtaIdentityConflict')
 assert WD['select_jobs'](clear,{},40*86400,today)[0][0]==wa
print('TENNIS_WTA_IDENTITY_QUARANTINE_REGRESSION passed',flush=True)

# V116: archive-backed WTA identities enter the official refresh queue without extra requests.
wqa='https://www.tennisexplorer.com/player/wta-queue-archive/'
wqb='https://www.tennisexplorer.com/player/wta-queue-blocked/'
wqc='https://www.tennisexplorer.com/player/wta-queue-current/'
wqroster={wqa:({'name':'Archive Queue','birthDate':'1998-02-01','id':400001},'women'),wqb:({'name':'Blocked Queue','birthDate':'1997-02-01','id':400002,'wtaIdentityConflict':True},'women'),wqc:({'name':'Current Queue','birthDate':'1999-02-01','id':400003},'women')}
wqexplorer={'roster':lambda:wqroster,'recover_identities':lambda c,i,r:(c,{}),'recover_wta_archive_ids':lambda c,f,t:(c,{'addedIds':1,'ambiguousProfiles':1}),'valid_date':E['valid_date']}
wqplayers=[{'id':400002,'name':'Blocked Queue','explorerUrl':wqb,'birthDate':'1997-02-01'},{'id':400003,'name':'Current Queue','explorerUrl':wqc,'birthDate':'1999-02-01'}]
wqcombined,wqaudit=M['archive_queue_candidates'](wqplayers,{},today,wqexplorer)
assert {p['id'] for p in wqcombined}=={400001,400003}
assert wqaudit=={'archiveRecoveredIds':1,'archiveAmbiguousProfiles':1,'additionalCandidates':1,'blockedUrls':1}
wqjobs,wqstats=M['select_profile_jobs'](wqcombined,{},'2026-12-10T05:00:00Z')
assert len(wqjobs)==2 and wqstats['selected']==2
# The actual retained archive supplies additional candidates using the same bounded queue.
real_queue,real_queue_audit=M['archive_queue_candidates']([],actual,today,E)
assert real_queue_audit['archiveRecoveredIds']>=0
assert len(M['select_profile_jobs'](real_queue,{},'2026-12-10T05:00:00Z')[0])<=24
print('TENNIS_WTA_ARCHIVE_QUEUE_AUDIT '+json.dumps(real_queue_audit,sort_keys=True),flush=True)

# V117: planned queue and actual request outcomes must reconcile.
qa=M['queue_outcome_audit']({'selected':24,'eligible':100},12,[{'id':1},{'id':2}],10,3,4,'2026-12-10T05:00:00Z')
assert qa['attempted']==14 and qa['accepted']==12 and qa['failed']==2 and qa['deferred']==10
assert qa['acceptancePct']==85.71 and qa['physicalOnlyResponses']==3 and qa['rankFieldsCarriedForward']==4
assert M['queue_outcome_audit']({'selected':2},0,[],2,0,0,'2026-12-10')['acceptancePct'] is None
try:M['queue_outcome_audit']({'selected':2},1,[],0,0,0,'2026-12-10')
except ValueError:pass
else:raise AssertionError('Inconsistent WTA queue audit accepted')
print('TENNIS_WTA_QUEUE_OUTCOME_REGRESSION passed',flush=True)

# V118: reviewed and online ATP evidence must independently participate in conflicts.
au118='https://www.tennisexplorer.com/player/atp-evidence-v118/'
p118={'name':'ATP Evidence Test','birthDate':'1998-01-02','atpId':'AB12'}
c118={au118:(p118,'men')}
review118={au118:{'heightCm':{'value':180,'source':'reviewed ATP profile'}}}
online118={au118:{'heightCm':{'value':181,'source':'verified ATP online profile'},'weightKg':{'value':70,'source':'verified ATP online profile'}}}
s118,a118=E['supplement_profile_fields'](c118,{},{},{},{},today,atp_physical=(review118,online118))
assert 'heightCm' not in s118[au118]['fields'] and s118[au118]['fields']['weightKg']['value']==70
assert a118['conflicts']['heightCm']==1
assert all(a118['bySource'][k]['fields']['heightCm']['conflicted']==1 for k in ('reviewed ATP profile','verified ATP online profile'))
online118[au118]['heightCm']['value']=180
s118,a118=E['supplement_profile_fields'](c118,{},{},{},{},today,atp_physical=(review118,online118))
assert s118[au118]['fields']['heightCm']['source']=='reviewed ATP profile'
assert a118['bySource']['verified ATP online profile']['fields']['heightCm']['corroborated']==1
assert a118['conflicts']['heightCm']==0
assert E['supplement_profile_fields'](c118,{},{},{},{},today,atp_physical=review118)[0][au118]['fields']['heightCm']['value']==180
print('TENNIS_ATP_PROVENANCE_CONFLICT_REGRESSION passed',flush=True)

# V119: explicit profile country labels, including aliases, never event locations.
country_fixture_url='https://www.tennisexplorer.com/player/country-recovery-test/'
country_fixture_player={'name':'Country Recovery Test','explorerUrl':country_fixture_url,'birthDate':'1998-01-02'}
country_fixture_html='<table class="plDetail"><tr><td><h3>Country Recovery Test</h3>Age: 28 (2. 1. 1998) Current/Highest rank - singles: - / 194. Sex: man</td></tr></table>'
country_sample=country_fixture_html.replace('Age:','Country: Finland Age:')
country_record=E['parse'](country_sample,country_fixture_player,'men',country_fixture_url,allow_empty=True)
assert country_record['physical']['country']=='FI'
assert E['parse'](country_sample.replace('Finland','USA'),country_fixture_player,'men',country_fixture_url)['physical']['country']=='US'
assert E['parse'](country_sample.replace('Finland','Unknown place'),country_fixture_player,'men',country_fixture_url)['physical'].get('country') is None
assert E['parse'](country_sample.replace('Finland','Finland Country: Sweden'),country_fixture_player,'men',country_fixture_url)['physical'].get('country') is None
for label in ('Country: - ',''):
 fresh=E['parse'](country_fixture_html.replace('Age:',label+'Age:'),country_fixture_player,'men',country_fixture_url,allow_empty=True)
 assert E['retain_partial_physical'](fresh,country_record,None,country_fixture_player,'men',country_fixture_url)==1 and fresh['physical']['country']=='FI'
fresh=E['parse'](country_sample.replace('Finland','Unknown place'),country_fixture_player,'men',country_fixture_url,allow_empty=True)
assert E['retain_partial_physical'](fresh,country_record,None,country_fixture_player,'men',country_fixture_url)==0 and 'country' not in fresh['physical']
fresh=E['parse'](country_sample.replace('Finland','Sweden'),country_fixture_player,'men',country_fixture_url,allow_empty=True)
assert E['retain_partial_physical'](fresh,country_record,None,country_fixture_player,'men',country_fixture_url)==0 and fresh['physical']['country']=='SE'
supp,stats=E['supplement_profile_fields']({country_fixture_url:(country_fixture_player,'men')},{country_fixture_url:country_record},{},{},{},today)
assert supp[country_fixture_url]['fields']['country']=={'value':'FI','source':'verified TennisExplorer profile'}
print('TENNIS_EXPLORER_COUNTRY_RECOVERY_REGRESSION passed',flush=True)

# V120: one valid label alongside an invalid duplicate is still ambiguous.
assert E['profile_fields']('Height / Weight: 180 cm / 70 kg Height / Weight: unknown Plays: right Plays: unknown')=={}
assert E['profile_fields']('Height / Weight: 180 cm / 70 kg Plays: right')=={'heightCm':180,'weightKg':70.0,'hand':'right'}
for bad in (country_fixture_html.replace('Sex: man','Sex: man Sex: woman'),country_fixture_html.replace('Sex: man','Sex: man Sex: unknown'),country_fixture_html.replace('Age: 28','Age: unknown Age: 28'),country_fixture_html.replace('1998','2099'),country_fixture_html.replace('1998','1899')):
 try:E['parse'](bad,{'name':country_fixture_player['name'],'explorerUrl':country_fixture_url},None,country_fixture_url,allow_empty=True)
 except ValueError:pass
 else:raise AssertionError('Ambiguous or invalid profile identity accepted')
print('TENNIS_EXPLORER_LABEL_UNIQUENESS_REGRESSION passed',flush=True)

# V121: identity-only responses are useful biography successes, not rank successes.
eo=E['explorer_queue_outcomes'](8,['a','b','c','d'],['a','b','c'],2,True)
assert eo=={'attempted':4,'identityAccepted':3,'rankAccepted':2,'identityOnly':1,'identityFailed':1,'deferred':4,'sourcePausedAfter':True,'identityAcceptancePct':75.0}
assert E['explorer_queue_outcomes'](0,[],[],0,True)['identityAcceptancePct'] is None
assert E['explorer_queue_outcomes'](8,['a'],[],0,False)['deferred']==7
for args in ((1,['a','b'],[],0,False),(1,['a'],['b'],0,False),(1,['a'],['a'],2,False)):
 try:E['explorer_queue_outcomes'](*args)
 except ValueError:pass
 else:raise AssertionError('Invalid explorer queue outcome accepted')
print('TENNIS_EXPLORER_QUEUE_OUTCOME_REGRESSION passed',flush=True)

# V122: queue and coverage must agree when valid raw observations conflict.
v122_url='https://www.tennisexplorer.com/player/coverage-conflict-test/'
v122_player={'name':'Coverage Conflict Test','birthDate':'1998-01-02'}
v122_candidates={v122_url:(v122_player,'men')}
v122_identity={v122_url:{'name':v122_player['name'],'birthDate':v122_player['birthDate'],'tour':'men','source':v122_url,'provider':'TennisExplorer','physical':{'heightCm':180,'weightKg':70}}}
v122_wd={v122_url:{'heightCm':{'value':181,'source':'matched Wikidata CC0'}}}
v122_supp,v122_audit=E['supplement_profile_fields'](v122_candidates,v122_identity,{},{},{},today,wikidata=v122_wd)
assert v122_audit['conflicts']['heightCm']==1
assert 'heightCm' not in v122_supp[v122_url]['fields']
assert 'heightCm' not in E['missing_profile_fields'](v122_candidates,v122_supp,v122_identity,{},today)[v122_url]
v122_gaps=E['missing_profile_fields'](v122_candidates,v122_supp,v122_identity,{},today,validated_supplements=True)
assert 'heightCm' in v122_gaps[v122_url] and 'weightKg' not in v122_gaps[v122_url]
v122_report=E['profile_coverage'](v122_candidates,v122_candidates,v122_supp,{},today)
assert v122_report['total']['fields']['heightCm']['missing']==1 and v122_report['total']['fields']['weightKg']['available']==1
# Original roster values remain visible even if a supplemental source disagrees.
v122_original={v122_url:({**v122_player,'heightCm':179},'men')}
assert 'heightCm' not in E['missing_profile_fields'](v122_original,v122_supp,v122_identity,{},today,validated_supplements=True)[v122_url]
print('TENNIS_PROFILE_COVERAGE_CONFLICT_CONSISTENCY_REGRESSION passed',flush=True)

# V123: field recovery is measured independently for overlapping event groups.
v123_before={'a':['heightCm','country'],'b':['weightKg'],'c':['hand'],'d':['birthDate']}
v123_after={'a':['country'],'b':['weightKg','heightCm'],'c':[],'e':['hand']}
v123_levels={'a':{'itfWomen','detail_itf_w25','utr'},'b':{'itfMen'},'c':{'utr'},'e':{'itfWomen'}}
v123=E['grouped_gap_changes'](v123_before,v123_after,v123_levels)
assert v123['itfWomen']['comparedProfiles']==1 and v123['itfWomen']['addedProfiles']==1
assert v123['itfWomen']['fields']['heightCm']['newlyAvailable']==1
assert v123['detail_itf_w25']['fields']['heightCm']['newlyAvailable']==1
assert v123['itfMen']['fields']['heightCm']['newlyMissing']==1
assert v123['utr']['comparedProfiles']==2 and v123['utr']['profilesImproved']==2
assert v123['noConfirmedLevel']['removedProfiles']==1
assert 'grandSlam' not in v123
print('TENNIS_PROFILE_LEVEL_RECOVERY_REGRESSION passed',flush=True)

# V124: allocate the existing reserved slot by measured physical-field gap rate.
v124_candidates={f'https://www.tennisexplorer.com/player/v124-{i}/':({'name':f'V124 {i}','rank':i+1},'men') for i in range(20)}
v124_urls=list(v124_candidates)
v124_verified={u:{} for u in v124_urls}
v124_gaps={u:['birthDate','country','hand'] for u in v124_urls}
v124_gaps[v124_urls[18]]=['heightCm']
v124_gaps[v124_urls[19]]=['heightCm','weightKg']
v124_levels={v124_urls[0]:{'itfWomen'},v124_urls[18]:{'itfWomen'},v124_urls[19]:{'utr'}}
v124_stats=E['level_physical_gaps'](v124_candidates,v124_gaps,v124_levels)
assert v124_stats['itfWomen']=={'profiles':2,'missingPhysicalFields':1,'physicalCoveragePct':75.0}
assert v124_stats['utr']['physicalCoveragePct']==0.0
assert v124_stats['itfMen']['physicalCoveragePct'] is None
# Isolate the physical-gap fixture from unrelated biography gaps.
v124_gaps[v124_urls[0]]=[]
v124_jobs=E['select_jobs'](v124_candidates,v124_verified,{},{},10**9,gaps=v124_gaps,levels=v124_levels)
assert v124_jobs[0][0]==v124_urls[19] and len(v124_jobs)==8 and len({j[0] for j in v124_jobs})==8
v124_cooling=E['select_jobs'](v124_candidates,v124_verified,{v124_urls[19]:10**9-100},{},10**9,gaps=v124_gaps,levels=v124_levels)
assert v124_cooling[0][0]==v124_urls[18] and v124_urls[19] not in {j[0] for j in v124_cooling}
print('TENNIS_LOW_COVERAGE_PRIORITY_REGRESSION passed',flush=True)

# V125: count five-field coverage by explicit overlapping detailed levels.
v125_c={'a':({},'women'),'b':({},'women'),'c':({},'women')}
v125_g={'a':['heightCm','country'],'b':[]}
v125_l={'a':{'itfWomen','detail_itf_w15','utr'},'b':{'itfWomen','detail_itf_w15'},'c':{'itfWomen','detail_itf_w25'}}
v125_r=E['level_queue_coverage'](v125_c,v125_g,v125_l,[('a',{},'women')])
assert v125_r['itfWomen']['profiles']==3 and v125_r['itfWomen']['measuredProfiles']==2
assert v125_r['itfWomen']['allFieldCoveragePct']==80.0 and v125_r['itfWomen']['selected']==1
assert v125_r['detail_itf_w15']['coveragePct']['heightCm']==50.0
assert v125_r['detail_itf_w25']['coveragePct']['heightCm'] is None
assert v125_r['detail_itf_w25']['allFieldCoveragePct'] is None
assert v125_r['utr']['selected']==1 and v125_r['utr']['allFieldCoveragePct']==60.0
assert 'atpTour' not in v125_r
print('TENNIS_LEVEL_QUEUE_COVERAGE_REGRESSION passed',flush=True)

# V126: all five fields determine priority; fair rounds rotate independently of roster growth.
v126_c={u:({'name':f'Priority {i}','rank':i+1},'women' if i==18 else 'men') for i,u in enumerate(v124_urls)}
v126_g={u:[] for u in v124_urls}
v126_g[v124_urls[18]]=['birthDate','country','hand']
v126_g[v124_urls[19]]=['heightCm','weightKg']
v126_l={v124_urls[18]:{'itfWomen'},v124_urls[19]:{'itfMen'},v124_urls[0]:{'utr'}}
assert E['level_priority_order'](v126_c,v126_g,v126_l,0)==('itfWomen','itfMen','utr')
assert [E['level_priority_order'](v126_c,v126_g,v126_l,n)[0] for n in (2,5,8)]==['itfWomen','itfMen','utr']
v126_jobs=E['select_jobs'](v126_c,v124_verified,{},{},10**9,gaps=v126_g,levels=v126_l,level_cycle=0)
assert v126_jobs[0][0]==v124_urls[18] and len(v126_jobs)==8 and len({j[0] for j in v126_jobs})==8
assert E['select_jobs'](v126_c,v124_verified,{},{},10**9,gaps=v126_g,levels=v126_l,level_cycle=5)[0][0]==v124_urls[19]
v126_cooling=E['select_jobs'](v126_c,v124_verified,{v124_urls[18]:10**9-100},{},10**9,gaps=v126_g,levels=v126_l,level_cycle=0)
assert v126_cooling[0][0]==v124_urls[19] and v124_urls[18] not in {j[0] for j in v126_cooling}
assert E['level_priority_order'](v126_c,{},v126_l,0)==('itfWomen','itfMen','utr')
print('TENNIS_FIVE_FIELD_PRIORITY_REGRESSION passed',flush=True)

# V130: CI-executed tournament metadata retention and V128 coverage regression.
v130_module=runpy.run_path(str(pathlib.Path(__file__).with_name('build-careers.py')))
v130_url='https://www.tennisexplorer.com/retention-test/2026/atp-men/'
v130_key=v130_module['ident'](v130_url)
v130_old={'url':v130_url,'metadataSource':v130_url,'surface':'HARD','country':'TH','venue':'O','prize':15000,'currency':'USD'}
v130_current={v130_url:{'url':v130_url,'surface':'CLAY','level':'ITF M15'}}
v130_audit=v130_module['retain_event_metadata'](v130_current,{v130_key:v130_old})
assert v130_audit['events']==1 and v130_audit['fields']=={'surface':0,'country':1,'venue':1,'prize':1,'currency':1}
assert v130_current[v130_url]['surface']=='CLAY' and v130_current[v130_url]['currency']=='USD'
assert v130_current[v130_url]['retainedMetadataFields']['prize']==v130_url
for fresh in ({'url':v130_url,'prize':16000},{'url':v130_url,'currency':'EUR'},{'url':v130_url,'prize':'unknown'}):
 v130_module['retain_event_metadata']({v130_url:fresh},{v130_key:v130_old})
 assert not ('prize' in fresh.get('retainedMetadataFields',{}) or 'currency' in fresh.get('retainedMetadataFields',{}))
for old in ({**v130_old,'url':v130_url.replace('2026','2025')},{**v130_old,'metadataSource':'https://example.com/calendar'}):
 assert v130_module['retain_event_metadata']({v130_url:{'url':v130_url}},{v130_key:old})['events']==0
assert v130_module['retain_event_metadata']({v130_url:{'url':v130_url}},{v130_key:v130_current[v130_url]})['fields']['prize']==1
v130_unknown={v130_url:{'url':v130_url,'surface':'MIXED','prize':10000}}
v130_report=v130_module['event_metadata_coverage'](v130_unknown)
assert v130_report['total']['available']['surface']==0 and v130_report['total']['available']['prizeWithCurrency']==0
v130_index=json.loads(gzip.decompress((root/'careers/index.json.gz').read_bytes()))
v130_actual={e['url']:e for key,e in v130_index['events'].items() if isinstance(e,dict) and isinstance(e.get('url'),str) and key==v130_module['ident'](e['url'])}
v130_real=v130_module['event_metadata_coverage'](v130_actual)
print('TENNIS_EVENT_METADATA_COVERAGE_AUDIT '+json.dumps(v130_real['total'],sort_keys=True),flush=True)
print('TENNIS_EVENT_METADATA_RETENTION_REGRESSION passed',flush=True)

# V131: normalize explicit event-country labels, with exact source identity.
v131_codes=json.loads((pathlib.Path(__file__).parent/'data/country-codes.json').read_text())
v131_u='https://www.tennisexplorer.com/country-test/2026/atp-men/'
def v131_event(**kw):return {'url':v131_u,'metadataSource':v131_u,'level':'ITF M15',**kw}
for host,code in [('Thailand','TH'),('USA','US'),('Côte d’Ivoire','CI')]:
 v131_e=v131_event(hostName=host)
 assert v130_module['recover_event_country']({v131_u:v131_e},v131_codes)['recovered']==1,(host,v131_e)
 assert v131_e['country']==code and v131_e['recoveredMetadataFields']['country']['source']==v131_u
for extra in ({'hostName':'Thailand','country':'JP'},{'hostName':'Bangkok'},{'hostName':'Thailand','metadataSource':'https://example.com/calendar'},{'title':'Thailand ITF'},{'hostName':'Thailand / Japan'}):
 v131_e=v131_event(**extra) if 'metadataSource' not in extra else {**v131_event(),**extra}
 assert v130_module['recover_event_country']({v131_u:v131_e},v131_codes)['recovered']==0
v131_events={u:dict(e) for u,e in v130_actual.items()}
v131_report=v130_module['recover_event_country'](v131_events,v131_codes)
v131_after=v130_module['event_metadata_coverage'](v131_events)
assert v131_after['total']['available']['country']-v130_real['total']['available']['country']==v131_report['recovered']
print('TENNIS_EVENT_COUNTRY_RECOVERY_AUDIT '+json.dumps(v131_report,sort_keys=True),flush=True)
print('TENNIS_EVENT_COUNTRY_RECOVERY_REGRESSION passed',flush=True)

# V132: historical explicit country strings may already carry the needed information.
for raw,host,expected in [('THAILAND','Thailand','TH'),('USA','United States','US'),('GBR','Great Britain','GB'),('Côte d’Ivoire','CI','CI')]:
 v132_e=v131_event(country=raw,hostName=host)
 assert v130_module['normalize_event_country']({v131_u:v132_e},v131_codes)['normalized']==1,(raw,v132_e)
 assert v132_e['country']==expected and v132_e['recoveredMetadataFields']['country']['original']==raw
for raw,host in [('Thailand','Japan'),('Bangkok','Thailand'),('TH','Japan'),('Thailand / Japan','Thailand')]:
 v132_e=v131_event(country=raw,hostName=host)
 assert v130_module['normalize_event_country']({v131_u:v132_e},v131_codes)['normalized']==0
 assert v132_e['country']==raw
v132_events={u:dict(e) for u,e in v130_actual.items()}
v132_normalization=v130_module['normalize_event_country'](v132_events,v131_codes)
v132_recovery=v130_module['recover_event_country'](v132_events,v131_codes)
v132_report=v130_module['event_metadata_coverage'](v132_events)
print('TENNIS_EVENT_COUNTRY_NORMALIZATION_AUDIT '+json.dumps({'normalization':v132_normalization,'recovery':v132_recovery,'coverage':v132_report['total']},sort_keys=True),flush=True)
print('TENNIS_EVENT_COUNTRY_NORMALIZATION_REGRESSION passed',flush=True)

# V133: exact event calendar dates, never dates inferred from match activity.
v133_u='https://www.tennisexplorer.com/calendar-test/2026/wta-women/'
v133_row={'url':v133_u,'status':'calendar','dateBasis':'calendar','startDate':'2026-10-26','endDate':'2026-11-01','endDateBasis':'official_calendar','metadataSource':'https://api.wtatennis.com/tennis/tournaments?from=2026-11-01'}
v133_e={'url':v133_u}
v133_r=v130_module['recover_calendar_dates']({v133_u:v133_e},[v133_row])
assert v133_r['fields']=={'startDate':1,'endDate':1}
assert v133_e['endDate']=='2026-11-01' and v133_e['endDateBasis']=='official_calendar'
for row in ({**v133_row,'endDateBasis':'observed_matches'},{**v133_row,'metadataSource':'https://example.com/calendar'}):
 e={'url':v133_u}
 assert v130_module['recover_calendar_dates']({v133_u:e},[row])['fields']['endDate']==0
 assert 'endDate' not in e
for rows in ([v133_row,{**v133_row,'endDate':'2026-11-02'}],[{**v133_row,'origin':'entry_snapshot'}],[{**v133_row,'startDate':'2025-10-26'}]):
 e={'url':v133_u}
 assert v130_module['recover_calendar_dates']({v133_u:e},rows)['recoveredEvents']==0
e={'url':v133_u,'startDate':'2026-10-25'}
assert v130_module['recover_calendar_dates']({v133_u:e},[v133_row])['conflictingEvents']==1
assert 'endDate' not in e
v133_calendar=json.loads((pathlib.Path(__file__).resolve().parents[1]/'dist/daily/tournaments.json').read_text())['events']
v133_events={u:dict(e) for u,e in v130_actual.items()}
v133_audit=v130_module['recover_calendar_dates'](v133_events,v133_calendar)
print('TENNIS_EVENT_CALENDAR_RECOVERY_AUDIT '+json.dumps(v133_audit,sort_keys=True),flush=True)
print('TENNIS_EVENT_CALENDAR_RECOVERY_REGRESSION passed',flush=True)

# V134: explicitly delimited host country suffix, not a location guess.
for raw,expected in [('CA, UNITED STATES','US'),('Doha, Qatar','QA'),('London, GBR','GB')]:
 e=v131_event(country=raw)
 report=v130_module['recover_country_from_host_suffix']({v131_u:e},v131_codes)
 assert report['recovered']==1 and e['country']==expected,(raw,e,report)
for raw in ('Bangkok','London, GB','Japan, Thailand','London, unknown','France / Germany'):
 e=v131_event(country=raw)
 assert v130_module['recover_country_from_host_suffix']({v131_u:e},v131_codes)['recovered']==0
 assert e['country']==raw
e=v131_event(country='CA, UNITED STATES',hostName='Japan')
assert v130_module['recover_country_from_host_suffix']({v131_u:e},v131_codes)['conflicting']==1
e=v131_event(host='Doha, Qatar',country='Unverified')
assert v130_module['recover_country_from_host_suffix']({v131_u:e},v131_codes)['recovered']==0
e=v131_event(host='Doha, Qatar')
assert v130_module['recover_country_from_host_suffix']({v131_u:e},v131_codes)['recovered']==1 and e['country']=='QA'
v134_events={u:dict(e) for u,e in v132_events.items()}
v134_audit=v130_module['recover_country_from_host_suffix'](v134_events,v131_codes)
v134_after=v130_module['event_metadata_coverage'](v134_events)
assert v134_after['total']['available']['country']-v132_report['total']['available']['country']==v134_audit['recovered']
print('TENNIS_EVENT_COUNTRY_SUFFIX_AUDIT '+json.dumps({'recovery':v134_audit,'coverage':v134_after['total']},sort_keys=True),flush=True)
print('TENNIS_EVENT_COUNTRY_SUFFIX_REGRESSION passed',flush=True)

# V135: observed match activity must never be represented as calendar dates.
v135_u='https://www.tennisexplorer.com/activity-test/2026/wta-women/'
v135_e={v135_u:{'url':v135_u}}
v135_id=v130_module['ident'](v135_u)
v135_refs={'a':{v135_id+':singles:women':[['m1','2026-10-01'],['m2','2026-10-03'],['m3','2026-10-05'],['m4','2026-10-06'],['m5','2027-01-01'],{'id':'native','eventDate':'2026-10-01'}]},'b':{v135_id+':singles:women':[['m1','2026-10-01'],['m4','2026-10-07']]}}
v135_played={'m1':(v135_u,'2026-10-01'),'m2':(v135_u,'2026-10-03'),'m4':(v135_u,'2026-10-06'),'m5':(v135_u,'2027-01-01')}
v135_r=v130_module['attach_observed_event_dates'](v135_e,[v135_refs],v135_played,today)
assert v135_r['eventsWithActivity']==1 and v135_r['uniqueMatchReferences']==2 and v135_r['conflictingReferences']==1
assert v135_e[v135_u]['observedFirstMatchDate']=='2026-10-01' and v135_e[v135_u]['observedLastMatchDate']=='2026-10-03'
assert 'startDate' not in v135_e[v135_u] and 'endDate' not in v135_e[v135_u]
assert v130_module['event_metadata_coverage'](v135_e)['total']['available']['endDate']==0
print('TENNIS_EVENT_OBSERVED_ACTIVITY_REGRESSION passed',flush=True)

# V138: prioritize exact daily participants with missing confirmed career highs.
import tempfile
v138_u='https://www.tennisexplorer.com/player/daily-test/'
v138_v='https://www.tennisexplorer.com/player/daily-verified/'
v138_c={v138_u:({'name':'Daily Test'},'women'),v138_v:({'name':'Daily Verified'},'women')}
v138_verified={u:{} for u in v138_c}
v138_doc={'date':'2026-12-10','players':{'a':{'url':v138_u,'name':'Daily Test'},'b':{'url':v138_v,'name':'Daily Verified'}},'events':{'e':{'gender':'women'}},'matches':[['te-1','12:00','e','a','b','scheduled',None,'',[],None,'singles']]}
v138_data={'players':{'women:123':{'provider':'WTA','source':'https://www.wtatennis.com/players/123/daily-verified/stats','explorerUrl':v138_v,'name':'Daily Verified','records':{'singles':{'rank':12}}}}}
with tempfile.TemporaryDirectory() as tmp:
 folder=pathlib.Path(tmp)
 (folder/'2026-12-10.json.gz').write_bytes(gzip.compress(json.dumps(v138_doc).encode()))
 v138_g,v138_stats=E['daily_rank_gaps'](v138_c,v138_verified,v138_data,folder,dt.date(2026,12,10))
 assert set(v138_g)=={v138_u} and v138_stats['missingRankSlots']==1
 assert v138_stats['daysRead']==1 and v138_stats['matches']==1
 assert v138_g[v138_u]['completableTodaySides']==1 and v138_stats['completableTodaySides']==1
 assert v138_stats['bySide']=={'A':{'expectedSlots':1,'confirmedSlots':0,'unlinkedSlots':0,'missingRankSlots':1,'confirmedPct':0.0},'B':{'expectedSlots':1,'confirmedSlots':1,'unlinkedSlots':0,'missingRankSlots':0,'confirmedPct':100.0}}
 v138_doc['players']['a']['name']='Wrong Player'
 (folder/'2026-12-10.json.gz').write_bytes(gzip.compress(json.dumps(v138_doc).encode()))
 assert not E['daily_rank_gaps'](v138_c,v138_verified,v138_data,folder,dt.date(2026,12,10))[0]
v138_candidates={**v126_c,**v138_c};v138_ranks={**v124_verified,**v138_verified}
v138_jobs=E['select_jobs'](v138_candidates,v138_ranks,{},{},10**9,daily_gaps=v138_g)
assert v138_jobs[0][0]==v138_u and len(v138_jobs)==8
assert v138_u not in {u for u,_,_ in E['select_jobs'](v138_candidates,v138_ranks,{v138_u:10**9-100},{},10**9,daily_gaps=v138_g)}
v138_actual=E['roster']()
v138_retained=json.loads((root/'career-high.json').read_text())
v138_known={u:E['validated_record'](v138_retained.get('explorerPlayers',{}).get(u),p,t,u) for u,(p,t) in v138_actual.items()}
_,v138_live_audit=E['daily_rank_gaps'](v138_actual,v138_known,v138_retained,root/'daily/dates',dt.date(2026,12,10))
print('TENNIS_DAILY_CAREER_HIGH_PRIORITY_AUDIT '+json.dumps(v138_live_audit,sort_keys=True),flush=True)
print('TENNIS_DAILY_CAREER_HIGH_PRIORITY_REGRESSION passed',flush=True)

# V139: distinguish requested discipline recovery from any returned rank.
v139_g={v138_u:{'kinds':{'singles','doubles'}},v138_v:{'kinds':{'singles'}}}
v139_records={v138_u:{'source':v138_u,'provider':'TennisExplorer','tour':'women','name':'Daily Test','records':{'doubles':{'rank':77}}},v138_v:{'source':v138_v,'provider':'TennisExplorer','tour':'women','name':'Daily Verified','records':{'doubles':{'rank':8}}}}
v139_out=E['daily_priority_outcome'](v139_g,[v138_u,v138_v,v138_u],v139_records,v138_c)
assert v139_out=={'attemptedProfiles':2,'requestedRankFields':3,'resolvedRankFields':1,'fullyResolvedProfiles':0,'partiallyResolvedProfiles':1,'unresolvedProfiles':1,'resolutionPct':33.33}
assert E['daily_priority_outcome'](v139_g,[],v139_records,v138_c)['resolutionPct'] is None
assert v138_live_audit['expectedSlots']==sum(v138_live_audit[k] for k in ('confirmedSlots','missingRankSlots','unlinkedSlots'))
for field in ('expectedSlots','confirmedSlots','missingRankSlots','unlinkedSlots'):
 assert v138_live_audit[field]==sum(s[field] for s in v138_live_audit['bySide'].values())
print('TENNIS_DAILY_CAREER_HIGH_COVERAGE_AUDIT '+json.dumps(v138_live_audit,sort_keys=True),flush=True)
print('TENNIS_DAILY_CAREER_HIGH_OUTCOME_REGRESSION passed',flush=True)

# V140: malformed retained sides and duplicate player slots must not crash or inflate coverage.
v140_member={'url':v138_v,'name':'Daily Verified'}
v140_doc={'date':'2026-12-10','players':{'a':None,'b':v140_member,'team':{'members':[v140_member,v140_member]},'oversize':{'members':[v140_member,v140_member,v140_member]}},'events':{'e':None},'matches':[
 ['te-v140-1','12:00','e','a','b','scheduled',None,'',[],None,'singles'],
 ['te-v140-2','12:00',[],{},'b','scheduled',None,'',[],None,'singles'],
 ['te-v140-3','12:00','e','b','b','scheduled',None,'',[],None,'singles'],
 ['te-v140-4','12:00','e','team','oversize','scheduled',None,'',[],None,'doubles']]}
with tempfile.TemporaryDirectory() as tmp:
 folder=pathlib.Path(tmp)
 (folder/'2026-12-10.json.gz').write_bytes(gzip.compress(json.dumps(v140_doc).encode()))
 v140_g,v140_stats=E['daily_rank_gaps'](v138_c,v138_verified,v138_data,folder,dt.date(2026,12,10))
 assert not v140_g
 assert v140_stats['matches']==4 and v140_stats['expectedSlots']==10
 assert v140_stats['confirmedSlots']==2 and v140_stats['unlinkedSlots']==8
 assert v140_stats['missingRankSlots']==0 and v140_stats['confirmedPct']==20.0
 assert v140_stats['bySide']['A']=={'expectedSlots':5,'confirmedSlots':0,'unlinkedSlots':5,'missingRankSlots':0,'confirmedPct':0.0}
 assert v140_stats['bySide']['B']=={'expectedSlots':5,'confirmedSlots':2,'unlinkedSlots':3,'missingRankSlots':0,'confirmedPct':40.0}
print('TENNIS_DAILY_CAREER_HIGH_INPUT_GUARD_REGRESSION passed',flush=True)

# Existing verified players must receive periodic rechecks even with many never-attempted profiles.
recheck_now=10**9
recheck_urls=['https://www.tennisexplorer.com/player/recheck-'+str(i)+'/' for i in range(20)]
recheck_candidates={u:({'name':'Player '+str(i),'rank':i+1},'men' if i%2 else 'women') for i,u in enumerate(recheck_urls)}
recheck_ranks={u:{} for u in recheck_urls}
recheck_ranks[recheck_urls[-1]]={'singles':{'rank':12},'doubles':{'rank':55}}
recheck_attempts={recheck_urls[-1]:recheck_now-8*86400}
recheck_jobs=E['select_jobs'](recheck_candidates,recheck_ranks,recheck_attempts,{},recheck_now)
assert len(recheck_jobs)==8 and recheck_urls[-1] in {u for u,_,_ in recheck_jobs}
assert recheck_urls[-1] not in {u for u,_,_ in E['select_jobs'](recheck_candidates,recheck_ranks,{recheck_urls[-1]:recheck_now-6*86400},{},recheck_now)}
# Do not overwrite the best historical rank with a worse number or falsify its observation date.
recheck_url='https://www.tennisexplorer.com/player/recheck-verified/'
recheck_player={'name':'Verified Player','birthDate':'1998-01-02','explorerUrl':recheck_url}
prior={'provider':'TennisExplorer','source':recheck_url,'tour':'men','name':recheck_player['name'],'birthDate':recheck_player['birthDate'],'checkedAt':'2026-12-01T00:00:00Z','records':{'singles':{'rank':194,'date':None},'doubles':{'rank':1,'date':None}}}
new={**prior,'checkedAt':'2026-12-10T00:00:00Z','records':{'singles':{'rank':200,'date':None}}}
merged=E['merge_verified_rank_observations'](new,prior,recheck_player,'men',recheck_url)
assert merged['singles']['rank']==194 and merged['doubles']['rank']==1
assert merged['singles']['checkedAt']==merged['doubles']['checkedAt']=='2026-12-01T00:00:00Z'
new['records']['singles']['rank']=180
assert E['merge_verified_rank_observations'](new,prior,recheck_player,'men',recheck_url)['singles']['rank']==180
print('PASS periodic verified rank rechecks and per-field historical retention')

# Periodic audit distinguishes genuinely refreshed observations from preserved evidence.
audit_start='2026-12-10T00:00:00+00:00'
audit_old={'a':{'singles':{'rank':12},'doubles':{'rank':30}},'b':{'singles':{'rank':50}},'c':{'singles':{'rank':99}}}
audit_new={'a':{'singles':{'rank':9,'checkedAt':audit_start},'doubles':{'rank':30,'checkedAt':'2026-12-01'}},'b':{'singles':{'rank':50,'checkedAt':audit_start},'doubles':{'rank':80,'checkedAt':audit_start}}}
audit_fresh={'a':{'singles':{'rank':9},'doubles':{'rank':35}},'b':{'singles':{'rank':50},'doubles':{'rank':80}}}
audit=E['rank_recheck_audit'](audit_old,audit_new,['a','b','c'],['a','a','b','other'],audit_fresh,audit_start)
assert audit=={'selectedProfiles':3,'attemptedProfiles':2,'deferredProfiles':1,'freshRankFields':3,'improvedRankFields':1,'unchangedRankFields':1,'newRankFields':1,'retainedRankFields':1,'sourceWorseFields':1,'missingRankFields':0}
print('PASS periodic career-high audit: fresh versus retained rank evidence, distinct disciplines and deferred jobs')

# Twice-daily collection concentrates existing requests on upcoming missing ranks.
q152_now=10**9
q152_urls=['https://www.tennisexplorer.com/player/priority-152-'+str(i)+'/' for i in range(20)]
q152_candidates={u:({'name':'Player '+str(i),'rank':i+1},'men' if i%2 else 'women') for i,u in enumerate(q152_urls)}
q152_verified={u:{} for u in q152_urls}
q152_verified[q152_urls[19]]={'singles':{'rank':9},'doubles':{'rank':21}}
q152_gaps={u:{'firstDay':'2026-12-10','kinds':{'singles'},'slots':i+1} for i,u in enumerate(q152_urls[:6])}
q152_attempts={q152_urls[19]:q152_now-8*86400,q152_urls[5]:q152_now-100}
q152_jobs=E['select_jobs'](q152_candidates,q152_verified,q152_attempts,{},q152_now,daily_gaps=q152_gaps,daily_slots=3)
q152_selected=[j[0] for j in q152_jobs]
assert len(q152_selected)==len(set(q152_selected))==8
assert q152_selected[:3]==[q152_urls[4],q152_urls[3],q152_urls[2]]
assert q152_urls[19] in q152_selected and q152_urls[5] not in q152_selected
assert len(E['select_jobs'](q152_candidates,q152_verified,q152_attempts,{},q152_now,daily_gaps=q152_gaps,daily_slots=99))==8
q152_hourly=[j[0] for j in E['select_jobs'](q152_candidates,q152_verified,q152_attempts,{},q152_now,daily_gaps=q152_gaps,daily_slots=4)]
assert q152_hourly[:4]==[q152_urls[4],q152_urls[3],q152_urls[2],q152_urls[1]]
assert len(q152_hourly)==len(set(q152_hourly))==8 and q152_urls[19] in q152_hourly and q152_urls[5] not in q152_hourly
# V11: five daily slots, today's actual affected player slots first,
# preserve the already-verified periodic recheck and cooldown.
q152_five=[j[0] for j in E['select_jobs'](q152_candidates,q152_verified,q152_attempts,{},q152_now,daily_gaps=q152_gaps,daily_slots=5)]
assert q152_five[:5]==[q152_urls[i] for i in (4,3,2,1,0)]
assert len(q152_five)==len(set(q152_five))==8 and q152_urls[19] in q152_five and q152_urls[5] not in q152_five
q152_weighted={u:dict(g) for u,g in q152_gaps.items()}
q152_weighted[q152_urls[0]]['todaySlots']=3
q152_weighted[q152_urls[4]]['todaySlots']=1
q152_weighted[q152_urls[4]]['dates']={'2026-12-10','2026-12-11','2026-12-12'}
q152_weighted_selected=E['select_jobs'](q152_candidates,q152_verified,q152_attempts,{},q152_now,daily_gaps=q152_weighted,daily_slots=5)
assert q152_weighted_selected[0][0]==q152_urls[0]
assert len(q152_weighted_selected)==8
# V2.3: prioritize a lookup that can complete a visible A/B field.
q152_completion={u:dict(g) for u,g in q152_weighted.items()}
q152_completion[q152_urls[1]]['completableTodaySides']=2
q152_completion[q152_urls[0]]['completableTodaySides']=1
q152_completion_jobs=E['select_jobs'](q152_candidates,q152_verified,q152_attempts,{},q152_now,daily_gaps=q152_completion,daily_slots=5)
assert q152_completion_jobs[0][0]==q152_urls[1]
assert len({j[0] for j in q152_completion_jobs})==8
assert q152_urls[5] not in {j[0] for j in q152_completion_jobs}
# Doubles: a side with two missing profiles is not immediately completable.
v23_double={'date':'2026-12-10','players':{
 'a':{'members':[{'url':v138_u,'name':'Daily Test'},{'url':v138_v,'name':'Daily Verified'}]},
 'b':{'members':[]}},'events':{'e':{'gender':'women'}},
 'matches':[['te-v23','12:00','e','a','b','scheduled',None,'',[],None,'doubles']]}
with tempfile.TemporaryDirectory() as tmp:
 folder=pathlib.Path(tmp)
 (folder/'2026-12-10.json.gz').write_bytes(gzip.compress(json.dumps(v23_double).encode()))
 v23_g,v23_stats=E['daily_rank_gaps'](v138_c,v138_verified,{},folder,dt.date(2026,12,10))
 assert len(v23_g)==2 and v23_stats['completableTodaySides']==0
 assert v23_stats['pairedTodaySides']==1
 assert v23_g[v138_u]['todayPartnerGaps']=={v138_v:1}
 assert v23_g[v138_v]['todayPartnerGaps']=={v138_u:1}
 v23_verified={**v138_verified,v138_v:{'doubles':{'rank':12}}}
 v23_g,v23_stats=E['daily_rank_gaps'](v138_c,v23_verified,{},folder,dt.date(2026,12,10))
 assert v23_g[v138_u]['completableTodaySides']==1 and v23_stats['completableTodaySides']==1
# Once the first partner is selected, prefer the complementary lookup,
# without treating either as verified or bypassing the cooldown.
pair_gaps={u:dict(g) for u,g in q152_gaps.items()}
pair_gaps[q152_urls[4]]['todayPartnerGaps']={q152_urls[0]:2}
pair_gaps[q152_urls[0]]['todayPartnerGaps']={q152_urls[4]:2}
pair_jobs=[j[0] for j in E['select_jobs'](q152_candidates,q152_verified,q152_attempts,{},q152_now,daily_gaps=pair_gaps,daily_slots=5)]
assert pair_jobs[:2]==[q152_urls[4],q152_urls[0]]
assert len(pair_jobs)==len(set(pair_jobs))==8 and q152_urls[19] in pair_jobs
pair_blocked=[j[0] for j in E['select_jobs'](q152_candidates,q152_verified,{**q152_attempts,q152_urls[0]:q152_now-100},{},q152_now,daily_gaps=pair_gaps,daily_slots=5)]
assert q152_urls[0] not in pair_blocked and len(pair_blocked)==8
print('PASS complementary doubles lookup priority, fixed cap and cooldown')
print('PASS: five current daily career-high profiles, current-day impact, periodic recheck and cooldown.')

print('PASS hourly four-slot daily recovery, periodic recheck, cooldown and eight-request cap')
print('PASS twice-daily priority: three existing daily gap slots, periodic recheck, cooldown and eight-request cap')

# Daily-only profiles must be exact fixture-bound lookup candidates, never inferred ranks.
admit=E['daily_roster_candidates']
u='https://www.tennisexplorer.com/player/new-alpha/'
v='https://www.tennisexplorer.com/player/new-beta/'
fixture_day='2026-12-13'
sample={'date':fixture_day,'events':{'e':{'gender':'women'}},
        'players':{'player/new-alpha':{'url':u,'name':'Alice Alpha','gender':'women'},
                   'player/new-beta':{'url':v,'name':'Betty Beta','gender':'women'}},
        'matches':[['te-123','12:00','e','player/new-alpha','player/new-beta','scheduled',None,'',[None,None],None,'singles','Thailand',fixture_day,[],[],'women',
                    {'participantKeys':['player/new-alpha','player/new-beta'],'matchLocalDate':fixture_day}]]}
with tempfile.TemporaryDirectory() as tmp:
    folder=pathlib.Path(tmp)
    path=folder/(fixture_day+'.json.gz')
    path.write_bytes(gzip.compress(json.dumps(sample).encode()))
    cohort={}
    added,stats=admit({},folder,dt.date.fromisoformat(fixture_day),cohort)
    assert set(added)=={u,v} and stats['addedProfiles']==2 and cohort[u]=='dailyOnly'
    assert E['validated_record'](None,*added[u],u)=={}
    original={u:({'name':'Directory Alpha'},'women')}
    merged,_=admit(original,folder,dt.date.fromisoformat(fixture_day))
    assert merged[u]==original[u]
    sample['players']['player/new-alpha']['name']='A. Alpha'
    path.write_bytes(gzip.compress(json.dumps(sample).encode()))
    assert set(admit({},folder,dt.date.fromisoformat(fixture_day))[0])=={v}
    # One exact side is still a candidate if the opposite metadata is missing.
    sample['players']['player/new-alpha']['name']='Alice Alpha'
    removed=sample['players'].pop('player/new-beta')
    path.write_bytes(gzip.compress(json.dumps(sample).encode()))
    partial,partial_stats=admit({},folder,dt.date.fromisoformat(fixture_day))
    assert set(partial)=={u} and partial_stats['addedProfiles']==1
    assert E['validated_record'](None,*partial[u],u)=={}
    # An overlapping canonical participant or an invalid fixture key is never admitted.
    sample['matches'][0][4]='player/new-alpha'
    sample['matches'][0][16]['participantKeys']=sample['matches'][0][3:5]
    path.write_bytes(gzip.compress(json.dumps(sample).encode()))
    assert not admit({},folder,dt.date.fromisoformat(fixture_day))[0]
    sample['matches'][0][4]='player/new-beta'
    sample['players']['player/new-beta']=removed
    sample['matches'][0][16]['participantKeys']=sample['matches'][0][3:5]
    sample['matches'][0][16]['participantKeys']=['player/new-beta','player/new-alpha']
    path.write_bytes(gzip.compress(json.dumps(sample).encode()))
    assert not admit({},folder,dt.date.fromisoformat(fixture_day))[0]
# A complete doubles side remains independently eligible, but malformed teams
# and cross-side shared members cannot be admitted.
w='https://www.tennisexplorer.com/player/new-gamma/'
z='https://www.tennisexplorer.com/player/new-delta/'
team_a='doubles-team/new-alpha/new-beta'
team_b='doubles-team/new-gamma/new-delta'
team_sample={'date':fixture_day,'events':{'e':{'gender':'women'}},'players':{
    team_a:{'url':'https://www.tennisexplorer.com/'+team_a+'/',
            'members':[{'url':u,'name':'Alice Alpha','gender':'women'},
                       {'url':v,'name':'Betty Beta','gender':'women'}]}},
    'matches':[['te-124','12:00','e',team_a,team_b,'scheduled',None,'',[None,None],None,'doubles','Thailand',fixture_day,[],[],'women',
        {'participantKeys':[team_a,team_b],'matchLocalDate':fixture_day}]]}
with tempfile.TemporaryDirectory() as tmp:
    folder=pathlib.Path(tmp);path=folder/(fixture_day+'.json.gz')
    path.write_bytes(gzip.compress(json.dumps(team_sample).encode()))
    assert set(admit({},folder,dt.date.fromisoformat(fixture_day))[0])=={u,v}
    team_sample['players'][team_a]['members'][1]['url']=w
    path.write_bytes(gzip.compress(json.dumps(team_sample).encode()))
    assert not admit({},folder,dt.date.fromisoformat(fixture_day))[0]
    team_sample['players'][team_a]['members'][1]['url']=v
    team_sample['matches'][0][4]='doubles-team/new-alpha/new-delta'
    team_sample['matches'][0][16]['participantKeys']=team_sample['matches'][0][3:5]
    path.write_bytes(gzip.compress(json.dumps(team_sample).encode()))
    assert not admit({},folder,dt.date.fromisoformat(fixture_day))[0]
print('PASS: independent exact side admission, missing opposite metadata, overlapping team rejection, no inferred rank.')
print('PASS: exact daily-only profile admission, directory protection, no inferred rank and reversed participant rejection.')

# Tennis 11 V16: prior audit is priority only, never rank evidence.
v16_now=dt.datetime(2026,12,15,5,tzinfo=dt.timezone.utc)
v16_col={'state':'below_target','eligible':2,'known':1,'eligibleMatchIds':['te-1','te-2'],'missingMatchIds':['te-2']}
v16_doc={'auditState':'checked','generatedAt':v16_now.isoformat(),'days':[{'state':'checked','date':'2026-12-15','rankGroups':{'level':{'ITF W15':{'columns':{'careerHighA':v16_col}}}}}]}
assert E['previous_rank_priority'](v16_doc,v16_now)=={('2026-12-15','te-2','A'):4000}
assert E['previous_rank_priority'](v16_doc,v16_now+dt.timedelta(hours=25))=={}
assert E['previous_rank_priority'](v16_doc,v16_now-dt.timedelta(seconds=1))=={}
assert E['previous_rank_priority']({**v16_doc,'auditState':'unavailable'},v16_now)=={}
v16_col['missingMatchIds']=['te-3']
assert E['previous_rank_priority'](v16_doc,v16_now)=={}
v16_col['missingMatchIds']=['te-2']
v16_urls=['https://www.tennisexplorer.com/player/v16-a/','https://www.tennisexplorer.com/player/v16-b/']
v16_candidates={u:({'name':u,'explorerUrl':u},'women') for u in v16_urls}
v16_known={u:{} for u in v16_urls}
v16_gaps={u:{'firstDay':'2026-12-15','kinds':{'singles'},'slots':1,'dates':{'2026-12-15'},'auditUrgency':4000 if u==v16_urls[1] else 0} for u in v16_urls}
assert E['select_jobs'](v16_candidates,v16_known,{},{},10**9,daily_gaps=v16_gaps)[0][0]==v16_urls[1]
assert E['select_jobs'](v16_candidates,v16_known,{v16_urls[1]:10**9-100},{},10**9,daily_gaps=v16_gaps)[0][0]==v16_urls[0]
print('PASS V16 fresh audit urgency, exact side IDs, stale/invalid rejection and cooldown preservation')

# V17: measured before/after evidence, missing observations and true regressions.
v17_before={'a':{'singles':{'rank':90},'doubles':{'rank':50}},'b':{'singles':{'rank':10}},'c':{'doubles':{'rank':40}},'unattempted':{'singles':{'rank':1}}}
v17_after={'a':{'singles':{'rank':80},'doubles':{'rank':50}},'b':{'singles':{'rank':20}},'c':{'singles':{'rank':100}}}
v17_fresh={'a':{'singles':{'rank':80}},'b':{'singles':{'rank':20}},'c':{'singles':{'rank':100}}}
v17_delta=E['rank_refresh_delta'](v17_before,v17_after,['a','b','c','a'],v17_fresh)
assert v17_delta['attemptedProfiles']==3
assert v17_delta['total']['before']==4 and v17_delta['total']['after']==4
assert v17_delta['total']['new']==1 and v17_delta['total']['improved']==1
assert v17_delta['total']['lost']==1 and v17_delta['total']['worse']==1
assert v17_delta['total']['retainedWithoutFresh']==1
assert v17_delta['total']['sourceWorse']==1 and len(v17_delta['regressionDetails'])==2
assert E['rank_refresh_delta'](v17_before,{},[],{})['total']['before']==0
v17_current={**v17_delta,'checkedAt':'2026-12-15T05:00:00+00:00'}
v17_old={**v17_current,'checkedAt':'2025-01-01T00:00:00+00:00'}
v17_history=E['rank_refresh_history']([v17_old,v17_current],v17_current)
assert len(v17_history)==1 and 'regressionDetails' not in v17_history[0]
print('PASS V17 exact attempted-URL comparisons, rank regressions, retained evidence and history deduplication')

# V21: a persistent gap changes priority only for current verified-identity jobs.
v21_now=dt.datetime(2026,12,15,5,tzinfo=dt.timezone.utc)
v21_column={'eligible':3,'known':1,'eligibleMatchIds':['te-1','te-2','te-3'],'missingMatchIds':['te-2','te-3']}
v21_day={'date':'2026-12-15','state':'checked','columns':{'careerHighA':v21_column},
         'rankGapStreaks':{'careerHighA':{'byMatchId':{'te-2':12,'te-3':24}}}}
v21_doc={'auditState':'checked','careerHighCoverageDefinition':'confirmed_conflict_free_distinct_complete_side_v1',
         'generatedAt':v21_now.isoformat(),'days':[v21_day]}
assert E['previous_rank_streaks'](v21_doc,v21_now)=={('2026-12-15','te-2','A'):12,('2026-12-15','te-3','A'):24}
assert E['previous_rank_streaks'](v21_doc,v21_now+dt.timedelta(hours=2,seconds=1))=={}
assert E['previous_rank_streaks'](v21_doc,v21_now-dt.timedelta(seconds=1))=={}
assert E['previous_rank_streaks']({**v21_doc,'careerHighCoverageDefinition':'old'},v21_now)=={}
v21_day['rankGapStreaks']['careerHighA']['byMatchId']['te-1']=24
assert E['previous_rank_streaks'](v21_doc,v21_now)=={}
assert E['streak_priority'](2)==0 and E['streak_priority'](24)==E['streak_priority'](48)==24
v21_urls=['https://www.tennisexplorer.com/player/v21-a/','https://www.tennisexplorer.com/player/v21-b/']
v21_candidates={u:({'name':u,'explorerUrl':u},'women') for u in v21_urls}
v21_known={u:{} for u in v21_urls}
v21_gaps={u:{'firstDay':'2026-12-15','kinds':{'singles'},'slots':1,'dates':{'2026-12-15'},'auditStreak':n} for u,n in zip(v21_urls,(3,24))}
def v21_jobs(attempts=None):
    return E['select_jobs'](v21_candidates,v21_known,attempts or {},{},10**9,daily_gaps=v21_gaps)
assert v21_jobs()[0][0]==v21_urls[1]
assert v21_jobs({v21_urls[1]:10**9-100})[0][0]==v21_urls[0]
v21_gaps[v21_urls[0]]['completableTodaySides']=1
assert v21_jobs()[0][0]==v21_urls[0]
print('PASS V21 persistent gap scheduling, bounded priority, fresh exact missing-side validation, side completion and cooldown')

# V26: conservative reason-based retry gates, disjoint readiness counts.
v26_now=10**9
v26_urls=['https://www.tennisexplorer.com/player/v26-'+str(i)+'/' for i in range(4)]
v26_candidates={u:({'name':u,'explorerUrl':u},'women') for u in v26_urls}
v26_verified={u:{} for u in v26_urls}
v26_attempts={u:v26_now-2*86400 for u in v26_urls[:3]}
v26_outcomes={u:{'reason':reason} for u,reason in zip(v26_urls,('parse_error','timeout','name_mismatch'))}
v26_gaps={u:{'firstDay':'2026-12-15','kinds':{'singles'},'slots':1,'dates':{'2026-12-15'}} for u in v26_urls}
assert E['rank_retry_policy']({},'parse_error')==(3*86400,'structure_review')
assert E['rank_retry_policy']({'singles':{},'doubles':{}},'timeout')[0]==7*86400
assert E['rank_retry_policy']({},'invalid_profile_url')[0]==7*86400
v26_ready=E['daily_retry_readiness'](v26_gaps,v26_verified,v26_attempts,v26_outcomes,v26_now,False)
assert (v26_ready['ready'],v26_ready['coolingDown'],v26_ready['sourcePaused'])==(2,2,0)
assert E['daily_retry_readiness'](v26_gaps,v26_verified,v26_attempts,v26_outcomes,v26_now,True)['sourcePaused']==2
v26_jobs=E['select_jobs'](v26_candidates,v26_verified,v26_attempts,v26_outcomes,v26_now,daily_gaps=v26_gaps)
assert {u for u,_,_ in v26_jobs}=={v26_urls[1],v26_urls[3]}
print('PASS V26 conservative reason-specific retry gates and disjoint readiness')
