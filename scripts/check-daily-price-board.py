import datetime as dt,pathlib,runpy,tempfile,gzip,json
M=runpy.run_path(str(pathlib.Path(__file__).with_name('build-daily-price-board.py')))
now=dt.datetime(2026,11,30,12,tzinfo=dt.timezone.utc)
base={'matchId':'a','market':'moneyline','period':'match','unit':'winner','line':'','bookmaker':'Book','provider':'Source','source':'https://example.test/odds','phase':'source_display','checkedAt':now.isoformat()}
def q(s,p,**kw):return {**base,'selection':s,'price':p,**kw}
def select(rows,sport='tennis',status='scheduled'):return M['select'](rows,{'a':status},sport,now)
rows=[q('A',1.8),q('B',2.1)]
assert select(rows)['a']['prices']==[1.8,2.1]
assert not select([rows[0],q('B',2.1,bookmaker='Other')])
assert not select(rows+[q('A',1.9),q('A',1.8)])
assert not select([q('A',1.8,phase='opening'),rows[1]])
assert not select([q('A',1.8,observationBasis='last_price_change'),rows[1]])
assert not select([q('A',1.8,checkedAt=(now-dt.timedelta(hours=2)).isoformat()),rows[1]])
assert not select(rows,status='live')
assert select([{**r,'phase':'live'} for r in rows],status='live')['a']['priceInfo']['phase']=='live'
assert not select(rows,status='completed')
football=[q(s,p,market='1x2') for s,p in [('A',2.1),('X',3.2),('B',3.4)]]
assert select(football,'football')['a']['priceInfo']['draw']==3.2
assert not select(football[:2],'football')
assert not select([q('A',1.8,source='javascript:bad'),rows[1]])
assert M['active_ids']({'matches':[['a',0,0,0,0,'scheduled'],['a',0,0,0,0,'scheduled']]},'tennis')=={}
assert M['active_ids']({'matches':[{'id':'a','status':'scheduled','sourceConflicts':True}]},'football')=={}
with tempfile.TemporaryDirectory() as td:
 d=pathlib.Path(td)
 for path,doc in [('daily/dates/2026-11-30.json.gz',{'matches':[['a',0,0,0,0,'scheduled']]}),('odds-history/tennis/2026-11-30.json.gz',{'sport':'tennis','date':'2026-11-30','records':rows})]:
  p=d/path;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(gzip.compress(json.dumps(doc).encode()))
 M['build'](d,now)
 out=json.loads((d/'daily-price-board/2026-11-30.json').read_text())
 assert out['sports']['tennis']['matches']['a']['prices']==[1.8,2.1]
 assert out['sports']['badminton']['activeMatches'] is None
 assert (d/'daily-price-board/2026-12-02.json').is_file()
print('PASS: compact daily price board, exact snapshots, phase, freshness and missing inputs')
