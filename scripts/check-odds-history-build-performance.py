"""Check optimized merge against the previous exact serialized-key algorithm."""
import copy,datetime as dt,gzip,json,pathlib,random,runpy,tempfile,time
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1]
B=runpy.run_path(str(ROOT/'scripts/build-odds-history.py'))
key=B['record_key'];sort=B['sort_key'];merge=B['merge_records']
def original(old,new):
 rows=copy.deepcopy(old)
 seen={json.dumps({k:v for k,v in r.items() if k!='key'},sort_keys=True) for r in rows}
 for r in rows:r.pop('key',None)
 n=0
 for r in new:
  k=key(r)
  if k not in seen:rows.append(copy.deepcopy(r));seen.add(k);n+=1
 rows.sort(key=sort)
 return rows,n
def record(i,stamp,price=1.9):
 return {'matchId':str(i%77),'a':'ทีม A','b':'ทีม B','market':'moneyline','period':'match','unit':'winner','line':'','bookmaker':'Book','selection':'A' if i%2 else 'B','price':price,'quotedAt':None,'checkedAt':stamp,'timezone':'source','phase':'prematch','source':'https://example.invalid','provider':'test'}
rng=random.Random(20261203)
old=[record(i,'2026-12-01T%02d:%02d:00Z'%(i%24,i%60),1.8+(i%10)/10) for i in range(5000)]
old[0]['key']='legacy';old[5]['extra']={'a':[1,2]}
new=copy.deepcopy(old[100:220]);new=[{k:v for k,v in r.items() if k!='key'} for r in new]
new.extend([record(1,'2026-12-02T12:00:00Z',2),record(1,'2026-12-02T12:00:00Z',2.0),record(2,'2026-12-02T12:00:00Z')])
rng.shuffle(old);rng.shuffle(new)
expected,n=original(old,new)
actual=copy.deepcopy(old)
added,changed=merge(actual,{key(r):copy.deepcopy(r) for r in new})
assert added==n and changed and [key(r) for r in actual]==[key(r) for r in expected]
assert merge(actual,{key(r):copy.deepcopy(r) for r in new})==(0,False)
# Existing duplicate observations remain untouched; new duplicates collapse.
one=record(1,'2026-12-02T12:00:00Z');rows=[copy.deepcopy(one),copy.deepcopy(one)]
assert merge(rows,{key(one):one})==(0,False) and len(rows)==2
# Equal string bucket but differing evidence, phase or numeric JSON representation.
for variant in ({**one,'stage':'in-play'},{**one,'price':2},{**one,'price':2.0},{**one,'phase':'opening'}):
 expected,n=original(rows,[variant]);actual=copy.deepcopy(rows)
 assert merge(actual,{key(variant):variant})[0]==n
 assert [key(r) for r in actual]==[key(r) for r in expected]
print('PASS exact archive merge equivalence, stable order, legacy key cleanup, duplicates and all quote fields')
# Run the actual builder on a temporary synthetic basketball board, no network.
with tempfile.TemporaryDirectory() as tmp:
 d=pathlib.Path(tmp);B['build'].__globals__['D']=d
 day=dt.datetime.now(ZoneInfo('Asia/Bangkok')).date().isoformat()
 src=d/'sports-daily/basketball'/(day+'.json.gz');src.parent.mkdir(parents=True)
 checked=day+'T01:00:00+07:00'
 q={'market':'match_winner','checkedAt':checked,'phase':'prematch','provider':'test','source':'https://example.invalid','sides':[{'price':1.9,'bookmaker':'Book'},{'price':2.0,'bookmaker':'Book'}]}
 src.write_bytes(gzip.compress(json.dumps({'matches':[{'id':'fixture','a':'A','b':'B','priceQuotes':[q]}]}).encode()))
 B['build']()
 path=d/'odds-history/basketball'/src.name
 before=path.read_bytes();mtime=path.stat().st_mtime_ns
 B['build']()
 assert path.read_bytes()==before and path.stat().st_mtime_ns==mtime
 q['checkedAt']=day+'T02:00:00+07:00'
 src.write_bytes(gzip.compress(json.dumps({'matches':[{'id':'fixture','a':'A','b':'B','priceQuotes':[q]}]}).encode()))
 B['build']()
 assert len(json.loads(gzip.decompress(path.read_bytes()))['records'])==4
print('PASS unchanged basketball archive is not rewritten; new observed timestamps append')
