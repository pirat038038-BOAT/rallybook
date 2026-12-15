"""Offline regression for native player statistics recovery and retention."""
import copy
import datetime as dt
import runpy
import tempfile
from pathlib import Path

P=runpy.run_path(str(Path(__file__).with_name('api-basketball-player-statistics.py')))
now=dt.datetime.fromisoformat('2026-12-15T04:00:00+00:00')
row={'provider':'API-Basketball','source':P['SOURCE'],'id':'api-basketball-123','sourceMatchId':'123','date':'2026-12-14','start':'2026-12-14T10:00:00+00:00','leagueId':'12','season':'2026-2027','aId':1,'bId':2,'status':'completed','score':[50,45],'winner':1}
raw=[]
for tid,pts in ((1,10),(2,9)):
    for i in range(5):
        pid=tid*100+i
        raw.append({'game':{'id':123},'team':{'id':tid},'player':{'id':pid,'name':str(pid)},'type':'starters','minutes':'20:00','points':pts})
new=copy.deepcopy(raw)
new[0].update(assists=0,rebounds={'total':3})
old=P['normalize'](row,raw,now)
fresh=P['normalize'](row,new,now)
assert P['missing_stats'](old,row)==60
assert P['missing_stats'](fresh,row)==58
assert P['strict_extension'](old,fresh,row)
assert not P['strict_extension'](fresh,old,row)
assert not P['strict_extension'](old,old,row)
reordered=copy.deepcopy(fresh)
reordered[0]['players'].reverse()
assert P['strict_extension'](old,reordered,row)
changed=copy.deepcopy(fresh);changed[0]['players'][0]['stats']['PTS']+=1
assert not P['strict_extension'](old,changed,row)
changed=copy.deepcopy(fresh);changed[0]['players'][0]['stats']['MIN']='21:00';changed[0]['players'][0]['stats']['seconds']=1260
assert not P['strict_extension'](old,changed,row)
with tempfile.TemporaryDirectory() as tmp:
    dist=Path(tmp)
    path=P['path'](dist,row['date'],row['sourceMatchId'])
    assert P['store'](dist,row,raw,now)['status']=='ok'
    prior=P['L']['safe_read'](path)
    later=now+dt.timedelta(hours=1)
    assert P['store'](dist,row,new,later)['status']=='ok'
    updated=P['L']['safe_read'](path)
    assert updated['teams'][0]['players'][0]['stats']['AST']==0
    assert updated['checkedAt']!=prior['checkedAt']
    assert P['store'](dist,row,raw,later+dt.timedelta(hours=1))['status']=='verified_retained'
    assert P['L']['safe_read'](path)['checkedAt']==updated['checkedAt']
    denied=later+dt.timedelta(hours=2)
    assert P['store'](dist,row,[],denied,denied=True)['status']=='verified_retained'
    retained=P['L']['safe_read'](path)
    assert retained['teams']==updated['teams'] and retained['checkedAt']==updated['checkedAt']
    assert retained['lastAttemptStatus']=='plan_restricted'
    assert P['endpoint_pause'](dist,denied+dt.timedelta(hours=1))
    assert not P['endpoint_pause'](dist,denied+dt.timedelta(days=8))
print('PASS native player repair, identity, score reconciliation and plan-denial retention')
