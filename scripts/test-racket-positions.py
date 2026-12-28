"""Contract tests with miniature public ranking and fixture packets."""
import gzip,json,runpy
from pathlib import Path
from datetime import date
from tempfile import TemporaryDirectory
api=runpy.run_path(str(Path(__file__).with_name('racket-positions.py')))
def save(path,data):
    path.parent.mkdir(exist_ok=True,parents=True)
    path.write_bytes(gzip.compress(json.dumps(data).encode()))
with TemporaryDirectory() as folder:
    root=Path(folder)
    api["build"].__globals__["ARCHIVE"]=root/"ranks"
    a,b,c=(api['PREFIX']+i+'/' for i in 'abc')
    players={a:dict(rank=3,name='Alfred King'),b:dict(rank=5,name='Benjamin King'),c:dict(rank=7,name='Alfred King')}
    for day in ('2026-12-21','2026-12-14'):
        save(root/'tennis-net'/(day+'-men-singles.json.gz'),dict(date=day,source='https://tennisexplorer.net/ranking/atp-men/?date='+day,gender='men',discipline='singles',players=players))
    save(root/'tennis-net'/(date.today().isoformat()+'.json.gz'),dict(matches=[dict(id='match',a='A. King',b='B. King',draw='singles',playerIds=['a','b'])]))
    pack=api['build'](root,'TN')
    lookup=lambda r:api['resolve'](r,0,pack)
    assert lookup(dict(id='match',a='A. King'))==[3,'world','TN-MS','2026-12-21','TennisExplorer.net','','','',a]
    assert lookup(dict(id='match',a='B. King')) is None
    assert lookup(dict(id='match',a='A. King',sourceConflicts=True)) is None
    assert lookup(dict(a='Alfred King')) is None
    assert lookup(dict(a='B. King')) is None
    assert lookup(dict(a='Benjamin King',gender='women')) is None
    assert lookup(dict(a='King Benjamin'))[0]==5
    newer={api['PREFIX']+str(n)+'/':[n,'Player Name '+str(n)] for n in range(1,751)}
    newer[b]=[17,'Benjamin King']
    save(root/'ranks'/'TN.json.gz',{'men':{'date':date.today().isoformat(),'players':newer}})
    pack=api['build'](root,'TN')
    assert lookup(dict(id='match',a='A. King')) is None
    assert api['resolve'](dict(id='match',b='B. King'),1,pack)[0]==17
    assert lookup(dict(a='Benjamin King'))[3]==date.today().isoformat()
    save(root/'center/data/world/BD.json.gz',{'BD-WS':{'2026-12-22':dict(mode='wiki',rows=[[1,'X|Ava Park','Ava Park',500,'X']])}})
    pack=api['build'](root,'BD')
    assert lookup(dict(a='Ava Park'))[4]=='BWF · Wikipedia'
    save(root/'ranks'/'BD.json.gz',{'BD-MD':{'2026-12-22':dict(mode='official',rows=[[3,'bwf-101+102','Hong Wei / Lee Jian Xin',200,'X']])}})
    pack=api['build'](root,'BD')
    assert lookup(dict(a='Hong Wei/Lee Jianxin'))[0]==3
    assert lookup(dict(a='Lee Jian Xin/Hong Wei'))[0]==3
    assert lookup(dict(a='Hong Wei')) is None
    assert lookup(dict(a='Hong Wei/Wrong Partner')) is None
print('PASS: dated racket rankings, namesakes, gender, stable IDs, and source labels')
