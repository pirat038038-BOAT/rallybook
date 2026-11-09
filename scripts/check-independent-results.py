import pathlib,runpy
root=pathlib.Path(__file__).parent
rules=runpy.run_path(str(root/'explorer-data.py'));best=rules['best_of'];module=runpy.run_path(str(root/'reconcile-independent-results.py'));check=module['match_result']
event={'gender':'men','title':'Australian Open','level':'Grand Slam','url':'https://example.test/australian-open'}
assert best(event,'singles','R128')==5 and best(event,'singles','Q3')==3 and best(event,'doubles','F')==3
assert best({**event,'gender':'women'},'singles','F')==3
row=[None]*22;row[4]='Q3';row[8]='6-4 6-3';row[9]='W'
assert check(row,'TennisMyLife','men',event)=='completed'
row[4]='R128';assert check(row,'TennisMyLife','men',event) is None
row[8]='6-4 2-0 RET';row[9]='R';assert check(row,'TennisMyLife','men',event)=='retired'
assert check(row,'TennisExplorer','men',event) is None
row[9]='W';assert check(row,'TennisMyLife','men',event) is None
body='''<h2>09. 11. 2026</h2><table class="result"><tbody><tr class="head"><td><a href="/australian-open/2026/atp-men/">Australian Open</a></td></tr><tr id="r1"><td class="time">12:00</td><td class="round">Q3</td><td class="t-name"><a href="/player/a/">Player A</a></td><td class="result">2</td><td class="score">6</td><td class="score">6</td><td><a href="/match-detail/?id=42">info</a></td></tr><tr id="r1b"><td class="t-name"><a href="/player/b/">Player B</a></td><td class="result">0</td><td class="score">4</td><td class="score">3</td></tr></tbody></table>'''
assert rules['parse_page'](body,'2026-11-09')[0]['status']=='completed'
assert rules['parse_page'](body.replace('>Q3<','>R128<'),'2026-11-09')[0]['status']=='unconfirmed'
print('Grand Slam qualifying/main-draw format, doubles format, explicit independent retirement, circular evidence rejection and partial-score preservation passed')

refresh=runpy.run_path(str(root/'refresh-daily.py'));base='https://www.tennisexplorer.com'
prior=['te-42',None,'australian-open/2026/atp-men','player/a','player/b','completed',1,'6-4 6-3',[], 'Q3','singles','Thailand','2026-11-09']
record={'round':None,'sourceDate':'2026-11-09','tournament':{**event,'url':base+'/australian-open/2026/atp-men/'},'players':[{'url':base+'/player/a/'},{'url':base+'/player/b/'}],'status':'unconfirmed','resultSummary':['2','0'],'setScores':[[6,4],[6,3]],'discipline':'singles','evidence':{}}
refresh['restore_verified_round'](record,prior);assert record['round']=='Q3' and record['status']=='completed' and record['winner']==1
print('Refresh preserves previously verified qualification context without substituting a cached winner')
