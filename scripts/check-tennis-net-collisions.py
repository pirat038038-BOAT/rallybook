"""Replay one European listing spanning two Thai calendar days, offline only."""
import datetime as dt
import json
from pathlib import Path
import runpy
from urllib.parse import parse_qs, urlsplit

net=runpy.run_path(str(Path(__file__).with_name('tennis-net.py')))
now=dt.datetime(2026,12,28,14,29,tzinfo=net['TH'])
today=net['BASE']+'2026-12-28.json.gz'
tomorrow=net['BASE']+'2026-12-29.json.gz'
event='/live-tournament/?name=Test&flag=fr'


def fixture(mid,time,opponent):
    return f'''<tr id="m{mid}"><td class="time">{time}</td><td class="t-name">Player {mid}</td>
    <td><a href="/live-match-detail/?id={mid}&amp;dt=2026-12-28&amp;turl=%2Flive-tournament%2F%3Fname%3DTest%26flag%3Dfr">detail</a></td></tr>
    <tr id="m{mid}b"><td class="t-name">{opponent}</td></tr>'''


def replay(rows,saved=None):
    state={key:now.isoformat() for key in ['profiles','singles','doubles','event:'+event,
                                          'reconcile','reconcile_tail','outlook']}
    source={net['STATE']:json.dumps(state).encode(),**(saved or {})}
    calls=[]
    def read(path):
        if path not in source:
            raise FileNotFoundError(path)
        return source[path]
    def get(path):
        params=parse_qs(urlsplit(path).query)
        day=params['day'][0]
        calls.append(day)
        body=''.join(rows) if day=='28' else ''
        return f'''<div id="center"><span class="tab">{day}. 12. 2026</span><table>
        <tr class="head"><td class="t-name"><a href="/live-tournament/?name=Test&amp;flag=fr"><span class="type-men2"></span>Test</a></td></tr>
        {body}</table></div>'''.encode()
    result=net['refresh'](read,now,get,lambda _:None)
    assert calls==['28','27','29']
    return result,net['missing_pages'](now,json.loads(result[net['STATE']]))


early=fixture(1,'17:30','Opponent A')
late=fixture(2,'19:00','Opponent B')
saved,missing=replay([early,late,early,late])
assert not missing
for path,clock in [(today,'23:30'),(tomorrow,'01:00')]:
    doc=net['load'](saved.__getitem__,path)
    assert doc['accepted']==len(doc['matches'])==1 and doc['matches'][0]['time']==clock

partial,missing=replay([early,late,fixture(1,'17:30','Different opponent')])
assert missing==['2026-12-28']
assert today not in partial and partial[tomorrow]==saved[tomorrow]

# An old replay must never overwrite a newer board or block a different date.
newer=net['load'](saved.__getitem__,today)
newer['checkedAt']=(now+dt.timedelta(minutes=15)).isoformat()
fresh,_=replay([early,late],{today:net['packed'](newer)})
assert today not in fresh and fresh[tomorrow]==saved[tomorrow]
print('PASS duplicate, conflict isolation, stale replay, two Thai dates and request count')
