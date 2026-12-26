"""Offline coverage for fallback, data integrity, source dates and staged publishing."""
import contextlib
import datetime as dt
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

if __package__:
    from . import collector
else:
    import collector


DAY = dt.date(2026, 12, 26)
LEAGUE = 'openfootball-2025-en-1'
DAILY = 'ncaa-vb-men-daily'


def scores(days):
    return collector.encode(dict(name='English Premier League 2025/26', matches=[
        dict(team1='A', team2='B', date='2025-10-'+day, score=dict(ft=[2, 1], ht=[0, 0]))
        for day in days]))


class Refresh(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.out = Path(folder.name)
        self.files = {LEAGUE:scores(['01', '02', '03']), DAILY:b'{"games":[]}'}
        self.refresh()

    def refresh(self, day=DAY):
        sources = [s for s in collector.registry(day) if s['id'] in self.files]

        def fake(s):
            data = self.files[s['id']]
            if data is None:
                raise OSError('offline')
            return data
        with contextlib.redirect_stdout(io.StringIO()):
            retained = collector.refresh(self.out, day, sources, fake)
        manifest = json.loads((self.out/'sources.json').read_bytes())
        self.assertEqual(manifest['date'],day.isoformat())
        self.assertEqual(len(manifest['sources']),len(sources))
        self.assertEqual(set(retained),{s['id'] for s in manifest['sources'] if 'refreshError' in s})
        return {v['id']:v for v in manifest['sources']}

    def snapshot(self):
        return {f.name:f.read_bytes() for f in self.out.iterdir()}

    def test_new_day_and_repeated_failure_preserve_original_evidence(self):
        old = self.refresh()[DAILY]
        self.files[DAILY] = None
        self.files[LEAGUE] = scores(['01','02','03','04'])
        for offset in (1,2):
            current = self.refresh(DAY + dt.timedelta(days=offset))
            self.assertEqual(current[LEAGUE]['count'],4)
            self.assertEqual(current[DAILY],dict(old,retainedFrom=DAY.isoformat(),refreshError='download'))
        self.files[DAILY] = b'{"games":[]}'
        fresh = self.refresh(DAY + dt.timedelta(days=3))[DAILY]
        self.assertNotIn('retainedFrom',fresh)
        self.assertNotEqual(fresh['source'],old['source'])
        self.assertEqual(fresh['state'],'empty')

    def test_old_scores_survive_partial_or_invalid_response(self):
        old = self.refresh()[LEAGUE]
        for body,reason in [(b'{}','invalid'), (scores(['01','02']), 'truncated'),
                            (scores(['01','01']), 'invalid')]:
            self.files[LEAGUE] = body
            meta = self.refresh()[LEAGUE]
            self.assertEqual(meta,dict(old,retainedFrom=DAY.isoformat(),refreshError=reason))

    def test_no_fresh_source_or_corrupt_backup_aborts_without_write(self):
        self.files[LEAGUE] = self.files[DAILY] = None
        original = self.snapshot()
        with self.assertRaises(ValueError):
            self.refresh()
        self.assertEqual(self.snapshot(),original)
        self.files[DAILY] = b'{"games":[]}'
        (self.out/(LEAGUE+'.json.gz')).write_bytes(b'corrupt')
        corrupt = self.snapshot()
        with self.assertRaisesRegex(ValueError,'no verified prior'):
            self.refresh()
        self.assertEqual(self.snapshot(),corrupt)

    def test_bad_binding_cannot_be_reused(self):
        path = self.out/'sources.json'
        manifest = json.loads(path.read_bytes())
        next(m for m in manifest['sources'] if m['id']==DAILY)['source'] = 'https://example.invalid/'
        path.write_bytes(collector.encode(manifest))
        self.files[DAILY] = None
        with self.assertRaisesRegex(ValueError,'no verified prior'):
            self.refresh()

    def test_bad_halves_and_duplicate_ids_rejected_before_publish(self):
        s = next(s for s in collector.registry(DAY) if s['id']==LEAGUE)
        row = ['2025-11-05','A','B',1,1,None,None,'abc','League']
        for records in ([row,row], [row[:5]+[2,0]+row[7:]], [row[:3]+[True]+row[4:]]):
            meta,body = collector.pack(dict(s,records=lambda _:records),b'ignored')
            with self.assertRaises(ValueError):
                collector.verify(s,meta,body,DAY)

    def test_failed_manifest_swap_restores_old_blobs(self):
        before = self.snapshot()
        self.files[LEAGUE] = scores(['01','02','03','04'])
        replace = Path.replace

        def interrupt(path,target):
            if target.name=='sources.json':
                raise OSError('injected write failure')
            return replace(path,target)
        with patch.object(Path,'replace',interrupt), self.assertRaises(OSError):
            self.refresh()
        self.assertEqual(self.snapshot(),before)


if __name__=='__main__':
    unittest.main()
