"""Validate daily/history integrity and compare preserved results with pre-import Git HEAD."""
import pathlib,json,gzip,collections,subprocess,math
ROOT=pathlib.Path(__file__).resolve().parents[1];DIST=ROOT/'dist';index=json.loads((DIST/'daily/index.json').read_text());source={};matches=0
for date,stats in index['dates'].items():
 data=json.loads(gzip.decompress((DIST/'daily/dates'/f'{date}.json.gz').read_bytes()));assert data['date']==date;assert len(data['matches'])==stats['matches']
 assert len(set(r[0] for r in data['matches']))==len(data['matches'])
 for row in data['matches']:
  assert row[0] not in source;assert row[2] in data['events'];assert row[3] in data['players'] and row[4] in data['players'];assert len(row[8])==2
  assert all(x is None or isinstance(x,(int,float)) and math.isfinite(x) and x>1 for x in row[8])
  if row[1]:assert len(row[1])==5 and 0<=int(row[1][:2])<24
  source[row[0]]=(data['players'][row[3]]['id'],data['players'][row[4]]['id'],row[8]);matches+=1
summary={};total_prices=old_prices=0
for g,year,folder in [('men',2025,'men/2025/matches'),('men',2026,'men/2026/matches'),('women',2025,'2025/matches'),('women',2026,'matches')]:
 c=collections.Counter()
 for f in (DIST/folder).glob('*.json'):
  data=json.loads(f.read_text());relative=f.relative_to(ROOT);old=json.loads(subprocess.check_output(['git','show','HEAD:'+str(relative)],cwd=ROOT))
  for pid,d in data.items():
   key=lambda r:json.dumps(r[:20]+[None]*max(0,20-len(r)),ensure_ascii=False,separators=(',',':'))
   before=collections.Counter(key(r) for r in old[pid]['rows']);after=collections.Counter(key(r) for r in d['rows']);assert not(before-after),(relative,pid,'altered previous result')
   priced=0
   for row in d['rows']:
    if len(row)<=20 or not row[20]:continue
    o=row[20];assert o['player']>1 and o['opponent']>1 and o['source'] in ['minmaxxxer','tennisexplorer'];priced+=1
    if o['source']=='tennisexplorer':
     a,b,prices=source[o['matchId']];side=0 if str(a)==pid else 1;assert str([a,b][side])==pid,(g,year,pid,o['matchId'],a,b,row[5],row[0])
     assert [o['player'],o['opponent']]==[prices[side],prices[1-side]],(pid,o['matchId'],'price orientation')
   old_prices+=sum(len(r)>20 and bool(r[20]) for r in old[pid]['rows']);total_prices+=priced
   c['players']+=1;c['playersWithPrices']+=bool(priced);c['priceRows']+=priced;c['resultRows']+=len(d['rows'])
 summary[f'{g}-{year}']=dict(c)
u=json.loads((DIST/'daily/upcoming.json').read_text());reg=json.loads((DIST/'daily/upcoming-registry.json').read_text())
for g,ps in u.items():
 for pid,rows in ps.items():
  for date,row in rows:
   assert date>='2026-11-02';assert row[2] in reg['events'];assert int(pid) in [reg['players'][row[3]]['id'],reg['players'][row[4]]['id']]
report={'verifiedDailyMatches':matches,'days':len(index['dates']),'pricedHistoryRows':total_prices,'addedPriceRows':total_prices-old_prices,'historyCoverage':summary,'upcomingPlayers':sum(len(ps) for ps in u.values()),'allChecks':'passed'}
(DIST/'daily/validation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2));print(json.dumps(report,ensure_ascii=False))
