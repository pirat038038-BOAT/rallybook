"""Offline replay regression: no live sources, no production writes."""
import copy
import datetime as dt
import pathlib
import runpy
import tempfile
R=runpy.run_path(str(pathlib.Path(__file__).with_name('backfill-basketball-historical-ranks.py')))
day='2026-12-14';now=dt.datetime.fromisoformat('2026-12-15T08:00:00+00:00')
source=R['SOURCE']
row={'id':'api-basketball-123','sourceMatchId':'123','provider':'API-Basketball','source':source,'date':day,'start':day+'T10:00:00+00:00','checkedAt':day+'T13:00:00+00:00','status':'completed','score':[90,80],'winner':1,'aId':1,'bId':2,'a':'A','b':'B','leagueId':'12','season':'2026-2027','country':'Example','competition':'Example League','competitionType':'League'}
board={'sport':'basketball','date':day,'provider':'API-Basketball','source':source,'sourceOnly':True,'checkedAt':row['checkedAt'],'matches':[row]}
priority={'12':('Example',('Example League',),'League')}
def proof(i):
    return {'provider':'API-Basketball','source':source,'basis':'observed_native_standings_before_kickoff','teamId':str(i),'leagueId':'12','league':'12','season':'2026-2027','stage':'Regular','scope':'Regular','group':'A','rank':i,'checkedAt':day+'T08:00:00+00:00'}
pair=[proof(1),proof(2)]
def replay(doc=board,candidates=pair,blocked=(),scopes=priority):
    return R['recover'](None,doc,day,now,set(blocked),scopes,lambda *args:copy.deepcopy(candidates))
out,report=replay()
assert report['proposedRankedSides']==2 and report['beforeRankedSides']==0
assert report['verifiedRecoveredSides']==0 and not report['saved']
assert out['matches'][0]['historicalRanks']==pair and 'historicalRanks' not in row
assert {k:v for k,v in out['matches'][0].items() if k!='historicalRanks'}==row
assert replay(out)[0]==out
partial={**board,'matches':[{**row,'historicalRanks':[pair[0],None]}]}
assert replay(partial)[1]['proposedRankedSides']==2
assert replay(partial,[{**pair[0],'rank':3},pair[1]])[0]==partial
assert replay(candidates=[pair[0],{**pair[1],'group':'B'}])[0]==board
assert replay(candidates=[{**pair[0],'checkedAt':row['start']},pair[1]])[0]==board
assert replay(candidates=[{**pair[0],'checkedAt':'2026-12-12T08:00:00Z'},pair[1]])[0]==board
assert replay(blocked=['123'])[0]==board
assert replay(scopes={})[0]==board
assert replay(candidates=[{**pair[0],'teamId':'999'},pair[1]])[0]==board
try:replay({**board,'matches':[row,row]})
except ValueError:pass
else:raise AssertionError('duplicate accepted')
print('PASS retained historical rank replay: exact scope, no future ranks, preserve prior proof, no unverified persistence')
