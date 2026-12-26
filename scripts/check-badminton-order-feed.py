"""Offline checks for the authorized order-of-play staging adapter."""
import datetime as dt
import io
import json
import pathlib
import runpy
import tempfile
import urllib.error

F = runpy.run_path(str(pathlib.Path(__file__).with_name('fetch-badminton-order-feed.py')))
now = dt.datetime(2026, 12, 26, 4, tzinfo=dt.timezone.utc)
url = 'https://example.invalid/authorized-bwf.json'
row = dict(source='https://bwf.tournamentsoftware.com/tournament/EVENT',
           checkedAt=now.isoformat(), start='2026-12-26T18:00:00+07:00',
           status='scheduled', eventId='EVENT', matchId='MATCH1', category='MS',
           competition='Test event', country='THA', round='R32',
           a={'playerIds':['A'], 'names':['Test A']},
           b={'playerIds':['B'], 'names':['Test B']})
def payload(rows):
    return {'schema': 1, 'authorized': True, 'matches': rows}
class Response(io.BytesIO):
    status = 200
    def geturl(self):
        return url
def response(doc):
    return lambda req, timeout: Response(json.dumps(doc).encode())
with tempfile.TemporaryDirectory() as folder:
    target = pathlib.Path(folder)/'order.json'
    state = pathlib.Path(folder)/'state.json'
    def call(doc, at=now, approved=True):
        return F['stage'](url, approved, target=target, state=state, now=at, opener=response(doc))
    assert call(payload([row]), approved=False)['requestsAttempted'] == 0
    assert not target.exists()
    assert call(payload([dict(row, secret='discard')]))['status'] == 'staged'
    before = target.read_bytes()
    assert b'discard' not in before
    assert call(payload([row]), now+dt.timedelta(minutes=20))['status'] == 'hourly_attempt_not_due'
    assert call(payload([]), now+dt.timedelta(hours=1))['status'] == 'source_returned_zero_retained'
    assert target.read_bytes() == before
    invalid = dict(row, checkedAt=(now+dt.timedelta(hours=2)).isoformat(), category='WD')
    assert call(payload([invalid]), now+dt.timedelta(hours=2))['status'] == 'invalid_or_unavailable_retained'
    assert target.read_bytes() == before
    future = dict(row, matchId='MATCH2', checkedAt=(now+dt.timedelta(hours=3)).isoformat(),
                  start='2026-12-28T18:00:00+07:00')
    assert call(payload([future]), now+dt.timedelta(hours=3))['status'] == 'staged'
    saved = json.loads(target.read_bytes())
    assert len(saved['matches']) == 2
    assert F['IMPORT']['load'](target, now+dt.timedelta(hours=3))[1]['matches'] == 2
    bad = dict(row, checkedAt=(now+dt.timedelta(hours=4)).isoformat(), start='2026-12-26T18:00:00+07:00',
               status='completed', resultType='regular', score=[2,0], winner=1, periodScores=[[21,21],[10,12]])
    # Observation is BEFORE kickoff, must not stage a final.
    assert call(payload([bad]), now+dt.timedelta(hours=4))['status'] == 'invalid_or_unavailable_retained'
    assert json.loads(target.read_bytes()) == saved
    def blocked(req, timeout):
        raise urllib.error.HTTPError(url, 429, 'limited', {}, None)
    assert F['stage'](url, True, target=target, state=state, now=now+dt.timedelta(hours=5), opener=blocked)['httpStatus'] == 429
    assert json.loads(target.read_bytes()) == saved
    assert F['stage'](url, True, target=target, state=state, now=now+dt.timedelta(hours=6), opener=response(payload([dict(row, matchId='old', checkedAt=(now-dt.timedelta(days=2)).isoformat())])))['status'] == 'invalid_or_unavailable_retained'
print('PASS: explicit approval, bounded hourly fetch, exact existing import, retained empty/errors, additional fixture, invalid final, stale observation')
