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
    def save(offset,n,status='scheduled',connection='ok',stamp=None,source_health=True,retained=False):
        day=today+dt.timedelta(days=offset)
        rows=[dict(id=str(i),date=day.isoformat(),provider='Scores24',aId='a'+str(i),bId='b'+str(i),a='Alpha',b='Beta',start=day.isoformat()+'T20:00:00+07:00',status=status) for i in range(n)]
        with gzip.open(folder/(day.isoformat()+'.json.gz'),'wt',encoding='utf-8') as f:
            health=[dict(provider='Scores24',date=day.isoformat(),scope='board',status='ok',matches=n,
                         checkedAt=(stamp or now).isoformat(),retainedObservation=retained)] if source_health else []
            json.dump(dict(sport='badminton',date=day.isoformat(),matches=rows,attemptedAt=(stamp or now).isoformat(),connectionStatus=connection,sourceHealth=health),f)
    save(-1,1,status='completed')
    save(2,10)
    result,report=order(jobs,today,folder,now)
    assert Counter(result)==Counter(jobs)
    assert all(result[i]==jobs[i] for i in (0,2,3,5))
    assert result[1]==jobs[4] and result[4]==jobs[1],report
    assert report['active'] and report['targetPct']==90
    for day,fields in report['columnShortfallsByField'].items():
        assert sum(fields.values())==report['columnShortfallCells'][day]
        assert all(n>0 for n in fields.values())
        assert not {'rankA','rankB','priceA','priceB','freshVerifiedWinner'}.intersection(fields)
    assert report['columnShortfallsByField']['2026-12-15']['competition']==9
    # Overdue results outrank future gap counts without changing slots.
    save(-1,1)
    result,report=order(jobs,today,folder,now)
    assert result==jobs and report['overdueResultDates']=={'2026-12-12':1}
    # A stale empty future board should be rechecked ahead of ordinary gaps.
    save(-1,10,status='completed')
    save(2,0,stamp=now-dt.timedelta(hours=2))
    result,report=order(jobs,today,folder,now)
    assert result[1]==jobs[4] and report['unverifiedUpcomingDates']==['2026-12-15']
    assert Counter(result)==Counter(jobs)
    assert all(result[i]==jobs[i] for i in (0,2,3,5))
    # A missing snapshot is not evidence of zero demand.
    (folder/'2026-12-15.json.gz').unlink()
    assert order(jobs,today,folder,now)[1]['unverifiedUpcomingDates']==['2026-12-15']
    # A new write with retained-only source evidence is not a fresh board.
    save(2,0,retained=True)
    result,report=order(jobs,today,folder,now)
    assert result[1]==jobs[4] and report['unverifiedUpcomingDates']==['2026-12-15']
    # A missing or corrupt historical board must not be treated as zero demand.
    save(2,10)
    (folder/'2026-12-12.json.gz').unlink()
    result,report=order(jobs,today,folder,now)
    assert result==jobs and report['unknownHistoricalDates']=={'2026-12-12':'missing_or_invalid_board'}
    (folder/'2026-12-12.json.gz').write_bytes(b'not gzip')
    assert order(jobs,today,folder,now)[1]['unknownHistoricalDates']=={'2026-12-12':'missing_or_invalid_board'}
    save(-1,0)
    assert order(jobs,today,folder,now)[1]['unknownHistoricalDates']=={'2026-12-12':'empty_board'}
    # A verified zero-match future observation does not get unknown priority.
    save(2,0)
    assert order(jobs,today,folder,now)[1]['unverifiedUpcomingDates']==[]
    # Missing source observations are distinct from a successful write.
    save(2,0,source_health=False)
    assert order(jobs,today,folder,now)[1]['unverifiedUpcomingDates']==['2026-12-15']
    assert Counter(order(jobs,today,folder,now)[0])==Counter(jobs)
    assert order([jobs[0]],today,folder,now)[0]==[jobs[0]]
print('PASS: actual collector syntax, coverage-based priority, unchanged request count and protected slots')
