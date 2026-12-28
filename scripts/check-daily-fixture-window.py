"""End-to-end offline checks for rollover, retention, and shared provider limits."""
import datetime as dt
import gzip
import json
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
H = runpy.run_path(str(HERE/'hourly-sport-recovery.py'))
D = runpy.run_path(str(HERE/'refresh-sports-daily.py'))
W = H['VB_CALENDAR']
now = dt.datetime.fromisoformat('2026-12-31T23:57:00+07:00')
stamp = now.isoformat()
days = [now.date()+dt.timedelta(days=n) for n in range(8)]
previous = (now-dt.timedelta(hours=2)).isoformat()
prior = {'sports':{s:{'dates':{}, 'sources':[]} for s in H['SPORTS']}}
new = json.loads(json.dumps(prior))
meta = new['sports']['volleyball']
raw = []
old_files, files = {}, {}
def encoded(value):
    return gzip.compress(H['encoded'](value), mtime=0)
def reader(files):
    def read(path):
        if path not in files:
            raise FileNotFoundError(path)
        return files[path]
    return read

def path(day):
    return 'sports-daily/volleyball/'+str(day)+'.json.gz'
old_files['sports-detail/volleyball/history.json.gz'] = encoded(dict(sport='volleyball', lookup={}, matches=[]))
for i,d in enumerate(days):
    date = str(d)
    start = str(d-dt.timedelta(days=1))+'T17:12:00Z'
    match = dict(id=f'scores24-volleyball-{i+11}',date=date,start=start,time='00:12',a='Team A',b='Team B',
                 aId='11',bId='22',provider='Scores24',source='https://scores24.live/en/volleyball/m-'+str(i+11),
                 gender='women',competition='League',country='Italy',checkedAt=stamp,
                 score=[None,None],status='scheduled',winner=None)
    rows = [match] if i!=6 else []
    board_date = str(d-dt.timedelta(days=1))
    source = dict(provider='Scores24',date=board_date,status='ok',source='https://scores24.live/en/volleyball/'+board_date,matches=len(rows))
    W['capture'](rows,source,stamp)
    raw.append(source)
    if i==3:
        # A different team ID after collection must not overwrite the saved game.
        old_files[path(d)] = encoded(dict(sport='volleyball',date=date,attemptedAt=previous,
                                          matches=[dict(match,checkedAt=previous)]))
        prior['sports']['volleyball']['dates'][date] = dict(matches=1,checkedAt=previous)
        match['aId']='99'
    if i==4:
        # A candidate date entry with a stale timestamp does not prove a refresh.
        files[path(d)] = encoded(dict(sport='volleyball',date=date,attemptedAt=previous,
                                       connectionStatus='partial',matches=rows))
    else:
        files[path(d)] = encoded(dict(sport='volleyball',date=date,attemptedAt=stamp,
                                       connectionStatus='partial',matches=rows))
    meta['dates'][date] = dict(matches=len(rows),checkedAt=stamp)
last = str(days[-1])
end = dict(provider='Scores24',date=last,status='ok',source='https://scores24.live/en/volleyball/'+last,matches=0)
W['capture']([],end,stamp)
raw.append(end)
reports = W['local_reports'](raw,days,stamp)
meta.update(lastAttemptAt=stamp,sources=reports,betaPaginationHints={str(days[0]):{'pagesExpected':2}})
files[H['INDEX']] = H['encoded'](new)
old_files[H['INDEX']] = H['encoded'](prior)
assets,health = H['bundle'](reader(old_files),reader(files),now,{'state':'retired_archive_only'})
published=json.loads(assets[H['INDEX']])['sports']['volleyball']
assert published['lastAttemptAt']==stamp and published['betaPaginationHints']==meta['betaPaginationHints']
assert len(health['sports']['volleyball'])==8
for i,d in enumerate(days):
    day=str(d)
    out=health['sports']['volleyball'][day]
    if i in (3,4):
        assert out['state']=='retained' and path(d) not in assets
        if i==3:assert published['dates'][day]['checkedAt']==previous
        continue
    doc=json.loads(gzip.decompress(assets[path(d)]))
    assert doc['date']==day and doc['attemptedAt']==stamp
    if i==6:
        assert out['state']=='source_returned_zero' and doc['connectionStatus']=='partial'
        assert not doc['matches'] and out['zeroMatchProviders']==['Scores24']
    else:
        assert out['state']=='recovered' and doc['matches'][0]['date']==day and doc['matches'][0]['time']=='00:12'
        assert published['dates'][day]['tournaments']==1 and doc['providerCounts']=={'Scores24':1}
assert not any('basketball' in p or 'football' in p for p in assets)
print('PASS volleyball cross-year, midnight evidence, delayed boards, prior snapshot and limited zero')

for target in ('basketball','volleyball'):
    calls=[]
    def retry(until,used,remaining=20):
        def fetch(job):
            calls.append(job)
            return target,[],dict(date=str(days[0]),provider='Betapilive',status='ok',matches=0)
        report=dict(date=str(days[0]),provider='Betapilive',status='failed',
                    error='Source returned HTTP 429; respecting Retry-After')
        state=lambda:{'stats.betapilive.com':dict(retryAfter=until,requests=used)}
        return D['resume_daily_board']([('beta',target,None,None,days[0])],days[0],fetch,[report],[],state,now,
                                       remaining,target=target,checked=stamp)
    assert not retry(now.timestamp()+1,6)
    assert not retry(now.timestamp()-2,8)
    assert not retry(now.timestamp()-2,7,2)
    assert not retry(now.timestamp()-3600,7)
    assert retry(now.timestamp()-1,7)
    assert len(calls)==1
print('PASS both sports respect Retry-After, existing hourly cap and deadline')

# Exercise the real queue without a network. All priority first pages must
# precede pagination, including when the UTC catch-up date wraps a year.
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

today = dt.date(2027, 1, 1)
current = [('beta', sport, None, None, today) for sport in D['FEEDS']]
other = [('ai', sport, None, None, None) for sport in D['FEEDS']]
tomorrow = today + dt.timedelta(days=1)
following = [('beta', sport, None, None, tomorrow) for sport in D['FEEDS']]
extra = ('espn', 'football', 'soccer/all', 'Football', today)
for target in ('basketball', 'volleyball'):
    overdue = ('beta', target, None, None, today - dt.timedelta(days=1))
    jobs = current + other + [extra, overdue] + following
    reserved = {j:0 for j in following}
    for hour in range(12):
        primed = []
        def fetch(job):
            if job[0] == 'beta':
                assert primed[-1] == overdue and set(current).issubset(primed[:-1])
            return job
        with ThreadPoolExecutor(max_workers=8) as pool:
            result = list(D['current_beta_wave'](jobs, today, fetch, pool, rotation=hour,
                                                prime=primed.append, catchup=overdue))
        assert result == jobs
        assert set(primed[:4]) == set(current)
        assert len(set(primed)) == len(primed) == 5 + 2 + hour % 3
        for job in primed[4:-1]:
            reserved[job] += 1
        if hour % 2 == 0:
            assert primed[0] == current[-1]
    assert set(reserved.values()) == {9}
    # When a pause expires inside the batch the board may be resumed once.
    reports = [dict(provider='Betapilive', date=str(overdue[4]), status='failed',
                    error='Source frequency limit; retry after '+stamp)]
    def resumed(job):
        assert job == overdue
        return target, [], dict(provider='Betapilive', date=str(overdue[4]), matches=0, status='ok')
    attempt = (jobs, today, resumed, reports, [], lambda:{'stats.betapilive.com':dict(requests=7)},
               dt.datetime(2027, 1, 1, 0, 0, 1, tzinfo=D['TZ']), 25)
    assert not D['resume_daily_board'](*attempt, target=target, board_day=overdue[4])
    reports[0]['error'] = 'Source frequency limit; retry after 2027-01-01T00:00:00+07:00'
    assert D['resume_daily_board'](*attempt, target=target, board_day=overdue[4])
    assert not D['resume_daily_board'](*attempt, target=target, board_day=overdue[4])

# Prime consumes the first page exactly once. Only the original follow-up
# goes through the provider guard and gets its own observation timestamp.
beta = D['EXPANDED']['beta_fetch']
wire = []
def request(url):
    wire.append(url)
    return b'second', stamp
def extract(body, sport, day, page=1):
    assert body == (b'first' if page == 1 else b'second')
    return dict(pageCount=2, gamesCount=0, stages=[])
with patch.dict(beta.__globals__, request=request, beta_extract=extract, SOURCE_ERRORS={}):
    rows, proof = beta('basketball', str(today), first_page=(b'first', previous))
    assert len(wire) == 1 and wire[0].endswith('/2027-01-01?page=2')
    assert [p['checkedAt'] for p in proof['pageProofs']] == [previous, stamp]
print('PASS current first pages, bounded prior UTC catch-up, pause and pagination')

# All independent priority dates must start while the serialized host is
# blocked, even if a rotating D+14 slot was inserted before tomorrow.
from threading import Event
independent = [('scores24', sport, None, None, day)
               for day in (today, tomorrow) for sport in D['FEEDS']]
spill = (*extra[:4], today-dt.timedelta(days=1))
distant = ('scores24', 'badminton', None, None, today+dt.timedelta(days=14))
jobs = current + [distant] + following + independent[::-1] + [spill]
release = Event()
started = []
def stalled(job):
    assert release.wait(5), 'priority dates blocked by slow Betapilive page'
def observe(job):
    if job[0]!='beta':
        started.append(job)
        if job == distant:
            release.set()
    return job
with ThreadPoolExecutor(max_workers=2) as pool:
    results = list(D['current_beta_wave'](jobs,today,observe,pool,rotation=2,prime=stalled))
assert results == jobs
assert started == independent[:4][::-1] + [spill] + independent[4:][::-1] + [distant]
print('PASS independent today, tomorrow and UTC spillover run during a stalled board without changing merge order')
