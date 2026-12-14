"""Offline V26 checks, no requests or production archive modifications."""
import copy
import datetime as dt
import gzip
import json
import pathlib
import runpy
import tempfile
ROOT=pathlib.Path(__file__).resolve().parents[1]
R=runpy.run_path(str(ROOT/'scripts/recover-basketball-native-columns.py'))
D=runpy.run_path(str(ROOT/'scripts/daily-column-recovery.py'))
now=dt.datetime.fromisoformat('2026-12-14T11:00:00+00:00')
day='2026-12-14'
src='https://www.espn.com/mens-college-basketball/game/_/gameId/123'
row={'id':'espn-basketball-123','date':day,'provider':'ESPN','source':src,'start':day+'T08:00:00Z','checkedAt':day+'T10:00:00Z','aId':'1','bId':'2','a':'A','b':'B','competition':'NCAA Mens Basketball','gender':'men','status':'completed','statusDetail':'Final','score':[80,70],'winner':1,'periodScores':[[40,40],[30,40]],'country':None,'halfScores':None,'sourceContexts':[{'provider':'ESPN','source':src,'feed':'basketball/mens-college-basketball','leagueSlug':'mens-college-basketball','teamIds':['1','2'],'seasonYear':2027,'tableKey':'ESPN|basketball/mens-college-basketball|2027'}]}
board={'sport':'basketball','date':day,'matches':[row]}
out,stats=R['recover'](board,day,now)
assert stats['changedFixtures']==1
assert stats['recoveredFields']=={'country':1,'halfScores':1}
assert out['matches'][0]['country']=='United States'
assert out['matches'][0]['halfScores']==[[40,30],[40,40]]
assert out['matches'][0]['halfScoreBasis']=='reported_halves'
assert board['matches'][0]['halfScores'] is None
assert out['matches'][0]['score']==row['score']
assert out['matches'][0]['checkedAt']==row['checkedAt']
assert R['recover'](out,day,now)[1]['changedFixtures']==0
bad=copy.deepcopy(board);bad['matches'][0]['checkedAt']=day+'T12:00:00Z'
assert R['recover'](bad,day,now)[1]['changedFixtures']==0
bad=copy.deepcopy(board);bad['matches'][0]['sourceConflicts']=True
assert R['recover'](bad,day,now)[1]['changedFixtures']==0
try:
 R['recover']({**board,'matches':[row,row]},day,now)
except ValueError:pass
else:raise AssertionError('duplicate board accepted')
with tempfile.TemporaryDirectory() as folder:
 dist=pathlib.Path(folder);p=dist/'sports-daily'/'basketball'/(day+'.json.gz');p.parent.mkdir(parents=True)
 p.write_bytes(gzip.compress(json.dumps(board).encode()))
 assert not R['run'](dist,day,now)['saved']
 assert R['read'](p)==board
 assert R['run'](dist,day,now,True)['saved']
 assert R['read'](p)==out
# Hour 18 Bangkok: urgency wins. Hour 19: oldest attempt wins.
tomorrow='2026-12-15';today=dt.date.fromisoformat(day)
jobs=[('basketball',day),('basketball',tomorrow)]
docs={('basketball',day):(None,{'matches':[{'id':'near','date':day,'start':day+'T13:00:00Z','status':'scheduled'}]}),
      ('basketball',tomorrow):(None,{'matches':[{'id':'later','date':tomorrow,'start':tomorrow+'T08:00:00Z','status':'scheduled'}]})}
state={'oddsChecks':{'basketball|'+day:{'attemptedAt':day+'T10:30:00Z'}}}
gap=lambda r,s,n:2
assert D['basketball_board_recovery_order'](jobs,docs,today,state,now,gap)[0]==('basketball',day)
assert D['basketball_board_recovery_order'](jobs,docs,today,state,now+dt.timedelta(hours=1),gap)[0]==('basketball',tomorrow)
print('PASS native column recovery and deadline priority')
