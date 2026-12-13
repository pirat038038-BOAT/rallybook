"""Run: python scripts/test-ranking-summary.py"""
import runpy
from pathlib import Path
f=runpy.run_path(str(Path(__file__).with_name('build-ranking-summary.py')))['summarize']
dates=['2026-11-23','2026-11-30','2026-12-07']; keys=['men-singles','women-singles','men-doubles','women-doubles']; docs={}; types={}
for k in keys:
 a,b=k+'a',k+'b'; types[k]={'expected':dates,'publications':{},'players':[a,b], 'exceptionPlayers':[a,b,k+'c']}
 for i,d in enumerate(dates):
  path=k+d; rows={a:{'rank':5}} if i!=1 else {b:{'rank':8}}
  docs[path]={'complete':True,'date':d,'players':rows};types[k]['publications'][d]={'path':path,'count':1}
m={'weeks':dates[1:],'today':'2026-12-13','builtAt':'test','year':2026,'types':types,'mixedPlayers':['men-doublesa','men-doublesb','women-doublesa','women-doublesb']}
r=f(m,docs.__getitem__); a=r['types']['men-singles']
assert a['weeks'][0]['dropouts']==1 and a['weeks'][1]['returns']==1 and a['periods']['year']['uniqueDropouts']==2
assert a['weeks'][0]['unranked']==2
assert r['types']['mixed']['weeks'][0]['dropouts']==2
docs['women-doubles2026-12-07']['positiveOnly']=True
r=f(m,docs.__getitem__)
assert r['types']['mixed']['weeks'][1]['eventStatus']=='partial' and r['types']['mixed']['weeks'][1]['dropouts']==1
assert r['types']['women-doubles']['weeks'][1]['dropouts'] is None
print('Ranking summary fixtures passed')
