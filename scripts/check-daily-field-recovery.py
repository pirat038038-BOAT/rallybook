import datetime as dt,pathlib,runpy,copy
M=runpy.run_path(str(pathlib.Path(__file__).with_name('recover-daily-fields.py')))
now=dt.datetime(2026,11,30,12,tzinfo=dt.timezone.utc);today='2026-11-30'
event='https://www.tennisexplorer.com/atp/test/2026/'
player='https://www.tennisexplorer.com/player/alpha/'
row=['te-1','20:00','e','a','b','scheduled',None,'',[None,None],None,'singles','Thailand',today,[],[],None,{}]
doc={'date':today,'matches':[row],'events':{'e':{'url':event,'surface':'CLAY'}},'players':{'a':{'url':player},'b':{}}}
calls=[]
def fetch(url,kind):
 calls.append((url,kind))
 if kind=='event':return {'url':url,'source':url,'surface':'HARD','prize':25000,'currency':'USD','rounds':{'te-1':'R16'}}
 return {'url':url,'birthDate':'2001-01-01','countryName':'THA','rank':123}
state={}
report=M['recover']([doc],today,state,fetch,now)
assert report['attempted']==2 and doc['events']['e']['surface']=='CLAY'
assert doc['events']['e']['prize']==25000 and row[9]=='R16' and row[16]['roundSource']==event
assert doc['players']['a']['rank']==123 and row[13]==[]
assert M['recover']([doc],today,state,fetch,now+dt.timedelta(hours=1))['attempted']==0
assert not M['safe_url']('https://www.tennisexplorer.com.evil.test/player/a/','player')
assert not M['safe_url']('https://www.tennisexplorer.com/player/a/?x=1','player')
d=copy.deepcopy(doc);d['events']['e']['prize']=None;d['players']['a'].pop('birthDate')
def blocked(url,kind):return {'url':url,'error':'rate limit','httpStatus':429,'retryAfter':'7200'}
state={}
result=M['recover']([d],today,state,blocked,now)
assert result['attempted']==1 and result['pausedUntil']==(now+dt.timedelta(hours=2)).isoformat()
assert M['recover']([d],today,state,fetch,now+dt.timedelta(hours=1))['attempted']==0
print('PASS: targeted metadata, missing-only updates, exact round, current rank only, request bounds and cooldown')
