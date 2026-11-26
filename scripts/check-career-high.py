import runpy,pathlib,json
M=runpy.run_path(str(pathlib.Path(__file__).with_name('refresh-career-high.py')))
def body(pid,rank,date):
 return '<script type="application/ld+json">'+json.dumps({'@type':'Person','@id':f'https://www.wtatennis.com/players/{pid}/name','url':f'https://www.wtatennis.com/players/{pid}/name','name':'Test'})+'</script><div data-player-stats=\''+json.dumps({'career':{'singles':{'rank':rank,'highRankDate':date}}})+'\'></div>'
a=M['parse'](body(1,4,'28 Oct 24'),1);assert a['records']['singles']['date']=='2024-10-28'
assert M['parse'](body(1,4,'unknown'),1)['records']['singles']['date'] is None
for args in [(body(1,4,'28 Oct 24'),2),(body(1,0,'28 Oct 24'),1)]:
 try:M['parse'](*args);raise AssertionError('Invalid identity/rank accepted')
 except ValueError:pass
print('Career highs: official identity, discipline, date, unknown and zero-rank checks passed')
