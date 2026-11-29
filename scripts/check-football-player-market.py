import pathlib,runpy
F=runpy.run_path(str(pathlib.Path(__file__).with_name('import-football-player-market.py')))
key='ESPN|football|men||123'
doc={'publicationApproved':True,'checkedAt':'2026-11-29T00:00:00Z','mappings':[{'apiFootballId':7,'playerKey':key}],
'transferResponse':{'errors':[],'response':[{'player':{'id':7},'transfers':[{'date':'2026-07-01','type':'€45M','teams':{'out':{'id':1,'name':'A'},'in':{'id':2,'name':'B'}}}]},{'player':{'id':8},'transfers':[]}]},
'profiles':[{'playerKey':key,'provider':'Approved export','source':'https://example.com/profile','checkedAt':'2026-11-29T00:00:00Z','currentClub':{'id':2,'name':'B','asOf':'2026-11-29'},'marketValues':[{'date':'2026-10-01','amount':50000000,'currency':'EUR'}]}]}
p=F['build'](doc)['players'][key]
assert p['transfers'][0]['fee']['amount']==45000000
assert p['marketValues'][0]['amount']==50000000 and p['currentClub']['name']=='B'
assert F['fee']('Free')['amount']==0 and F['fee']('Loan')['amount'] is None
assert F['fee']('N/A')['amount'] is None and F['fee']('$10M')['currency'] is None
for invalid in [{**doc,'publicationApproved':False},{**doc,'mappings':doc['mappings']+[{'apiFootballId':7,'playerKey':'ESPN|football|men||456'}]}]:
    try:F['build'](invalid)
    except ValueError:pass
    else:raise AssertionError('unsafe import accepted')
previous=F['build'](doc)
F['preserve_history'](previous,F['build'](doc))
for field in ('transfers','marketValues','currentClub'):
    updated=F['build'](doc)
    updated['players'][key][field]=None if field=='currentClub' else []
    try:F['preserve_history'](previous,updated)
    except ValueError:pass
    else:raise AssertionError('historical evidence lost: '+field)
print('PASS: explicit identity, approval, dated valuations, fee semantics and non-destructive import')
