"""Read-only regressions using a retained live board and an isolated clock."""
import datetime as dt
import gzip
import json
from pathlib import Path
import runpy

m = runpy.run_path(str(Path(__file__).with_name('tennis-current-watchdog.py')))
day = '2026-12-20'
path = m['worker']['PREFIX']+day+'.json.gz'
doc = m['worker']['validate']((m['ROOT']/'dist'/path).read_bytes(),day)
now = m['worker']['clock'](doc['checkedAt'])
release = dict(status='served',engine='github-actions',tennisLiveSupplement={
    **{k:doc[k] for k in ('date','provider','scope','checkedAt')},'matches':len(doc['matches']),'path':path})
audit = m['audit']
report = audit(doc,now,release)
assert report['freshnessVerified'] and report['matches']==len(doc['matches'])
assert report['columns']['winner']['eligible']==sum(r['status']=='completed' for r in doc['matches'])
assert report['columns']['a']['known']==len(doc['matches'])
assert audit(doc,now-dt.timedelta(seconds=1))['status']=='error'
assert audit(doc,now+dt.timedelta(minutes=60,seconds=1))['status']=='error'
try:
    audit(doc,now,dict(release,tennisLiveSupplement=dict(release['tennisLiveSupplement'],matches=0)))
except ValueError:
    pass
else:
    raise AssertionError('wrong release')
board=json.loads(gzip.decompress((m['ROOT']/'dist/moviodds-daily/tennis'/f'{day}.json.gz').read_bytes()))
# Archived boards may be rechecked days later. Use a fixed in-day test
# clock for both age thresholds, without changing real publication timestamps.
stamp=dt.datetime.fromisoformat(day+'T12:00:00+07:00')
board=dict(board,checkedAt=stamp.isoformat())
assert m['odds'](board,stamp)['status']=='ok'
assert m['odds'](board,stamp+dt.timedelta(hours=2))['status']=='error'
try:
    m['odds'](dict(board,matches=board['matches']*2),stamp)
except ValueError:
    pass
else:
    raise AssertionError('duplicate odds')
print('PASS Workers release binding, fixture eligibility, stale clocks and separate odds board')
