"""Offline checks for the tournament lifecycle and clock separation."""
from datetime import datetime,timezone
from pathlib import Path
import runpy

api=runpy.run_path(str(Path(__file__).with_name('stage-series.py')))
now=datetime(2026,12,27,2,tzinfo=timezone.utc)
record=dict(id='m1',date='2026-12-27',a='A',b='B',league='Cup',status='scheduled',
            start='2026-12-27T05:00:00Z',book='Sample',prices=[1.8,2.2],phase='open',
            checkedAt='2026-12-27T01:00:00Z',source='https://example.org/games')
def check(**changes):
    return api['compact'](dict(record,**changes),'FB',now)
assert len(api['CODES'])==len(set(api['CODES']))==19
assert check()['status']=='scheduled' and 'at' not in check()
assert check(start='2026-12-26T20:00:00Z')['status']=='unconfirmed'
assert check(status='postponed')['status']=='postponed'
assert check(status='live',matchCheckedAt='2026-12-26T21:00:00Z')['status']=='unconfirmed'
assert check(status='cancelled') is None
assert 'prices' not in check(prices=[1.2,None,2])
assert 'prices' not in check(prices=[True,1.8])
assert 'at' not in check(at='2026-12-28T05:00:00Z')
assert 'at' not in check(at='2026-12-27T01:00:01Z')
assert 'url' not in check(url='//example.org') and 'source' not in check(source='https://example.org/?apiKey=test')
assert 'winner' not in check(winner='a')
done=check(status='completed',start='2026-12-26T20:00:00Z',score=[0,2],winner='b',prices=None)
for x,y in ((check(),done),(done,check())):
    r=api['merge'](x,y)
    assert r['status']=='completed' and r['winner']=='b' and r['score']=='0 - 2' and r['prices']==record['prices']
assert not api['merge'](check(),dict(done,a='B',b='A')).get('prices')
print('PASS all sports, time zones, unknowns, final scores and A/B identity')
