import pathlib,gzip,json,runpy
ROOT=pathlib.Path(__file__).resolve().parents[1];C=runpy.run_path(str(ROOT/'scripts/sports-context.py'));A=runpy.run_path(str(ROOT/'scripts/aiscore-context.py'));H=runpy.run_path(str(ROOT/'scripts/refresh-sports-histories.py'));F=json.loads(gzip.decompress((ROOT/'data/sports-context-fixtures.json.gz').read_bytes()));nba=C['espn_standings'](F['nba'],'basketball','https://source','2026-11-16T00:00:00Z')[0];assert nba['views']['overall']['played']==13 and nba['views']['home']['played']==7 and nba['views']['away']['played']==6;assert nba['views']['overall']['points']is None
ai=json.loads(gzip.decompress((ROOT/'data/aiscore-context-fixtures.json.gz').read_bytes()))[0];raw=next(r['fbDetail']for t in ai['data']['tables']['tables']for r in t['rows']if r['team']['id']=='34kgmix092a8ko9');views=C['STATS']['aiscore'](raw,'football');assert [views['overall'][k]for k in ['played','wins','draws','losses','points']]==[7,1,2,4,5];assert views['home']['played']==3 and views['away']['played']==4
assert C['STATS']['finish']({'wins':1,'losses':2,'draws':None},'football').get('played')is None
for sport in ['football','basketball','volleyball','badminton']:
 root=ROOT/'dist/sports-detail'/sport;hist=json.loads(gzip.decompress((root/'history.json.gz').read_bytes()));ids=set();last=float('inf')
 for r in hist['matches']:
  assert r['id']not in ids;ids.add(r['id']);assert r['aKey']!=r['bKey'];stamp=__import__('datetime').datetime.fromisoformat(r['start'].replace('Z','+00:00')).timestamp();assert stamp<=last;last=stamp
  if r['status']=='completed' and r['winner']is not None:assert r['winner']in [1,2,'draw'] and all(s is not None for s in r['score'])
  if r['winner']is None:assert r['status']!='completed' or r.get('provider')=='ESPN'
  if r['winner']=='draw':assert sport=='football'
 for p in (ROOT/'dist/sports-daily'/sport).glob('*.gz'):
  for r in json.loads(gzip.decompress(p.read_bytes()))['matches']:assert r['id']in hist['lookup']
 tables=json.loads(gzip.decompress((root/'tables.json.gz').read_bytes()))['tables']
 for table in tables:assert table['source'].startswith('https://')and table['checkedAt']and all(r['teamKey']for r in table['rows'])
print('PASS: real season/home/away columns, missing draws do not invent played count, source-only results, all daily routes and chronologically sorted history without mixed participant identities')
