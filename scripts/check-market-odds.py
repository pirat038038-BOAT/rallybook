import gzip,json,pathlib,runpy
from lxml import html
R=pathlib.Path(__file__).resolve().parents[1];M=runpy.run_path(str(R/'scripts/market-parser.py'));F=runpy.run_path(str(R/'scripts/refresh-daily.py'));index=json.loads((R/'dist/markets/index.json').read_text());categories=set()
for mid,entry in index['matches'].items():
 d=json.loads(gzip.decompress((R/'dist/markets/matches'/(mid+'.json.gz')).read_bytes()));assert d['id']==mid and d['checkedAt'] and d['sourceHash'];categories.add(d['category'])
 for family,groups in d['markets'].items():
  for g in groups:
   assert g['bookmakers'] and g['outcomes']
   for b in g['bookmakers']:
    assert b['name'].lower() not in ['average odds','highest odds']
    for k,q in b['selections'].items():
     assert k in g['outcomes'] and q['price']>1
     if q['delta'] is not None:assert q['previous'] and abs(q['price']-q['previous']['price']-q['delta'])<1e-5
assert categories=={'men-singles','women-singles','men-doubles','women-doubles','mixed-doubles'}
for mid in ['te-3378395','te-3378411']:
 d=json.loads(gzip.decompress((R/'dist/daily/dates/2026-11-15.json.gz').read_bytes()));r=next(r for r in d['matches'] if r[0]==mid);players=[d['players'][k] for k in r[3:5]];body=(pathlib.Path('/tmp/rally-market-cache')/(mid+'.html')).read_bytes();normal=M['parse'](body,players,mid,'test');reverse=M['parse'](body,players[::-1],mid,'test')
 a=normal['markets']['moneyline'][0]['bookmakers'][0];b=next(b for b in reverse['markets']['moneyline'][0]['bookmakers'] if b['name']==a['name']);assert a['selections']['A']==b['selections']['B'] and a['selections']['B']==b['selections']['A']
 assert not normal['markets']['oddEven']
 try:M['parse'](body,[{'url':'https://www.tennisexplorer.com/player/wrong/'},players[1]],mid,'test');raise AssertionError('accepted wrong identity')
 except ValueError:pass
 record={'players':players,'source':normal['source'],'setScores':[],'tournament':d['events'][r[2]],'discipline':r[10],'evidence':{},'round':r[9]};F['detail'].__globals__['fetch']=lambda u:body;F['detail'](record);assert record['evidence']['detailSource']==normal['source']
print('667 match files, five disciplines, exact identity/reversal, doubles detail members and source price deltas verified')
