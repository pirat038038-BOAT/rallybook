import runpy,gzip,json,pathlib,collections
R=pathlib.Path(__file__).resolve().parents[1];module=runpy.run_path(str(R/'scripts/build-careers.py'));result=module['result']
def r(round,winner,status='completed',played=True):return dict(round=round,winner=winner,status=status,played=played)
assert 'แชมป์' not in result([r('F',None,'scheduled',False)])
assert result([r('F',True)])=='แชมป์ (ยืนยันผลรอบชิง)'
assert result([r('F',False)])=='รองแชมป์'
assert 'แชมป์' not in result([r('F',True,'walkover',False)])
assert 'รอบรอง' in result([r('QF',True),r('SF',False)])
totals=module['totals'];samples=[r('F',True),r('SF',False,'retired'),r('QF',True,'walkover',False),r('R16',None,'scheduled',False),r('R32',None)]
assert totals(samples)=={'finished':2,'wins':1,'losses':1,'walkovers':1,'unresolved':2}
D=R/'dist';index=json.loads(gzip.decompress((D/'careers/index.json.gz').read_bytes()));count=0;detailcache={}
for file in (D/'careers').glob('*/*.json.gz'):
 year=file.parent.name;shard=json.loads(gzip.decompress(file.read_bytes()))
 for pid,rows in shard.items():
  assert pid in index['players'] and year in index['players'][pid]['years']
  keys=[];details=detailcache.setdefault((year,pid[:1]),None)
  if details is None:detailcache[(year,pid[:1])]=json.loads(gzip.decompress((D/'careers/details'/year/(pid[:1]+'.json.gz')).read_bytes()))
  details=detailcache[(year,pid[:1])][pid];seen=set()
  for g in rows:
   assert g['event'] in index['events'] and g['first']<=g['last'] and g['first'].startswith(year) and g['last'].startswith(year)
   assert 0<=g['played']<=g['matches'] and g['discipline'] in ['singles','doubles'] and g['gender'] in ['men','women','mixed']
   refs=details[g['event']+':'+g['discipline']+':'+g['gender']];ids=[v[0] if isinstance(v,list) else v['id'] for v in refs]
   assert len(ids)==len(set(ids))==g['matches']
   assert g['finished']==g['wins']+g['losses'] and g['finished']+g['walkovers']+g['unresolved']<=g['matches']
   assert not (seen&set(ids)),('Duplicate player match in multiple event groups',pid,year,seen&set(ids))
   seen.update(ids)
   keys.append((g['event'],g['discipline'],g['gender']))
  assert len(keys)==len(set(keys));count+=len(rows)
assert count==index['participations']
portraits=json.loads((D/'doubles-data/portraits.json').read_text())['players']
for slug in ['heliovaara','patten-204b5']:
 photo=portraits['https://www.tennisexplorer.com/player/'+slug+'/'];assert (D/photo['path']).is_file()
print('Annual ledgers validated:',count,'rows; champion proof, unique discipline/event/year, date bounds, and exact-profile portraits passed')

# V128: count only explicit event identities; distinguish prize amounts from currencies.
fixture={'https://www.tennisexplorer.com/test-a/2026/atp-men/':{'level':'ITF M15','surface':'HARD','prize':15000,'currency':'USD','country':'TH','venue':'O','startDate':'2026-01-01','endDate':'2026-01-07'},
 'https://www.tennisexplorer.com/test-b/2026/wta-women/':{'level':'ITF W15','surface':'MIXED','prize':15000,'currency':'','startDate':'2026-02-01','endDate':'2026-01-01'},
 'https://entries.ticktocktennis.com/wta/':{'level':'WTA 250','prize':10000,'currency':'USD'},
 'urn:rallybook:men:test':{'surface':'CLAY'}}
audit=module['event_metadata_coverage'](fixture)
assert audit['total']['events']==2 and audit['excludedNonEventKeys']==2
assert audit['total']['available']['prize']==2 and audit['total']['available']['prizeWithCurrency']==1
assert audit['total']['coveragePct']['surface']==50.0 and audit['total']['available']['endDate']==1
assert audit['byLevel']['ITF W15']['missing']['currency']==1
assert module['event_metadata_coverage']({})['total']['coveragePct']['surface'] is None
actual_events={e['url'].rstrip('/')+'/':e for e in index['events'].values() if isinstance(e,dict) and isinstance(e.get('url'),str)}
actual_audit=module['event_metadata_coverage'](actual_events)
print('TENNIS_EVENT_METADATA_COVERAGE_AUDIT '+json.dumps({'total':actual_audit['total'],'excludedNonEventKeys':actual_audit['excludedNonEventKeys']},sort_keys=True),flush=True)
print('TENNIS_EVENT_METADATA_COVERAGE_REGRESSION passed',flush=True)
