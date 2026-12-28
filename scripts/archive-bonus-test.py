"""Offline regression checks for the additional free season feeds."""
from collections import Counter,defaultdict
from pathlib import Path
import runpy
from datetime import datetime,timezone
HERE=Path(__file__).resolve().parent
d=runpy.run_path(str(HERE/'stage-seasons.py'))
b=runpy.run_path(str(HERE/'archive-bonus.py'))
h=d['backfill']
base=h['grab']('register.json')
d['archives']['FILES'].clear()  # exclude unrelated price archives from this isolated test
for code in ('FB','BB','VB'):
    records,meta,linked=defaultdict(list),{},[]
    rows=h['grab']('bonus-games-'+code+'.json.gz',[])
    boards=h['grab']('bonus-tables-'+code+'.json.gz',[])
    expected={v['ref'] for v in rows+boards}
    initial={v['ref'] for key in ('new','tables') for v in h['grab'](key+'-'+code+'.json.gz',[])}
    assert not expected.intersection(initial)
    pending=[base[ref] for ref in expected]
    changes=Counter()
    tables=d['archives']['process'](code,meta,records,pending,linked,changes,datetime.now(timezone.utc),d)
    print(code,len(linked),'newly linked',len(tables),'tables',sum(len(x) for x in records.values()),'games',Counter('games' if v['added'] else v.get('partial','tables') for v in linked))
    assert not pending and len(linked)==len(expected)
    assert sum(len(rs) for rs in records.values())==len(rows)
    assert len(tables)==len(boards)
    for uid,board in tables.items():
        if board.get('partial'):
            assert board['partial']==meta[uid]['partial']=='podium' and not records[uid]
            assert len(board['groups'])==1
            a,z=board['groups'][0]['rows']
            assert a[0]==1 and z[0]==2 and a[1]!=z[1]
            assert not any(a[2:]+z[2:])
    assert b['merge'](rows,boards,rows,boards)==(rows,boards)
