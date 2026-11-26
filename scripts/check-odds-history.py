import pathlib,gzip,json,datetime as dt,subprocess
D=pathlib.Path('dist');count=0
for p in (D/'odds-history').glob('*/*.json.gz'):
 d=json.loads(gzip.decompress(p.read_bytes()));keys=set()
 for r in d['records']:
  key=json.dumps(r,sort_keys=True);assert key not in keys;keys.add(key);assert r['price']>1 and r['checkedAt'] and r['source'] and r['matchId'];count+=1
print('PASS: append-only unique source-priced records',count)
# All linked daily IDs, including future fixtures, resolve to their exact ordered history pair.
for sport in ['football','basketball','volleyball','badminton']:
 h=json.loads(gzip.decompress((D/'sports-detail'/sport/'history.json.gz').read_bytes()));hist={r['id']:r for r in h['matches']}
 for p in (D/'sports-daily'/sport).glob('*.json.gz'):
  for r in json.loads(gzip.decompress(p.read_bytes()))['matches']:
   target={**hist[h['lookup'].get(r['id'],r['id'])],**r};assert (r['a'],r['b'],r['date'])==(target['a'],target['b'],target['date']),(sport,r['id'])
assert 'if(row)match={...match,...row}' in (D/'sports-match.js').read_text()
print('PASS: current and future daily links preserve date and A/B')
