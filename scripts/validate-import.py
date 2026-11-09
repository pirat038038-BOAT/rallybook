"""Validate daily/history integrity and compare preserved results with pre-import Git HEAD."""
import pathlib,json,gzip,collections,subprocess,math,re
ROOT=pathlib.Path(__file__).resolve().parents[1];DIST=ROOT/'dist';index=json.loads((DIST/'daily/index.json').read_text());source={};matches=0
for date,stats in index['dates'].items():
 data=json.loads(gzip.decompress((DIST/'daily/dates'/f'{date}.json.gz').read_bytes()));assert data['date']==date;assert len(data['matches'])==stats['matches']
 assert len(set(r[0] for r in data['matches']))==len(data['matches'])
 for row in data['matches']:
  assert row[0] not in source;assert row[2] in data['events'];assert row[3] in data['players'] and row[4] in data['players'];assert len(row[8])==2
  assert all(x is None or isinstance(x,(int,float)) and math.isfinite(x) and x>1 for x in row[8])
  if row[1]:assert len(row[1])==5 and 0<=int(row[1][:2])<24
  source[row[0]]=(data['players'][row[3]],data['players'][row[4]],row[8]);matches+=1
summary={};total_prices=old_prices=0;price_differences=[]
for g,year,folder in [('men',2025,'men/2025/matches'),('men',2026,'men/2026/matches'),('women',2025,'2025/matches'),('women',2026,'matches')]:
 c=collections.Counter()
 roster_file='male-data.js' if g=='men' else 'players.js';decl=('malePlayers' if g=='men' else 'players')+('25' if year==2025 else '')
 roster={str(p['id']):p for p in json.loads(re.search(r'const '+decl+r'=(.*?);(?:\n|$)',(DIST/roster_file).read_text())[1])}
 for f in (DIST/folder).glob('*.json'):
  data=json.loads(f.read_text());relative=f.relative_to(ROOT);old=json.loads(subprocess.check_output(['git','show','HEAD:'+str(relative)],cwd=ROOT))
  for pid,d in data.items():
   key=lambda r:json.dumps([r[i] if len(r)>i else None for i in (0,1,2,4,5,7,8,9,10,13,16,19)],ensure_ascii=False,separators=(',',':'))
   before=collections.Counter(key(r) for r in old[pid]['rows']);after=collections.Counter(key(r) for r in d['rows']);assert not(before-after),(relative,pid,'altered previous result')
   priced=0
   for row in d['rows']:
    if len(row)<=20 or not row[20]:continue
    o=row[20]
    if o.get('paired'):
     pair=o['paired'];assert all(isinstance(pair.get(k),(int,float)) and math.isfinite(pair[k]) and pair[k]>1 for k in ('player','opponent'))
    if 'player' not in o:
     assert o.get('paired'),'Unknown odds format'
     continue
    assert o['player']>1 and o['opponent']>1 and o['source'] in ['minmaxxxer','tennisexplorer'];priced+=1
    if o['source']=='tennisexplorer':
     match_id=o.get('matchId')
     if not match_id:
      match=re.fullmatch(r'https://www\.tennisexplorer\.com/match-detail/\?id=(\d+)',o.get('url',''));assert match,'Missing match identity';match_id='te-'+match[1]
     a,b,prices=source[match_id];profile=roster[pid];url=profile.get('explorerUrl') or profile.get('profileUrl');sides=[i for i,p in enumerate([a,b]) if (url and url==p.get('url')) or str(p.get('id'))==pid];assert len(sides)==1;side=sides[0];assert str([a,b][side].get('id'))==pid or url==[a,b][side].get('url'),(g,year,pid,match_id,a,b,row[5],row[0])
     if [o['player'],o['opponent']]!=[prices[side],prices[1-side]]:price_differences.append({'gender':g,'year':year,'playerId':pid,'matchId':match_id,'stored':[o['player'],o['opponent']],'daily':[prices[side],prices[1-side]]})
   old_prices+=sum(len(r)>20 and bool(r[20]) and 'player' in r[20] for r in old[pid]['rows']);total_prices+=priced
   c['players']+=1;c['playersWithPrices']+=bool(priced);c['priceRows']+=priced;c['resultRows']+=len(d['rows'])
 summary[f'{g}-{year}']=dict(c)
u=json.loads((DIST/'daily/upcoming.json').read_text());reg=json.loads((DIST/'daily/upcoming-registry.json').read_text())
for g,ps in u.items():
 for pid,rows in ps.items():
  for date,row in rows:
   assert date>='2026-11-02';assert row[2] in reg['events'];participants=[reg['players'][k] for k in row[3:5]];identities=[p.get('id') for p in participants]+[m.get('id') for p in participants for m in p.get('members',[])];assert int(pid) in identities,(pid,row[0],'upcoming identity')
report={'verifiedDailyMatches':matches,'days':len(index['dates']),'pricedHistoryRows':total_prices,'addedPriceRows':total_prices-old_prices,'historyCoverage':summary,'upcomingPlayers':sum(len(ps) for ps in u.values()),'allChecks':'passed' if not price_differences else 'passed_structural_checks_with_price_snapshots_to_review','priceSnapshotDifferences':price_differences}
(DIST/'daily/validation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2));print(json.dumps(report,ensure_ascii=False))
