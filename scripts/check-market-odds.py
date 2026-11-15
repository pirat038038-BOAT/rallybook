import collections,gzip,json,pathlib,runpy
ROOT=pathlib.Path(__file__).resolve().parents[1];R=runpy.run_path(str(ROOT/'scripts/refresh-market-odds.py'));state=R['read'](R['STATE']);index=R['read'](R['OUT']/'index.json');found={};categories=set();available=0
for path in (R['OUT']/'dates').glob('*.json.gz'):
 doc=R['read'](path)
 for mid,d in doc['matches'].items():
  assert d['id']==mid and d['day']==doc['date'];assert mid not in found;found[mid]=d;categories.add(d['category'])
  if not d.get('checkedAt'):assert d.get('lastError');continue
  assert d['sourceHash']
  if any(d['markets'].values()):available+=1
  for family,groups in d['markets'].items():
   for g in groups:
    assert g['bookmakers'] and g['outcomes']
    for b in g['bookmakers']:
     assert b['name'].lower() not in ['average odds','highest odds']
     for k,q in b['selections'].items():
      assert k in g['outcomes'] and q['price']>1
      if q.get('delta') is not None:assert q['previous'] and abs(q['price']-q['previous']['price']-q['delta'])<1e-5
for mid,m in state['matches'].items():
 assert mid in found
 if m.get('checkedAt'):assert found[mid]['checkedAt']==m['checkedAt']
assert categories=={'men-singles','women-singles','men-doubles','women-doubles','mixed-doubles'};assert available==index['matchesWithPrices'];assert sum(v['total'] for v in index['categories'].values())==index['archiveMatches'];assert index['checkedMatches']<=index['archiveMatches'];assert not (R['OUT']/'matches').exists()
print('Verified',len(found),'dated records;',available,'with real bookmaker prices; all five disciplines, identity evidence, no fabricated gaps, price history and lossless bundled storage passed')
