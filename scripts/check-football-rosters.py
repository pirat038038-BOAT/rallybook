"""Offline football roster queue and identity regression; no network."""
import runpy,pathlib
F=runpy.run_path(str(pathlib.Path(__file__).with_name('refresh-football-rosters.py')))
def row(i,gender='men'):
    return {'teamId':str(i),'teamKey':f'ESPN|football|{gender}||{i}','name':f'Team {i}'}
table={'key':'ESPN|soccer/eng.1|2026','provider':'ESPN','rows':[row(i) for i in range(1,25)]}
jobs,ambiguous=F['collect_jobs']([table,{**table,'rows':[row(1,'women'),row(0),row(2)]}])
assert len(jobs)==23 and ambiguous==1 and 'soccer/eng.1|1' not in jobs
old={'teams':{},'attempts':{}}
for i in range(2,8):
    k=f'soccer/eng.1|{i}'
    old['teams'][k]={'feed':'soccer/eng.1','teamId':str(i),'players':[{'id':'10'}]}
selected=F['select_jobs'](jobs,old)
assert len(selected)==16 and len(set(selected))==16
assert sum(k in old['teams'] for k in selected)==4
assert len(F['select_jobs'](jobs,old,100))==16
assert F['select_jobs']({},old)==[]
payload={'team':{'id':'2'},'athletes':[{'items':[{'id':'11','displayName':'Player','position':None},{'id':'0','displayName':'Invalid'}]}]}
record=F['normalize_roster'](payload,'soccer/eng.1','2','Team 2','source','time')
assert len(record['players'])==1 and record['players'][0]['id']=='11'
for bad in [{**payload,'team':{'id':'3'}},{**payload,'athletes':[{'items':[{'id':'11','displayName':'A'},{'id':'11','displayName':'B'}]}]}]:
    try:F['normalize_roster'](bad,'soccer/eng.1','2','Team 2','source','time')
    except ValueError:pass
    else:raise AssertionError('accepted mismatched or duplicate identity')
report=F['coverage'](jobs,old,ambiguous,selected,5,'time')
assert (report['eligibleTeams'],report['verifiedTeams'],report['missingTeams'],report['failed'])==(23,6,17,11)
print('PASS: scoped roster identities, missing-team priority, refresh fairness, request cap and coverage')
