"""No provider calls. Check the documented public entry-list format."""
import datetime as dt
import gzip
import json
from pathlib import Path
import runpy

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
