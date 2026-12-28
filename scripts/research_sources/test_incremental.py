"""No-network tests of the operator's incremental path and rollback."""
import datetime as dt
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

if __package__:
    from . import incremental as api
else:
    import incremental as api

C = api.collector
DAY = dt.date(2026,12,26)
LEAGUE='openfootball-2025-en-1'
ROLLING='ncaa-vb-men-daily'


def scores(n):
    return C.encode({'name':'Premier League','matches':[
        {'team1':'A','team2':'B','date':f'2025-10-{i+1:02d}','score':{'ft':[1,1]}}
        for i in range(n)]})


class Incremental(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out=Path(tmp.name)/'data'
        self.state=Path(tmp.name)/'state'
        registry=C.registry
        sources=lambda day:[s for s in registry(day) if s['id'] in (LEAGUE,ROLLING)]
        m=patch.object(C,'registry',sources)
        m.start()
        self.addCleanup(m.stop)
        self.files={LEAGUE:scores(3), ROLLING:b'{"games":[]}'}
        C.refresh(self.out,DAY,sources(DAY),lambda s:self.files[s['id']])
        self.requests=[]

    def attempt(self, day=DAY, apply=True, **kwargs):
        def fetch(url):
            self.requests.append(url)
            key=next(s['id'] for s in C.registry(day) if s['url']==url)
            if self.files[key] is None:
                raise OSError('simulated transient failure')
            return self.files[key]
        with api.exclusive(self.state):
            return api.update(self.out,self.state,day,apply=apply,fetch=fetch,pause=lambda _:None,**kwargs)

    def test_exact_snapshot_restored(self):
        before=(self.out/'sources.json').read_bytes()
        self.files[LEAGUE]=scores(5)
        report=self.attempt(only=[LEAGUE])
        self.assertEqual(report['accepted'][LEAGUE]['newIds'],2)
        self.assertEqual(len(self.requests),1)
        self.assertFalse(self.attempt(only=[LEAGUE])['plan'])
        api.restore(self.out,self.state,report['previous'])
        self.assertEqual(before,(self.out/'sources.json').read_bytes())
        self.assertEqual(len(self.requests),1)

    def test_plan_uses_no_calls_and_failure_consumes_daily_budget(self):
        old=(self.out/'sources.json').read_bytes()
        self.attempt(apply=False)
        self.assertFalse(self.requests)
        self.files[LEAGUE]=None
        run=self.attempt(limit=1,daily=1,only=[LEAGUE])
        self.assertEqual(run['remaining'],0)
        self.assertIn(LEAGUE,run['failed'])
        self.assertFalse(self.attempt(limit=1,daily=1)['plan'])
        self.assertEqual(old,(self.out/'sources.json').read_bytes())

    def test_rollover_revalidates_date_dependent_url_and_note(self):
        tomorrow=DAY+dt.timedelta(days=1)
        self.assertEqual(self.attempt(tomorrow,limit=1)['plan'],[ROLLING])
        self.assertEqual(api.validated(self.out)[0],tomorrow.isoformat())
        self.assertTrue(self.requests[0].endswith('/2026/12/26'))

    def test_keep_previous_evidence_if_changed_rolling_url_fails(self):
        self.files[ROLLING]=None
        self.attempt(DAY+dt.timedelta(days=1))
        stamp, old=api.validated(self.out)
        self.assertEqual(stamp,'2026-12-27')
        self.assertEqual(old[ROLLING][0]['retainedFrom'],'2026-12-26')
        self.assertTrue(old[ROLLING][0]['source'].endswith('/2026/12/25'))

    def test_shrinking_feed_not_published(self):
        before=(self.out/'sources.json').read_bytes()
        self.files[LEAGUE]=scores(2)
        self.assertIn(LEAGUE,self.attempt(only=[LEAGUE])['failed'])
        self.assertEqual(before,(self.out/'sources.json').read_bytes())

    def test_prevalidate_and_never_call_arbitrary_hosts(self):
        with self.assertRaises(ValueError):
            self.attempt(only=['https://example.invalid/'])
        (self.out/(LEAGUE+'.json.gz')).write_bytes(b'invalid')
        with self.assertRaises(ValueError):
            self.attempt()
        self.assertFalse(self.requests)


if __name__=='__main__':
    unittest.main()
