"""Retain actual source-observed football standings, grouped by Thai calendar week.
No reconstruction, provider calls, or deletion of historical weeks."""
import datetime as dt
import gzip
import json
import pathlib
import tempfile
from zoneinfo import ZoneInfo

TZ=ZoneInfo('Asia/Bangkok')
SCHEMA=1
MAX_ASSET=25*1024*1024

def stamp(value):
    try:
        t=dt.datetime.fromisoformat(value.replace('Z','+00:00'))
        return t if t.utcoffset() is not None else None
    except (AttributeError,TypeError,ValueError,OverflowError):
        return None

def week(t):
    d=t.astimezone(TZ).date()
    return (d-dt.timedelta(days=d.weekday())).isoformat()

def identity(t):
    return tuple(str(t.get(k) or '') for k in ('key','provider','leagueName','country','source'))

def signature(t):
    # Ignore irrelevant table-level metadata; preserve row evidence and provenance.
    return json.dumps([identity(t),t['rows']],sort_keys=True,ensure_ascii=False,separators=(',',':'))

def valid(t,now):
    if not isinstance(t,dict) or not all(isinstance(t.get(k),str) and t[k].strip() for k in ('key','provider','leagueName','source')):
        return False
    at=stamp(t.get('checkedAt'))
    return bool(at and at<=now and isinstance(t.get('rows'),list) and t['rows'] and all(isinstance(r,dict) and isinstance(r.get('season'),str) and r['season'].strip() for r in t['rows']))

def merge(old,new,week_start,now):
    groups={}
    for t in [*old,*new]:
        if not valid(t,now) or week(stamp(t['checkedAt']))!=week_start:
            continue
        k=identity(t)
        at=stamp(t['checkedAt'])
        prev=groups.get(k)
        if prev is None or at>prev[0]:
            groups[k]=(at,{signature(t):t})
        elif at==prev[0]:
            prev[1].setdefault(signature(t),t)
    # Conflicting latest observations remain distinct, never silently choose one.
    return [t for k in sorted(groups) for _,t in sorted(groups[k][1].items())]

def read(p):
    return json.loads(gzip.decompress(p.read_bytes()))

def write(p,doc):
    raw=gzip.compress(json.dumps(doc,ensure_ascii=False,separators=(',',':'),sort_keys=True).encode(),mtime=0)
    if len(raw)>MAX_ASSET:
        raise ValueError('Weekly standings shard exceeds deployment asset limit')
    if p.exists() and p.read_bytes()==raw:
        return False
    temp=p.with_suffix('.tmp')
    temp.write_bytes(raw)
    temp.replace(p)
    return True

def load_week(p,now):
    d=read(p)
    if d.get('schema')!=SCHEMA or d.get('week')!=p.name.removesuffix('.json.gz') or not isinstance(d.get('tables'),list):
        raise ValueError('Invalid retained weekly shard: '+p.name)
    if any(not valid(t,now) or week(stamp(t['checkedAt']))!=d['week'] for t in d['tables']):
        raise ValueError('Invalid retained observation: '+p.name)
    return d

def capture(root,tables,now=None):
    now=now or dt.datetime.now(dt.timezone.utc)
    if now.utcoffset() is None:
        raise ValueError('Timezone required')
    root=pathlib.Path(root)
    root.mkdir(parents=True,exist_ok=True)
    incoming={}
    for t in tables:
        if valid(t,now):
            incoming.setdefault(week(stamp(t['checkedAt'])),[]).append(t)
    # Validate all existing shards before updating any; never replace unreadable history.
    retained={p.name.removesuffix('.json.gz'):load_week(p,now) for p in sorted(root.glob('????-??-??.json.gz'))}
    changed=0
    for w,rows in sorted(incoming.items()):
        old=retained.get(w,{}).get('tables',[])
        merged=merge(old,rows,w,now)
        doc={'schema':SCHEMA,'week':w,'tables':merged}
        changed+=write(root/(w+'.json.gz'),doc)
        retained[w]=doc
    weeks=[]
    for w,d in sorted(retained.items(),reverse=True):
        counts={}
        for t in d['tables']:
            k=identity(t)
            counts[k]=counts.get(k,0)+1
        weeks.append({'week':w,'tables':len(d['tables']),'identities':len(counts),'conflicts':sum(n>1 for n in counts.values()),'teamRows':sum(len(t['rows']) for t in d['tables'])})
    index={'schema':SCHEMA,'timezone':'Asia/Bangkok','basis':'source_observed_latest_per_week','weeks':weeks}
    write(root/'index.json.gz',index)
    return {'weeks':len(weeks),'changedWeeks':changed,'observations':sum(w['tables'] for w in weeks),'skippedInputs':len(tables)-sum(map(len,incoming.values()))}

def self_test():
    now=dt.datetime.fromisoformat('2026-12-16T12:00:00+00:00')
    t={'key':'ESPN|soccer/eng.1|2026','provider':'ESPN','leagueName':'Test','source':'https://example.com','checkedAt':'2026-12-13T18:00:00Z','rows':[{'season':'2026','rank':1}]}
    assert week(stamp(t['checkedAt']))=='2026-12-14'
    earlier={**t,'checkedAt':'2026-12-12T18:00:00Z'}
    later={**t,'checkedAt':'2026-12-15T18:00:00Z'}
    conflict={**later,'rows':[{'season':'2026','rank':2}]}
    assert merge([t],[later],'2026-12-14',now)==[later]
    assert len(merge([later],[conflict],'2026-12-14',now))==2
    assert merge([later],[later],'2026-12-14',now)==[later]
    assert not valid({**t,'checkedAt':'2027-01-01T00:00:00Z'},now)
    assert not valid({**t,'checkedAt':'2026-12-14T00:00:00'},now)
    with tempfile.TemporaryDirectory() as tmp:
        p=pathlib.Path(tmp)
        assert capture(p,[earlier,t],now)['weeks']==2
        assert capture(p,[later],now)['weeks']==2
        assert read(p/'2026-12-14.json.gz')['tables']==[later]
        assert capture(p,[later],now)['changedWeeks']==0
        assert capture(p,[conflict],now)['observations']==3
        assert read(p/'index.json.gz')['weeks'][0]['conflicts']==1
        (p/'2026-12-07.json.gz').write_bytes(b'broken')
        try:
            capture(p,[later],now)
        except (OSError,ValueError):
            pass
        else:
            raise AssertionError('Corrupt archive must not be overwritten')
        assert (p/'2026-12-07.json.gz').read_bytes()==b'broken'
    print('Weekly standings archive self-test: 14 checks passed')

if __name__=='__main__':
    import sys
    if '--self-test' in sys.argv:
        self_test()
    else:
        root=pathlib.Path(__file__).resolve().parents[1]/'dist/sports-detail/football'
        print(json.dumps(capture(root/'weekly-standings',read(root/'tables.json.gz')['tables'])))
