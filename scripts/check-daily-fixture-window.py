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
