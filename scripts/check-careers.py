import runpy,gzip,json,pathlib,collections
R=pathlib.Path(__file__).resolve().parents[1];module=runpy.run_path(str(R/'scripts/build-careers.py'));result=module['result']
def r(round,winner,status='completed',played=True):return dict(round=round,winner=winner,status=status,played=played)
assert 'แชมป์' not in result([r('F',None,'scheduled',False)])
assert result([r('F',True)])=='แชมป์ (ยืนยันผลรอบชิง)'
assert result([r('F',False)])=='รองแชมป์'
assert 'แชมป์' not in result([r('F',True,'walkover',False)])
assert 'รอบรอง' in result([r('QF',True),r('SF',False)])
D=R/'dist';index=json.loads(gzip.decompress((D/'careers/index.json.gz').read_bytes()));count=0
for file in (D/'careers').glob('*/*.json.gz'):
 year=file.parent.name;shard=json.loads(gzip.decompress(file.read_bytes()))
 for pid,rows in shard.items():
  assert pid in index['players'] and year in index['players'][pid]['years']
  keys=[]
  for g in rows:
   assert g['event'] in index['events'] and g['first']<=g['last'] and g['first'].startswith(year) and g['last'].startswith(year)
   assert 0<=g['played']<=g['matches'] and g['discipline'] in ['singles','doubles'] and g['gender'] in ['men','women','mixed']
   keys.append((g['event'],g['discipline'],g['gender']))
  assert len(keys)==len(set(keys));count+=len(rows)
assert count==index['participations']
portraits=json.loads((D/'doubles-data/portraits.json').read_text())['players']
for slug in ['heliovaara','patten-204b5']:
 photo=portraits['https://www.tennisexplorer.com/player/'+slug+'/'];assert (D/photo['path']).is_file()
print('Annual ledgers validated:',count,'rows; champion proof, unique discipline/event/year, date bounds, and exact-profile portraits passed')
