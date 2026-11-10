"""Cross-check derived doubles histories against the preserved primary archive."""
import collections,gzip,json,pathlib,re,runpy
ROOT=pathlib.Path(__file__).resolve().parents[1];D=ROOT/'dist';R=runpy.run_path(str(ROOT/'scripts/build-doubles.py'));idx=json.loads(gzip.decompress((D/'doubles-data/index.json.gz').read_bytes()));matches={}
for file in (D/'doubles-data/months').glob('*.json.gz'):
 for mid,m in json.loads(gzip.decompress(file.read_bytes())).items():
  assert mid not in matches;matches[mid]=m;assert m['category'] in ('men','women','mixed');assert len(m['teams'])==len(set(m['teams']))==2
  for side,tid in enumerate(m['teams']):
   team=idx['teams'][tid];assert len(team['members'])==len(set(team['members']))==2
   for pid in team['members']:
    assert pid in idx['players'];rank=m['ranks'][side].get(pid)
    if rank:assert rank['date']<=R['match_rank_day'](m['date'],m['time'] if m['dateBasis']=='Thailand' else None,m['sourceDate']),(mid,rank)
counts=collections.Counter();total=0
for file in (D/'daily/dates').glob('*.json.gz'):
 doc=json.loads(gzip.decompress(file.read_bytes()))
 for row in doc['matches']:
  if row[10]!='doubles':continue
  m=matches[row[0]];assert m['date']==doc['date'];assert m['status']==row[5] and m['winner']==row[6] and m['score']==row[7] and m['prices']==row[8],row[0]
  for side,k in enumerate(row[3:5]):assert {R['identity'](x['url']) for x in doc['players'][k]['members']}==set(idx['teams'][m['teams'][side]]['members'])
  counts[m['category']]+=1;total+=1
assert total==idx['matches']==len(matches)
stats=json.loads((D/'doubles-data/stats-index.json').read_text());covered=0
for mid,meta in stats['matches'].items():
 m=matches[mid];expected=[[int(a),int(b)] for a,b in re.findall(r'(\d+)-(\d+)',m['score'])]
 for source in meta['sources']:
  assert sorted(source['order'])==[0,1];path=D/source['path'];record=json.loads(gzip.decompress(path.read_bytes()) if path.suffix=='.gz' else path.read_bytes());assert [[pair[i] for i in source['order']] for pair in record['score']]==expected,(mid,source)
 if any(source['metrics'] for source in meta['sources']):covered+=1
print(json.dumps({'doublesMatches':total,'categories':dict(counts),'players':len(idx['players']),'teams':len(idx['teams']),'verifiedMetricMatches':covered,'rankUnconfirmedMatches':idx['rankUnconfirmedMatches'],'singlesIncluded':0}),flush=True)
