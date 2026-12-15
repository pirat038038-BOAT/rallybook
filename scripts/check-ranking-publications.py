import pathlib,runpy
module=runpy.run_path(str(pathlib.Path(__file__).with_name('refresh-historical-rankings.py')))
body='''<h1>WTA and ATP rankings on - 02.11.2026</h1><table class="result"><tr><td>4.</td><td>-</td><td><a href="/player/shelton-38989/?type=doubles">Shelton Ben</a><span class="fl-us"></span></td></tr></table>'''
rows=module['parse'](body,'2026-11-02')
assert rows['https://www.tennisexplorer.com/player/shelton-38989/']['rank']==4
assert rows['https://www.tennisexplorer.com/player/shelton-38989/']['country']=='US'
try:module['parse'](body,'2026-11-09')
except ValueError:pass
else:raise AssertionError('A current publication must never masquerade as a historical one')
try:module['parse']('<html>Service unavailable</html>','2026-11-02')
except ValueError:pass
else:raise AssertionError('Invalid provider response must not be accepted')
print('Historical ranking publications: date confirmation, exact profile identity, rank/country parsing, and invalid-response rejection passed')

# Historical gap selection: local fixtures only, no provider requests.
import datetime as dt,gzip,json,tempfile
with tempfile.TemporaryDirectory() as tmp:
 root=pathlib.Path(tmp);today=dt.date(2026,12,15)
 categories=['men-singles','men-doubles','women-singles','women-doubles']
 dates=['2026-12-14','2026-12-07','2026-11-30','2026-12-21','2026-02-30',None]
 index={'publications':{key:dates for key in categories}}
 jobs=module['historical_gap_jobs'](index,root,today,4)
 assert len(jobs)==4 and all(j[0]=='2026-12-14' for j in jobs)
 assert {j[1]+'-'+j[2] for j in jobs}==set(categories)
 prior={'results':[{'job':list(j),'complete':False} for j in jobs]}
 rotated=module['historical_gap_jobs'](index,root,today,4,prior)
 assert len(rotated)==4 and all(j[0]=='2026-12-07' for j in rotated)
 complete={'date':'2026-12-14','gender':'men','discipline':'singles','complete':True,'source':'https://www.tennisexplorer.com/ranking/atp-men/?date=2026-12-14&t=singles','players':{f'https://www.tennisexplorer.com/player/test-{i}/':{'rank':i} for i in range(1,101)}}
 (root/'2026-12-14-men-singles.json.gz').write_bytes(gzip.compress(json.dumps(complete).encode()))
 assert ('2026-12-14','men','singles') not in module['historical_gap_jobs'](index,root,today,32)
 (root/'2026-12-14-women-singles.json.gz').write_bytes(b'corrupt')
 assert ('2026-12-14','women','singles') in module['historical_gap_jobs'](index,root,today,32)
 for invalid in (0,33):
  try:module['historical_gap_jobs'](index,root,today,invalid)
  except ValueError:pass
  else:raise AssertionError('Invalid recovery batch size')
 print('PASS: historical recovery fairness, retry rotation, completed snapshot exclusion, malformed dates, corrupt cache and batch bounds')

# Verify coverage accounting independently of the batch size and previous attempts.
with tempfile.TemporaryDirectory() as tmp:
 root=pathlib.Path(tmp);today=dt.date(2026,12,15)
 index={'publications':{'men-singles':['2026-12-14','2026-12-07','2026-12-07','2026-12-21'],'women-singles':['2026-12-14']}}
 measure=lambda:module['snapshot_coverage'](module['historical_snapshot_inventory'](index,root,today))
 before=measure()
 assert before['expected']==3 and before['complete']==0 and before['missing']==3
 assert before['neededFor90PerCategory']==3 and before['coveragePct']==0
 assert before['categories']['men-doubles']['coveragePct'] is None
 assert before['categories']['men-doubles']['neededFor90'] is None
 valid={'date':'2026-12-14','gender':'men','discipline':'singles','complete':True,'source':'https://www.tennisexplorer.com/ranking/atp-men/?date=2026-12-14&t=singles','players':{f'https://www.tennisexplorer.com/player/test-{i}/':{'rank':i} for i in range(1,101)}}
 (root/'2026-12-14-men-singles.json.gz').write_bytes(gzip.compress(json.dumps(valid).encode()))
 (root/'2026-12-07-men-singles.json.gz').write_bytes(gzip.compress(json.dumps(valid).encode())) # wrong date
 after=measure()
 assert after['expected']==before['expected'] and after['complete']-before['complete']==1
 assert after['missing']==2 and after['coveragePct']==33.33
 assert after['categories']['men-singles']['coveragePct']==50
 assert after['neededFor90PerCategory']==2
 assert module['snapshot_coverage'](module['historical_snapshot_inventory']({},root,today))['coveragePct'] is None
 print('PASS: before/after snapshot coverage, deduplication, wrong-date rejection, per-category targets and unknown denominators')
