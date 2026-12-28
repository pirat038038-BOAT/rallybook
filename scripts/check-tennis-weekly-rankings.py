"""Offline proofs: no credentials, web requests, or writes to the real archive."""
import datetime as dt
import gzip
import json
from pathlib import Path
import runpy
from urllib.error import HTTPError

m = runpy.run_path(str(Path(__file__).with_name('tennis-weekly-rankings.py')))
now = dt.datetime.fromisoformat('2026-12-21T07:00:00+07:00')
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
base_chart = dict(today='2026-12-16',expected=['2026-12-14'],calendarVerified=True,
                  publications=[['2026-12-14','archive',True,'TennisExplorer']],
                  players={'1':[[0,12]],'other':[[0,25]]})
for kind in m['DISCIPLINES']:
    store[f'dist/rank-chart-history/women-{kind}.json.gz'] = gzip.compress(encode(base_chart))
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

assert m['weekly'](read,now-dt.timedelta(seconds=1),forbidden)=={}
# A native ID and exact birth date do not override conflicting country evidence.
rows = request('singles',0)
rows[0]['player']['countryCode']='USA'
rows[1]['player']['countryCode']='GER'
for i in ('1','2'):
    bios[i]['country']='DE'
snap = m['snapshot']('singles',now,bios,m['identities'](bios,{}),
                     lambda _,page:rows if not page else [],lambda _:None)
assert '1' not in snap['players'] and snap['players']['2']['rank']==2
assert m['weekly'](read,now-dt.timedelta(days=1),forbidden)=={}
failed=m['weekly'](read,now,reject)
assert set(failed)=={m['STATE']}
store.update(failed)
assert m['weekly'](read,now+dt.timedelta(days=1),forbidden)=={}
del store[m['STATE']]
assets=m['weekly'](read,now,request)
updated=json.loads(assets[m['INDEX']])
assert updated['weeks'][-1]==day and len(assets)==6
for kind in m['DISCIPLINES']:
    entry=updated['types']['women-'+kind]['publications']
    assert entry['2026-12-14']=={'path':'archive'}
    snap=json.loads(gzip.decompress(assets['dist/'+entry[day]['path']]))
    assert snap['positiveOnly'] and not snap['complete'] and len(snap['players'])==97
    assert snap['discipline']==kind and snap['players']['10']['rank']==10
    assert not {'3','4','8'} & snap['players'].keys()
    assert not m['append_release'](updated,snap,now,read)
    chart=json.loads(gzip.decompress(assets[f'dist/rank-chart-history/women-{kind}.json.gz']))
    assert chart['publications']==base_chart['publications']+[[day,snap['source'],False,'WTA Official']]
    assert chart['players']['1']==[[0,12],[1,1]] and chart['players']['other']==[[0,25]]
    assert chart['expected']==base_chart['expected'] and chart['calendarVerified']
    for bad in (b'bad gzip',gzip.compress(encode(chart)),gzip.compress(encode(dict(base_chart,players={'7':[[1,9]]})))):
        copy=json.loads(encode(index))
        try:
            m['append_release'](copy,snap,now,lambda path:bad if 'rank-chart-history' in path else read(path))
        except (OSError, ValueError):
            assert copy==index
        else:
            raise AssertionError('Bad chart must not advance the ranking index')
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

# WTA doubles 2026-12-28 repeated three identical tied players at the
# boundary of pages 13 and 14. Never count them twice or infer absence.
first = request('doubles', 0)
for row in first[-4:]:
    row.update(ranking=97, points=130)
next_player = dict(first[-1], player=dict(first[-1]['player'],id=101),ranking=101)
second = [first[-1],first[-3],first[-2],next_player]
def replay(page):
    return m['snapshot']('doubles',now,bios,m['identities'](bios,{}),
                         lambda _,idx:[first,page,[]][idx],lambda _:None)
result = replay(second)
assert result['totalOfficialPlayers']==101 and result['repeatedBoundaryRows']==3
assert result['positiveOnly'] and not result['complete'] and result['players']['100']['rank']==97
for bad in ([dict(first[-1], points=99),next_player],
            [dict(first[-1], ranking=98),next_player],
            [first[-1],first[-1],next_player],second[:3],first):
    try:
        replay(bad)
    except ValueError:
        continue
    raise AssertionError('A duplicate or conflicting page must not be published')
print('PASS WTA tied page overlap, duplicate and conflicting rows, country code validation and UTC rollover')
