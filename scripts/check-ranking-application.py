import pathlib,runpy,tempfile,json,gzip,datetime as dt
from zoneinfo import ZoneInfo
m=runpy.run_path(str(pathlib.Path(__file__).with_name('refresh-historical-rankings.py')));apply=m['apply']
with tempfile.TemporaryDirectory() as folder:
 root=pathlib.Path(folder);out=root/'daily';snap=out/'rankings';snap.mkdir(parents=True);(out/'dates').mkdir()
 today=dt.datetime.now(ZoneInfo('Asia/Bangkok')).date();week=(today-dt.timedelta(days=today.weekday())).isoformat();day=today.isoformat()
 (root/'male-data.js').write_text('const malePlayers='+json.dumps([{'id':1,'explorerUrl':'https://www.tennisexplorer.com/player/a/'},{'id':7,'profileUrl':'https://example.test/unmapped'}])+';\nconst malePlayers25=[];\n');(root/'players.js').write_text('const players=[];\nconst players25=[];\n');(out/'profile-catalog.json').write_text('{"players":{}}')
 def save(p,d):p.write_bytes(gzip.compress(json.dumps(d).encode()))
 a='https://www.tennisexplorer.com/player/a/';w='https://www.tennisexplorer.com/player/w/';b='https://www.tennisexplorer.com/player/b/'
 singles={'date':week,'gender':'men','discipline':'singles','source':'https://example.test/ranking','complete':False,'players':{a:{'rank':4,'name':'Player A','country':'US'}}}
 doubles={'date':week,'gender':'men','discipline':'doubles','source':'https://example.test/doubles','complete':True,'players':{a:{'rank':37,'name':'Player A','country':'US'}}}
 sp=snap/(week+'-men-singles.json.gz');save(sp,singles);save(snap/(week+'-men-doubles.json.gz'),doubles)
 save(snap/(week+'-women-doubles.json.gz'),{**doubles,'gender':'women','players':{w:{'rank':12,'name':'Player W','country':'IT'}}})
 row=['te-1','12:00','e','a','b','completed',1,'6-4 6-4',[2,3],None,'singles','Thailand',day,[None,None],[], 'men']
 team={'url':'https://example.test/team','members':[{'url':a},{'url':b,'gender':'men'}]}
 doc={'date':day,'events':{'e':{'gender':'men'}},'players':{'a':{'url':a},'b':{'url':b},'team':team},'matches':[row,[*row[:3],'team','team',*row[5:10],'doubles',*row[11:]]]}
 doc['events']['mix']={'gender':'men','url':'https://www.tennisexplorer.com/mix/2026/'}
 doc['players']['mixteam']={'url':'https://example.test/mixteam','members':[{'url':a},{'url':w}]}
 doc['matches'].append([*row[:2],'mix','mixteam','mixteam',*row[5:10],'doubles',*row[11:]])
 path=out/'dates'/(day+'.json.gz');save(path,doc)
 history=root/'men/2026/matches';history.mkdir(parents=True)
 old=[day,1,'Event','HARD','F','Unknown',None,1,'6-4 6-4','W',7,False,'no_record','e','O',None,day,None,None,'TennisExplorer',None,None]
 (history/'0.json').write_text(json.dumps({'1':{'rows':[old],'monthly':[]},'7':{'rows':[[*old[:10],1,*old[11:]]],'monthly':[]}}))
 apply.__globals__.update(DIST=root,OUT=out,SNAP=snap);apply()
 result=json.loads(gzip.decompress(path.read_bytes()));assert result['matches'][0][13]==[4,None]
 assert result['events']['mix']['gender']=='mixed';assert result['matches'][2][15]=='mixed';assert [m['matchRank'] for m in result['players']['mixteam']['members']]==[37,12]
 h=json.loads((history/'0.json').read_text());assert h['1']['rows'][0][21][0]==4;assert h['1']['rows'][0][6] is None;assert h['7']['rows'][0][21] is None
 assert result['players']['team']['members'][0]['matchRank']==37;assert result['players']['team']['members'][1]['matchRank']==0
 singles['complete']=True;save(sp,singles);apply();result=json.loads(gzip.decompress(path.read_bytes()));assert result['matches'][0][13]==[4,0]
 print('Dated ranking application: verified ranks, partial-publication unknowns, confirmed absence, and individual doubles members passed')
