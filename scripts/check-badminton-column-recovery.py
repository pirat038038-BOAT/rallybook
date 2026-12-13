"""Offline regression for the actual collector's badminton slot ordering."""
import ast
import datetime as dt
import gzip
import json
import pathlib
import runpy
import tempfile
from collections import Counter

ROOT=pathlib.Path(__file__).resolve().parents[1]
source=ROOT/'scripts/refresh-sports-daily.py'
tree=ast.parse(source.read_text(encoding='utf-8'))
node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='badminton_column_recovery_order')
def read(path):
    with gzip.open(path,'rt',encoding='utf-8') as f:return json.load(f)
ns=dict(ROOT=ROOT,dt=dt,runpy=runpy,read=read)
exec(compile(ast.Module(body=[node],type_ignores=[]),str(source),'exec'),ns)
order=ns[node.name]
today=dt.date(2026,12,13)
now=dt.datetime(2026,12,13,12,tzinfo=dt.timezone(dt.timedelta(hours=7)))
def job(offset,sport='badminton',provider='scores24'):
    return (provider,sport,None,None,today+dt.timedelta(days=offset))
jobs=[job(0),job(-1),job(-1,'football'),job(1),job(2),job(-2,provider='beta')]
with tempfile.TemporaryDirectory() as td:
    folder=pathlib.Path(td)
    def save(offset,n):
        day=today+dt.timedelta(days=offset)
        rows=[dict(id=str(i),date=day.isoformat(),provider='Scores24',aId='a'+str(i),bId='b'+str(i),a='Alpha',b='Beta',start=day.isoformat()+'T20:00:00+07:00',status='scheduled') for i in range(n)]
        with gzip.open(folder/(day.isoformat()+'.json.gz'),'wt',encoding='utf-8') as f:
            json.dump(dict(sport='badminton',date=day.isoformat(),matches=rows),f)
    save(-1,1)
    save(2,10)
    result,report=order(jobs,today,folder,now)
    assert Counter(result)==Counter(jobs)
    assert all(result[i]==jobs[i] for i in (0,2,3,5))
    assert result[1]==jobs[4] and result[4]==jobs[1],report
    assert report['active'] and report['targetPct']==90
    assert order([jobs[0]],today,folder,now)[0]==[jobs[0]]
print('PASS: actual collector syntax, coverage-based priority, unchanged request count and protected slots')
