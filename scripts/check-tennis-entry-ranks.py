"""No provider calls. Check the documented public entry-list format."""
import datetime as dt
import gzip
import json
from pathlib import Path
import runpy
import tempfile

mod=runpy.run_path(str(Path(__file__).with_name('tennis-entry-ranks.py')))
now=dt.datetime.fromisoformat('2026-12-21T05:00:00+07:00')
sample="""<h1>Entry Lists 2026 Season</h1>
<div class="footer-text">Data updated Dec 18, 2026 at 4:59 PM EST</div>
<script>
// WEEK 52 - Dec 21
atpData.week52 = {itf:[{name:"M15 Example - Hardcourt", main:[[17,"Example One","THA"],["","Example Two","THA"],[0,"Example Three","THA"]]}]};renderWeek();
// WEEK 1 - Jan 4
atpData.week1 = {itf:[{name:"M15 Example - Hardcourt", main:[[17,"Example One","THA"]]}]};renderWeek();
</script>"""
parse=mod['parse']
rows=parse(sample,'atp',now)['events']
assert [r['date'] for r in rows]==['2026-12-21','2027-01-04']
assert [r[1] for r in rows[0]['players']]==[17,None,None]
assert rows[0]['surface']=='HARD'
for bad in [sample.replace('Dec 18','Dec 29'),sample.replace('Jan 4','Jan 5'),sample.replace('EST','EDT')]:
    try:parse(bad,'atp',now)
    except ValueError:pass
    else:raise AssertionError('Invalid calendar accepted')
def absent(path):raise FileNotFoundError(path)
def failed(tour):raise OSError('offline')
refresh=mod['refresh']
cache=refresh(absent,now,lambda tour:sample.replace('atpData',tour+'Data'))
assert not refresh(cache.__getitem__,now,lambda tour:1/0)
later=refresh(cache.__getitem__,now+dt.timedelta(days=1),failed)
read=lambda doc:json.loads(gzip.decompress(doc[mod['PATH']]))['lists']
assert read(cache)==read(later)
print('PASS entry-list year boundary, missing ranks, actual source timestamps, daily cadence and retention')

# The public ATP/WTA calendar now publishes one static JSON assignment per
# tour. A missing week is common while tournament play is underway.
def static_file(tour, event_date='2027-01-04', published='2026-12-20T14:54:00-05:00'):
    tier = 'M15' if tour=='atp' else 'W15'
    event = dict(name=tier+' Example - Claycourt',
                 main=[[17,'Example One','THA'],[99,'Example Two','THA','PR']])
    payload = dict(tour=tour,updated=published,weeks=[dict(date=event_date,tiers=dict(itf=[event]))])
    return ('window.TTT_LISTS = window.TTT_LISTS || {};\nwindow.TTT_LISTS.'
            + tour + ' = ' + json.dumps(payload) + ';\n')


current = static_file('atp')
for malformed in (static_file('wta'), static_file('atp','2027-01-05'),
                  static_file('atp',published='2026-12-23T14:54:00-05:00'),
                  static_file('atp',published='2026-12-20T14:54:00-04:00'),
                  current+'bad();', current.replace('"tour": "atp"', '"tour": "wta"')):
    try:
        parse(malformed,'atp',now)
    except ValueError:
        pass
    else:
        raise AssertionError('Untrusted static data accepted')

calls = []
def static_download(tour):
    calls.append(tour)
    return static_file(tour)
new = refresh(cache.__getitem__,now+dt.timedelta(days=1),static_download)
assert calls==['atp','wta']
assert not refresh(new.__getitem__,now+dt.timedelta(days=1),static_download)
assert calls==['atp','wta']
prior = read(cache)['men']
updated = read(new)['men']
retained, active = updated['events']
assert retained == dict(prior['events'][0], checkedAt=prior['checkedAt'], publishedAt=prior['publishedAt'])
assert active['surface']=='CLAY' and active['players']==[['Example One',17],['Example Two',None]]
assert 'checkedAt' not in active and updated['publishedAt']=='2026-12-20T14:54:00-05:00'
again = refresh(new.__getitem__,now+dt.timedelta(days=2),
                lambda tour: static_file(tour,published='2026-12-21T14:54:00-05:00'))
assert read(again)['men']['events'][0]==retained
short = {'events':[]}
mod['retain_events'](short,updated,'2027-01-26')
assert short['events'][0]['date']=='2027-01-04' and len(short['events'])==1
print('PASS static entry tour, strict JSON, protected rankings, request limit and dated rollover')

# Profile binding must see original timestamps for a retained week even
# when the enclosing list has a newer publication after match start.
entry_index = runpy.run_path(str(Path(__file__).with_name('tennis_daily_profiles.py')))['entry_index']
with tempfile.TemporaryDirectory() as folder:
    root = Path(folder)
    target = root/'daily/entry-ranks.json.gz'
    target.parent.mkdir()
    target.write_bytes(again[mod['PATH']])
    key = ('men','2026-12-21','m15 example')
    entry = entry_index(root)[key]
    assert entry[1:3] == ('2026-12-18', now)
    bad = json.loads(gzip.decompress(target.read_bytes()))
    bad['lists']['men']['events'][0]['checkedAt'] = '2027-01-01T09:00:00+07:00'
    target.write_bytes(gzip.compress(json.dumps(bad).encode()))
    assert key not in entry_index(root)
print('PASS profile references keep original observation timestamps and reject future evidence')
