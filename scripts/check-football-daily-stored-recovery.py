import datetime as d
from pathlib import Path
import runpy
R=runpy.run_path(str(Path(__file__).with_name('recover-football-daily-columns.py')))
F=runpy.run_path(str(Path(__file__).with_name('team-match-form.py')))
now=d.datetime.fromisoformat('2026-12-17T18:00:00+07:00');day='2026-12-17'
native=dict(provider='ESPN',gender='men',aId='11',bId='22',a='Alpha',b='Beta',id='new',date=day,start=day+'T20:00:00+07:00')
old={**native,'id':'prior','date':'2026-12-14','start':'2026-12-14T20:00:00+07:00','status':'completed','winner':1,'score':['2','1'],'checkedAt':'2026-12-14T23:00:00+07:00','source':'https://www.espn.com/soccer/'}
board={'matches':[native]}
h={'sport':'football','matches':[old,{**old,'id':'conflict','score':['0','1']}]}
form={'matches':{}}
n=R['extend_form'](board,form,h,day,now)
assert n=={'wdlSide':2,'wdlMatches':1}
r=form['matches']['new'];assert [v['counts'] for v in r['footballBoundRecentForm']]==[[1,0,0],[0,0,1]]
assert not R['extend_form'](board,form,h,day,now)
for patch in ({'aId':'999'},{'a':'Other','b':'Other'},{'gender':'women'},{'sourceConflicts':[{}]},{'kickoffConfirmed':False}):
    f={'matches':{}}
    n=R['extend_form']({'matches':[{**native,**patch}]},f,h,day,now)
    assert not n if patch!={'aId':'999'} else n['wdlSide']==1
    if patch=={'aId':'999'}:assert f['matches']['new']['footballBoundRecentForm'][0] is None
s={'ids':['11','22'],'start':native['start']};F['retain_football_daily_form'](s,r,day,'new');assert s['footballBoundRecentForm']==r['footballBoundRecentForm']
wrong={**s,'ids':['22','11']};wrong.pop('footballBoundRecentForm');F['retain_football_daily_form'](wrong,r,day,'new');assert 'footballBoundRecentForm' not in wrong
print('PASS missing-only W/D/L, known IDs and names, prior dates, result conflicts, preserved valid bindings')
