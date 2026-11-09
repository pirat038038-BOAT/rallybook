import pathlib,runpy,copy
m=runpy.run_path(str(pathlib.Path(__file__).with_name('verify-terminal-scores.py')));verify=m['verify'];base='https://www.tennisexplorer.com'
body='''<h1>A - B</h1><div>09.11.2026, <a href="/australian-open/2026/atp-men/">Australian Open</a>, Qualification - 1. round, hard</div><table class="gDetail"><tr><th class="plName"><a href="/player/a">A</a></th><td class="gScore">2 : 0<span>(6-4, 6-3)</span></td><th class="plName"><a href="/player/b">B</a></th></tr></table>'''
job={'id':'te-42','source':base+'/match-detail/?id=42','sourceDate':'2026-11-09','event':{'title':'Australian Open','gender':'men','url':base+'/australian-open/2026/atp-men/','level':'Grand Slam'},'discipline':'singles','round':None,'score':'6-4 6-3','players':[{'url':base+'/player/a/'},{'url':base+'/player/b/'}]}
result=verify(body,job);assert result['winner']==1 and result['round']=='Q1' and result['bestOf']==3
reverse=copy.deepcopy(job);reverse['players'].reverse();reverse['score']='4-6 3-6';assert verify(body,reverse)['winner']==2
for document,record in [(body.replace('Qualification - 1. round','Main draw'),job),(body.replace('/player/a','/player/other'),job),(body,{**job,'sourceDate':'2026-11-10'}),(body,{**job,'score':'6-2 6-3'})]:
 try:verify(document,record)
 except ValueError:pass
 else:raise AssertionError('Invalid or inconsistent primary evidence must be rejected')
print('Primary terminal-score verification: qualifying format, A/B order, identity/date/score matching and main-draw incomplete-score rejection passed')
