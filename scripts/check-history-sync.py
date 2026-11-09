import datetime as dt,gzip,json,pathlib,runpy,tempfile
from zoneinfo import ZoneInfo
module=runpy.run_path(str(pathlib.Path(__file__).with_name('sync-published-history.py')));sync=module['sync']
with tempfile.TemporaryDirectory() as folder:
 root=pathlib.Path(folder);today=dt.datetime.now(ZoneInfo('Asia/Bangkok')).date().isoformat()
 players=[{'id':1,'name':'One','bucket':0,'profileUrl':'https://example.test/one'},{'id':2,'name':'Two','bucket':0,'profileUrl':'https://example.test/two'}]
 women=[{'id':3,'name':'Three','bucket':0,'profileUrl':'https://example.test/three'}]
 def decl(p,data):p.write_text(''.join('const '+k+'='+json.dumps(v)+';\n' for k,v in data.items()))
 decl(root/'male-data.js',{'malePlayers':players,'malePlayers25':players,'maleEvents':{},'maleEvents25':{}})
 decl(root/'players.js',{'players':women,'players25':women});decl(root/'events.js',{'events':{},'events25':{}})
 for path,roster in [('men/2025/matches',players),('men/2026/matches',players),('2025/matches',women),('matches',women)]:
  p=root/path;p.mkdir(parents=True);(p/'0.json').write_text(json.dumps({str(x['id']):{'rows':[],'monthly':[]} for x in roster}))
 p=root/'daily/dates';p.mkdir(parents=True)
 row=['te-123','14:00','event','one','two','completed',2,'4-6 6-7(5)',[2,3],'F','singles','Thailand',today,[1,2],[], 'men']
 data={'date':today,'players':{'one':{'name':'One','url':players[0]['profileUrl']},'two':{'name':'Two','url':players[1]['profileUrl']}},'events':{'event':{'title':'Example','gender':'men','surface':'HARD','url':'https://example.test/tournament'}},'matches':[row,[*row[:5],'scheduled',None,*row[7:]]]}
 (p/(today+'.json.gz')).write_bytes(gzip.compress(json.dumps(data).encode()))
 sync.__globals__['DIST']=root
 assert sync()['men']==2
 history=json.loads((root/'men/2026/matches/0.json').read_text());a=history['1']['rows'][0];b=history['2']['rows'][0]
 assert a[7]==0 and b[7]==1 and a[8]==b[8]=='6-4 7-6(5)'
 assert a[20]['player']==2 and b[20]['player']==3
 assert sync()=={}
 second=list(row);second[0]='te-124';data['matches'].append(second);(p/(today+'.json.gz')).write_bytes(gzip.compress(json.dumps(data).encode()))
 assert sync()['men']==2, 'Different source match IDs must remain distinct even with identical players, date and score'
 assert sync()=={}
 print('Completed-history synchronization: verified result only, A/B odds, score perspective, tiebreak preservation, and idempotence passed')
