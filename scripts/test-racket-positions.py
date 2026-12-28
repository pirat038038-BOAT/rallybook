"""Contract tests with miniature public ranking and fixture packets."""
import gzip,json,runpy
from pathlib import Path
from datetime import datetime
from tempfile import TemporaryDirectory
api=runpy.run_path(str(Path(__file__).with_name('racket-positions.py')))
def save(path,data):
    path.parent.mkdir(exist_ok=True,parents=True)
    path.write_bytes(gzip.compress(json.dumps(data).encode()))
class TestClock(datetime):
    @classmethod
    def now(cls,tz=None):return cls(2026,12,28,12,tzinfo=tz)
api['build'].__globals__['datetime']=TestClock
with TemporaryDirectory() as folder:
    root=Path(folder)/'public'
    api["build"].__globals__["ARCHIVE"]=root/"ranks"
    a,b,c=(api['PREFIX']+i+'/' for i in 'abc')
    players={a:dict(rank=3,name='Alfred King'),b:dict(rank=5,name='Benjamin King'),c:dict(rank=7,name='Alfred King')}
    for day in ('2026-12-21','2026-12-14'):
        save(root/'tennis-net'/(day+'-men-singles.json.gz'),dict(date=day,source='https://tennisexplorer.net/ranking/atp-men/?date='+day,gender='men',discipline='singles',players=players,positiveOnly=True,complete=False,provider='TennisExplorer.net'))
    save(root/'tennis-net'/'2026-12-28.json.gz',dict(matches=[dict(id='match',a='A. King',b='B. King',draw='singles',playerIds=['a','b'])]))
    pack=api['build'](root,'TN')
    lookup=lambda r:api['resolve'](r,0,pack)
    assert lookup(dict(id='match',a='A. King'))==[3,'world','TN-MS','2026-12-21','Rallybook Tennis · TennisExplorer.net','','','',a]
    assert lookup(dict(id='match',a='B. King')) is None
    assert lookup(dict(id='match',a='A. King',sourceConflicts=True)) is None
    assert lookup(dict(a='Alfred King')) is None
    assert lookup(dict(a='B. King')) is None
    assert lookup(dict(a='Benjamin King',gender='women')) is None
    assert lookup(dict(a='King Benjamin'))[0]==5
    assert lookup(dict(id='match',a='A. King',gender='women')) is None
    assert lookup(dict(a='Benjamin King',aId=b,draw='doubles')) is None
    assert lookup(dict(a='Benjamin King',aId=b,league='Mixed Doubles')) is None
    assert lookup(dict(a='Benjamin King',aId=api['PREFIX']+'other/')) is None
    assert lookup(dict(a='Benjamin King',aId=b,gender='women')) is None
    newer={api['PREFIX']+str(n)+'/':[n,'Player Name '+str(n)] for n in range(1,751)}
    newer[b]=[17,'Benjamin King']
    save(root/'ranks'/'TN.json.gz',{'men':{'date':'2026-12-28','players':newer}})
    pack=api['build'](root,'TN')
    assert lookup(dict(id='match',a='A. King')) is None
    assert api['resolve'](dict(id='match',b='B. King'),1,pack)[0]==17
    assert lookup(dict(a='Benjamin King'))[3]=='2026-12-28'
    save(root/'ranking-bios.json.gz',{
        a:dict(name='Alfred King',id='aa',tour='men',rank=2,careerHigh=1),
        b:dict(name='Ben King',id='bb',tour='men',rank=7),
        c:dict(name='Alfred King',id='cc',tour='men')})
    save(root/'center/data/world/TN.json.gz',{'TN-WS':{'2026-12-28':dict(mode='official',source='https://example.org',rows=[[1,'xx','External Only']])}})
    pack=api['build'](root,'TN')
    assert lookup(dict(a='Ben King'))[0]==17
    assert lookup(dict(a='A. King',aId=a)) is None
    assert lookup(dict(a='External Only')) is None
    assert lookup(dict(a='Benjamin King',aId=b,id='match')) is None
    for day in ('2026-12-14','2026-12-29','bad-date'):
        assert not api['current_issue'](day,'2026-12-28')
    save(root/'ranking-bios.json.gz',{a:dict(name='Benjamin King',tour='men',rank=12)})
    pack=api['build'](root,'TN')
    assert lookup(dict(a='Benjamin King')) is None
    assert lookup(dict(a='Benjamin King',aId=b))[0]==17
    w=api['PREFIX']+'w/'
    save(root/'official-ranking-history/2026-12-28-women-singles.json.gz',dict(
        date='2026-12-28',gender='women',discipline='singles',provider='WTA Official',
        source='https://api.wtatennis.com/tennis/players/ranked?page=0',
        positiveOnly=True,complete=False,players={w:dict(officialId=123,rank=2,name='Jane Smith')}))
    pack=api['build'](root,'TN')
    assert lookup(dict(a='Jane Smith',aId='wta-123'))==pack['native'][w]
    assert lookup(dict(a='Jane Smith',aId='wta-124')) is None
    assert lookup(dict(a='Jane Smith',gender='men')) is None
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
