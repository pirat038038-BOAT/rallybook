"""Offline checks for new daily-only sports; no network."""
import datetime as dt,gzip,json,pathlib,runpy,tempfile
ROOT=pathlib.Path(__file__).resolve().parents[1]
M=runpy.run_path(str(ROOT/'scripts/refresh-extra-sports.py'))
checked='2026-11-27T19:00:00+07:00'
assert set(M['ALL'])=={'baseball','hockey','americanfootball','futsal','beachvolleyball','snooker','tabletennis'}
league={'name':'Test competition','slug':'test','country':{'name':'Test Country'}}
event={'id':123,'teams':[{'id':1,'name':'A'},{'id':2,'name':'B'}],'matchDate':'2026-11-26T18:00:00Z','status':{'name':'finished'},'isFinished':True,'resultScore':'3:2','winner':1,'slug':'test-fixture'}
for sport in M['SLUGS']:
 row=M['normalize'](event,league,sport,checked)
 assert row['id']=='scores24-'+sport+'-123'
 assert row['date']=='2026-11-27' and row['time']=='01:00'
 assert row['score']==['3','2'] and row['winner']==1 and row['status']=='completed'
 assert row['discipline']==('singles' if sport=='snooker' else '' if sport=='tabletennis' else 'teams')
 assert row['prices']==[None,None]
 assert M['merge']([row],[{**row,'status':'scheduled','score':[None,None]}])==[row]
 conflict=M['merge']([row],[{**row,'score':['2','3'],'winner':2}])[0]
 assert conflict['sourceConflicts'] and conflict['winner'] is None
 tied=M['normalize']({**event,'resultScore':'2:2','winner':None},league,'futsal',checked)
 assert tied['status']=='completed' and tied['winner']=='draw'
for kind in ('singles','doubles','teams'):
 row=M['normalize']({**event,'type':kind},league,'tabletennis',checked)
 assert row['discipline']==kind
# Missing fields are recovered only from the same ordered fixture identity.
prior=M['normalize']({**event,'type':'singles'},league,'tabletennis',checked)
prior.update(status='scheduled',statusDetail='scheduled',score=[None,None],winner=None,gender='women')
later='2026-11-27T20:00:00+07:00'
fresh={**prior,'competition':'ยังไม่ยืนยันรายการ','country':'','gender':'','discipline':'','checkedAt':later}
recovered=M['merge']([prior],[fresh])[0]
assert all(recovered[k]==prior[k] for k in ('competition','country','gender','discipline'))
assert recovered['recoveredMetadata']['country']=={'source':prior['source'],'checkedAt':checked}
assert recovered['checkedAt']==later
again=M['merge']([recovered],[fresh])[0]
assert again['recoveredMetadata']['country']['checkedAt']==checked
assert M['merge']([prior],[{**fresh,'aId':prior['bId'],'bId':prior['aId']}])==[prior]
changed=M['merge']([prior],[{**fresh,'competition':'Other competition'}])[0]
assert changed['country']=='' and changed['gender']==''
assert M['column_gaps']([recovered])['country']=={'eligible':1,'missing':0,'recovered':1}
assert M['column_gaps']([fresh])['country']['missing']==1
assert M['column_gaps']([fresh])['finalScore']['eligible']==0
assert M['column_gaps']([])['country']['eligible']==0
assert M['column_gaps']([{**fresh,'status':'completed'}])['finalScore']['missing']==1
assert recovered['prices']==[None,None]
# Source-reported finished but unconfirmed is a result gap, not a scheduled fixture.
assert M['column_gaps']([{**fresh,'status':'unconfirmed','statusDetail':'finished'}])['finalScore']=={'eligible':1,'missing':1,'recovered':0}
assert M['column_gaps']([{**fresh,'status':'scheduled','statusDetail':'scheduled'}])['finalScore']['eligible']==0
assert M['column_gaps']([{**fresh,'status':'completed','score':['2','1'],'sourceConflicts':[{}]}])['finalScore']['missing']==1
assert M['column_gaps']([{**fresh,'status':'completed','score':['2','1'],'sourceConflicts':[]}])['finalScore']['missing']==0
for bad_time in ('24:00','12:60','TBD','9:00',None):
 assert M['column_gaps']([{**fresh,'time':bad_time}])['time']['missing']==1
assert M['column_gaps']([{**fresh,'time':'00:00'}])['time']['missing']==0
assert M['column_gaps']([{**fresh,'time':'TBD','recoveredMetadata':{'time':{}}}])['time']['recovered']==0
# Separate fixtures can provide the league country, but never when the
# league identity differs or sources disagree.
donor=M['normalize']({**event,'id':124,'type':'singles'},league,'tabletennis',checked)
target={**prior,'country':''}
result=M['recover_league_countries']([dict(target)],[donor])[0]
assert result['country']=='Test Country'
assert result['recoveredMetadata']['country']['basis']=='same_provider_league'
assert result['recoveredMetadata']['country']['checkedAt']==checked
assert M['recover_league_countries']([dict(target)],[donor,{**donor,'country':'Different Country'}])[0]['country']==''
assert M['recover_league_countries']([dict(target)],[{**donor,'sourceContexts':[]}])[0]['country']==''
assert M['recover_league_countries']([dict(target)],[{**donor,'countryBasis':'venue'}])[0]['country']==''
assert M['recover_league_countries']([dict(target)],[{**donor,'sourceConflicts':[{}]}])[0]['country']==''
assert M['recover_league_countries']([dict(target)],[{**donor,'recoveredMetadata':{'country':{}}}])[0]['country']==''
# Require both actual source-day segments for each Bangkok date.
day=dt.date(2026,11,27)
assert [d.isoformat() for d in M['source_day_plan'](day)]==['2026-11-27','2026-11-26','2026-11-28','2026-11-25']
reports=[{'date':'2026-11-27','status':'ok'},{'date':'2026-11-26','status':'ok'}]
assert M['source_day_status'](day,reports,[])==('ok',[])
assert M['source_day_status'](day,reports[:1],[])==('partial',['2026-11-26'])
assert M['source_day_status'](day,[{'date':'2026-11-28','status':'ok'}],[])==('unavailable',['2026-11-26','2026-11-27'])
assert M['source_day_status'](day,[],[row])==('partial',['2026-11-26','2026-11-27'])
assert M['source_day_status'](day,[{'date':'2026-11-26','status':'partial'}],[])==('partial',['2026-11-26','2026-11-27'])
with tempfile.TemporaryDirectory() as d:
 p=pathlib.Path(d)/'test.json.gz';M['save'](p,{'matches':[row]});assert M['read'](p,{})=={'matches':[row]}
print('PASS extra sports: seven categories, source ID, Bangkok rollover, finished scores, discipline, no invented odds, result retention and conflict handling')
