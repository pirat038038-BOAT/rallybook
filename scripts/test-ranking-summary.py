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

# Cross-provider history must not turn first observed B ranks into B returns.
key='men-singles'
days=['2026-11-16','2026-11-23','2026-11-30','2026-12-07']
a,b=key+'a',key+'b'
m['weeks']=days
for k in keys:
 types[k]['expected']=days
 for i,d in enumerate(days):
  p=k+d
  types[k]['publications'][d]={'path':p,'count':1,'date':d}
  docs[p]={'complete':True,'date':d,'provider':'A' if i==0 else 'B','players':{k+('a' if i in (0,3) else 'b'):{'rank':5}}}
r=f(m,docs.__getitem__)['types'][key]['weeks']
assert r[-1]['entries']==1 and r[-1]['returns']==0
docs[key+days[0]]['provider']='B'
r=f(m,docs.__getitem__)['types'][key]['weeks']
assert r[-1]['returns']==1 and r[-1]['entries']==0
for malformed in (-1,True,'5',9007199254740992):
 docs[key+days[-1]]['players'][a]={'rank':malformed}
 r=f(m,docs.__getitem__)['types'][key]['weeks']
 assert r[-1]['eventStatus']=='unknown' and r[-1]['dropouts'] is None
docs[key+days[-1]]['players'][a]={}
assert f(m,docs.__getitem__)['types'][key]['weeks'][-1]['eventStatus']=='unknown'
docs[key+days[-1]]['players'][a]={'rank':5}
types[key]['publications'][days[-1]]['date']=days[-2]
assert f(m,docs.__getitem__)['types'][key]['weeks'][-1]['eventStatus']=='unknown'
print('Provider-specific returns, malformed ranks and manifest date mismatch checks passed')


# Positive-only evidence confirms a prior observed rank, never an absence.
types[key]['publications'][days[-1]]['date']=days[-1]
docs[key+days[0]]['positiveOnly']=True
docs[key+days[0]]['complete']=False
r=f(m,docs.__getitem__)['types'][key]['weeks']
assert r[0]['dropouts'] is None and r[1]['dropouts'] is None
assert r[-1]['returns']==1 and r[-1]['entries']==0
docs[key+days[0]]['provider']='A'
r=f(m,docs.__getitem__)['types'][key]['weeks']
assert r[-1]['returns']==0 and r[-1]['entries']==1
docs[key+days[0]]['provider']='B'
docs[key+days[0]]['date']=days[1]
r=f(m,docs.__getitem__)['types'][key]['weeks']
assert r[-1]['returns']==0
print('Positive-only rank evidence: return classification, absence guard and source/date validation passed')
