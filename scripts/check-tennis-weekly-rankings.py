"""Offline proofs: no credentials, web requests, or writes to the real archive."""
import datetime as dt
import gzip
import json
from pathlib import Path
import runpy
from urllib.error import HTTPError

m = runpy.run_path(str(Path(__file__).with_name('tennis-weekly-rankings.py')))
now = dt.datetime.fromisoformat('2026-12-21T14:30:00+07:00')
encode = m['encode']
day = '2026-12-21'
index = dict(weeks=['2026-12-14'], months=['2026-12'], today='2026-12-16',
             types={'women-'+k:dict(publications={'2026-12-14':{'path':'archive'}},
                                     players=[], expected=['2026-12-14']) for k in m['DISCIPLINES']})
bios = {str(i):dict(nativeId=i, name=f'Player {i}', birthDate='2000-01-01', tour='women') for i in range(1,101)}
bios['3']['birthDate'] = '2000-01-02'
bios['4']['tour'] = 'men'
bios['other'] = bios['8']
bios['10']['name'] = '10 Player'
store = {m['INDEX']:encode(index), m['BIOS']:gzip.compress(encode(bios)), m['MAPPING']:encode({'players':{}})}
def read(path):
    if path not in store:
        raise FileNotFoundError(path)
    return store[path]

def request(kind, page):
    if page:
        return []
    return [dict(player=dict(id=i,fullName=f'Player {i}',firstName='Player',lastName=str(i),dateOfBirth='2000-01-01'),
                 ranking=i,points=230-i,movement=-1,rankedAt=day+'T00:00:00Z') for i in range(1,101)]

def reject(*_):
    raise HTTPError('test',429,'limited',{'Retry-After':'172800'},None)

def forbidden(*_):
    raise AssertionError('Duplicate collection')

assert m['weekly'](read,now-dt.timedelta(hours=1),forbidden)=={}
failed=m['weekly'](read,now,reject)
assert set(failed)=={m['STATE']}
store.update(failed)
assert m['weekly'](read,now+dt.timedelta(days=1),forbidden)=={}
del store[m['STATE']]
assets=m['weekly'](read,now,request)
updated=json.loads(assets[m['INDEX']])
assert updated['weeks'][-1]==day and len(assets)==4
for kind in m['DISCIPLINES']:
    entry=updated['types']['women-'+kind]['publications']
    assert entry['2026-12-14']=={'path':'archive'}
    snap=json.loads(gzip.decompress(assets['dist/'+entry[day]['path']]))
    assert snap['positiveOnly'] and not snap['complete'] and len(snap['players'])==97
    assert snap['discipline']==kind and snap['players']['10']['rank']==10
    assert not {'3','4','8'} & snap['players'].keys()
    assert not m['append_release'](updated,snap,now,read)
store.update(assets)
assert m['weekly'](read,now+dt.timedelta(days=2),forbidden)=={}
for patch in [{'ranking':0},{'rankedAt':'2026-12-14T00:00:00Z'},{'rankedAt':'2026-12-22T00:00:00Z'},{'player':{'id':1}}]:
    rows=request('singles',0)
    rows[1].update(patch)
    try:
        m['snapshot']('singles',now,bios,{},lambda *_:rows,lambda _:None)
    except ValueError:
        continue
    raise AssertionError(patch)
print('PASS WTA singles/doubles, cutoff, retry, collision, future/stale date and retention')
