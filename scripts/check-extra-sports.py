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
with tempfile.TemporaryDirectory() as d:
 p=pathlib.Path(d)/'test.json.gz';M['save'](p,{'matches':[row]});assert M['read'](p,{})=={'matches':[row]}
print('PASS extra sports: seven categories, source ID, Bangkok rollover, finished scores, discipline, no invented odds, result retention and conflict handling')
