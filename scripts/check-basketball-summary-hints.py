"""Offline regression for the hourly ESPN collector's advisory queue."""
from contextlib import nullcontext
import datetime as dt
import gzip
import json
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch

MODULE = runpy.run_path(str(Path(__file__).with_name('refresh-basketball-center-details.py')))
HINTS = MODULE['HINTS']
NOW = dt.datetime.fromisoformat('2026-12-16T09:00:00+00:00')
DAY = '2026-12-16'
FEED = 'basketball/nba'
MID = 'espn-basketball-123'
START = DAY + 'T08:00:00+07:00'
OTHER = 'espn-basketball-124'
ROW = dict(id=MID, provider='ESPN', date=DAY, start=START, status='completed', gender='men',
           aId='31', bId='32', score=[82, 73], winner=1, sourceContexts=[
               dict(provider='ESPN', feed=FEED, teamIds=['31', '32'], seasonYear=2027, tableKey='ESPN|basketball/nba|2027')])
HINT = dict(matchId=MID, provider='ESPN', status='manual_review', date=DAY, nativeLeagueId=FEED, start=START,
            leagueId='BB0001', season='2027', teamIds=['31', '32'], score=[82, 73], missingFields=['teamBox', 'unknown', 'teamBox'])
MASTER = {'sport': 'basketball', 'leagues': [
    dict(id='BB0001', gender='men', binding=dict(provider='ESPN', feed=FEED))]}


class SummaryHintsTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.dist = Path(temporary.name)
        self.provider = self.dist / 'basketball-api'
        self.provider.mkdir()
        (self.provider / 'league-master-priority-a.json').write_text(json.dumps(MASTER))
        self.hint_file = self.provider / 'hints.json'
        self.board(DAY, [ROW, {**ROW, 'id': OTHER}])

    def board(self, day, rows):
        target = self.dist / 'sports-daily' / 'basketball' / (day + '.json.gz')
        target.parent.mkdir(exist_ok=True, parents=True)
        target.write_bytes(gzip.compress(json.dumps({'sport':'basketball', 'date':day, 'matches':rows}).encode()))

    def hints(self, rows=None, **overrides):
        rows = [HINT] if rows is None else rows
        doc = dict(schema=1, basis=HINTS['BASIS'], sourceCheckedAt=NOW.isoformat(), queue=rows,
                   requestsAttempted=0, taskCount=len(rows))
        self.hint_file.write_text(json.dumps({**doc, **overrides}))
        return MODULE['load_recovery_hints'](self.hint_file, NOW)

    def jobs(self, hints=None, attempts=None):
        return MODULE['collect_jobs'](self.dist, NOW, attempts or {}, hints)

    def test_schema_freshness_and_duplicates(self):
        self.assertEqual(self.hints()[(MID, DAY)]['missingFields'], {'teamBox'})
        self.assertEqual(len(self.hints(sourceCheckedAt=(NOW-dt.timedelta(hours=1)).isoformat())), 1)
        for change in [{'basis':'untrusted'}, {'schema':True}, {'schema':2}, {'requestsAttempted':1},
                       {'taskCount':0}, {'sourceCheckedAt':'invalid'}, {'sourceCheckedAt':'2026-12-16T09:00:00'},
                       {'sourceCheckedAt':(NOW-dt.timedelta(seconds=3601)).isoformat()},
                       {'sourceCheckedAt':(NOW+dt.timedelta(seconds=1)).isoformat()}]:
            self.assertEqual(self.hints(**change), {}, change)
        self.assertEqual(self.hints([HINT, {**HINT, 'date':'2026-12-15'}]), {})
        self.assertEqual(self.hints([{**HINT, 'provider':'API-Basketball'}]), {})
        self.assertEqual(self.hints([{**HINT, 'status':'eligible'}]), {})
        self.hint_file.write_text('{')
        self.assertEqual(MODULE['load_recovery_hints'](self.hint_file, NOW), {})

    def test_mismatched_observations_cannot_change_priority_or_set(self):
        original = self.jobs()
        self.assertEqual(len(original), 2)
        for field, value in [('season','2026'), ('leagueId','BB0002'), ('nativeLeagueId','basketball/wnba'),
                             ('teamIds',['32','31']), ('start',DAY+'T08:01:00+07:00'), ('score',[82,72])]:
            tested = self.jobs(self.hints([{**HINT, field:value}]))
            self.assertEqual(tested, original, field)
        jobs = self.jobs(self.hints())
        self.assertEqual({j['mid'] for j in jobs}, {j['mid'] for j in original})
        chosen = MODULE['rank_jobs'](jobs, {}, NOW)
        self.assertEqual((chosen['mid'], chosen['hintFields'], chosen['hintPriority']), (MID, ['teamBox'], 30))
        self.assertEqual(MODULE['MAX_SUMMARY_ATTEMPTS'], 1)
        blocked = {MID:{'at':(NOW-dt.timedelta(hours=23)).isoformat()}}
        self.assertEqual([j['mid'] for j in self.jobs(self.hints(), blocked)], [OTHER])
        self.board('2026-12-15', [{**ROW, 'date':'2026-12-15','status':'scheduled'}])
        self.assertEqual([j['mid'] for j in self.jobs(self.hints())], [OTHER])

    def test_hint_cannot_outvote_window_repair_and_feed_rotation(self):
        rank = MODULE['rank_jobs']
        new, other = self.jobs(self.hints())
        history = {**other,'historical':True,'hintPriority':999}
        repair = {**other,'repair':True}
        women = {**other,'feed':'basketball/womens-college-basketball'}
        self.assertEqual(rank([new, history], {}, NOW), history)
        self.assertEqual(rank([new, history], {}, NOW+dt.timedelta(hours=1)), new)
        self.assertEqual(rank([new, repair], {}, NOW), repair)
        self.assertEqual(rank([new, women], {'123':{'at':NOW.isoformat(),'feed':FEED}}, NOW), women)

    def test_duplicate_id_on_malformed_adjacent_board_blocks_fetch(self):
        previous = '2026-12-15'
        self.assertEqual({j['mid'] for j in self.jobs()}, {MID, OTHER})
        # A malformed sibling row invalidates the board, but the duplicate
        # ID is still observable and must block authorization on today's board.
        self.board(previous, [{**ROW, 'date':previous}, None])
        self.assertEqual([j['mid'] for j in self.jobs(self.hints())], [OTHER])
        self.board(previous, [{**ROW, 'date':previous, 'status':'scheduled'}])
        self.assertEqual([j['mid'] for j in self.jobs()], [OTHER])
        self.board(previous, [])
        self.board(DAY, [ROW, ROW, {**ROW, 'id':OTHER}])
        self.assertEqual([j['mid'] for j in self.jobs()], [OTHER])
        self.board(DAY, [ROW, {**ROW, 'id':OTHER}])
        self.assertEqual({j['mid'] for j in self.jobs()}, {MID, OTHER})

    def test_checkpoint_validation_and_atomic_replacement(self):
        state = self.dist / 'data' / 'attempts.json'
        load, save = MODULE['load_attempts'], MODULE['save_attempts']
        self.assertEqual(load(state, NOW), {})
        legacy = dict(at=NOW.isoformat(), feed=FEED)
        current = {**legacy, 'kind':'new', 'window':'recent'}
        old = {**legacy, 'at':(NOW-dt.timedelta(days=15)).isoformat()}
        save(state, {MID:legacy, OTHER:current, 'espn-basketball-125':old})
        self.assertEqual(load(state, NOW), {MID:legacy, OTHER:current})
        original = state.read_bytes()
        # A failed replacement must preserve the previous durable reservation.
        with patch.object(Path, 'replace', side_effect=OSError('simulated failure')):
            with self.assertRaises(OSError):
                save(state, {MID:current})
        self.assertEqual(state.read_bytes(), original)
        self.assertFalse(state.with_suffix('.tmp').exists())
        for bad in ([], {'invalid':legacy}, {MID:None}, {MID:{**legacy,'at':'bad'}},
                    {MID:{**legacy,'at':(NOW+dt.timedelta(seconds=1)).isoformat()}},
                    {MID:{**legacy,'feed':[]}}, {MID:{**legacy,'feed':'basketball/unknown'}},
                    {MID:{**legacy,'kind':'invalid'}}, {MID:{**legacy,'window':'invalid'}}):
            state.write_text(json.dumps(bad))
            with self.assertRaises(ValueError):
                load(state, NOW)
        state.write_text('{"'+MID+'":'+json.dumps(legacy)+',"'+MID+'":'+json.dumps(current)+'}')
        with self.assertRaises(ValueError):
            load(state, NOW)
        state.write_text('{')
        with self.assertRaises(ValueError):
            load(state, NOW)

    def test_invalid_checkpoint_blocks_scheduler_before_any_collection(self):
        state = self.dist/'data/basketball-center-summary-attempts.json'
        state.parent.mkdir()
        state.write_text('{')
        method = MODULE['run']
        with patch.dict(method.__globals__, dict(ROOT=self.dist, collect_jobs=lambda *a: self.fail('collection must not run'))):
            with self.assertRaises(ValueError):
                method(self.hint_file)
        self.assertEqual(state.read_text(), '{')

    def test_checkpoint_roundtrip_and_corruption(self):
        path = self.dist / 'data' / 'attempts.json'
        load, save = MODULE['load_attempts'], MODULE['save_attempts']
        self.assertEqual(load(path, NOW), {})
        legacy = {'at':(NOW-dt.timedelta(hours=1)).isoformat(), 'feed':FEED}
        current = {'at':NOW.isoformat(), 'feed':FEED, 'kind':'repair', 'window':'recent'}
        expired = {'at':(NOW-dt.timedelta(days=15)).isoformat(),'feed':FEED}
        save(path, {MID:legacy, OTHER:current, 'espn-basketball-125':expired})
        self.assertEqual(load(path, NOW), {MID:legacy, OTHER:current})
        original = path.read_bytes()
        with patch.object(MODULE['os'], 'fsync', side_effect=OSError('disk failure')):
            with self.assertRaises(OSError):
                save(path, {MID:current})
        self.assertEqual(path.read_bytes(), original)
        self.assertEqual(list(path.parent.glob('*.tmp')), [])
        for invalid in ([], {MID:None}, {'bad-id':legacy},
                        {MID:{**legacy,'at':'invalid'}},
                        {MID:{**legacy,'at':(NOW+dt.timedelta(seconds=1)).isoformat()}},
                        {MID:{**legacy,'feed':'unknown'}},
                        {MID:{**legacy,'kind':'unknown'}},
                        {MID:{**legacy,'window':'unknown'}}):
            path.write_text(json.dumps(invalid))
            with self.assertRaises(ValueError, msg=str(invalid)):
                load(path, NOW)
        for raw in ('{', '{"'+MID+'":'+json.dumps(legacy)+',"'+MID+'":'+json.dumps(current)+'}',
                    '{"'+MID+'":{"at":"invalid","at":'+json.dumps(NOW.isoformat())+'}}'):
            path.write_text(raw)
            with self.assertRaises(ValueError):
                load(path, NOW)

    def test_reservation_survives_interrupted_collection(self):
        method = MODULE['run']
        path = self.dist / 'data' / 'basketball-center-summary-attempts.json'
        job = self.jobs()[0]
        calls = []
        def collect(*args, **kwargs):
            calls.append(True)
            self.assertIn(job['mid'], json.loads(path.read_text()))
            raise RuntimeError('interrupted collector')
        reports = []
        box = {**MODULE['BOX'], 'EXCLUSIVE':lambda name:nullcontext(True), 'collect':collect}
        env = dict(ROOT=self.dist, BOX=box, collect_jobs=lambda *a:[job],
                   publish_queue=reports.append, runpy=type('Runner',(),{
                       'run_path':staticmethod(lambda p:{'SOURCE_BACKOFF':self.dist/'no-backoff'})})())
        with patch.dict(method.__globals__, env):
            with patch.dict(method.__globals__, {'save_attempts':lambda *a: (_ for _ in ()).throw(OSError('disk full'))}):
                with self.assertRaises(OSError):
                    method()
            self.assertEqual(calls, [])
            self.assertFalse(path.exists())
            with self.assertRaises(RuntimeError):
                method()
            self.assertEqual(len(calls), 1)
            # Another eligible ID cannot consume a second reservation this hour.
            with patch.dict(method.__globals__, {'collect_jobs':lambda *a:[{**job,'mid':OTHER}]}):
                method()
            self.assertEqual(len(calls), 1)
            self.assertEqual(reports[-1]['outcome'], 'hour_already_reserved')
            self.assertEqual(reports[-1]['summaryAttempts'], 0)
            def resumed(dist, now, attempts, hints):
                self.assertIn(job['mid'], attempts)
                return []
            with patch.dict(method.__globals__, {'collect_jobs':resumed}):
                method()
            self.assertEqual(len(calls), 1)
            self.assertEqual(reports[-1]['outcome'], 'no_eligible_job')

    def test_hour_reservation_boundary(self):
        reserved = MODULE['hour_reserved']
        clock = NOW + dt.timedelta(minutes=25)
        for stamp, expected in ((NOW,True),(NOW-dt.timedelta(microseconds=1),False),
                                (clock,True),(NOW-dt.timedelta(hours=1),False)):
            self.assertEqual(reserved({MID:{'at':stamp.isoformat(),'feed':FEED}},clock),expected)
        self.assertFalse(reserved({},clock))
        self.assertFalse(reserved({MID:{'at':clock.isoformat(),'feed':FEED}},NOW+dt.timedelta(hours=1)))
        # The same instant in Bangkok and UTC must share the reservation.
        self.assertTrue(reserved({MID:{'at':NOW.isoformat(),'feed':FEED}},clock.astimezone(MODULE['TZ'])))

    def test_backoff_prevents_provider_call_and_attempt_write(self):
        hold = self.dist / 'hold.json'
        hold.write_text(json.dumps({'site.api.espn.com':{'retryAfter':9999999999}}))
        (self.dist/'data').mkdir()
        self.hints()
        reports = []
        method = MODULE['run']
        environment = dict(ROOT=self.dist, collect_jobs=lambda *a: self.jobs(self.hints()),
                           publish_queue=reports.append, runpy=type('Runner',(),{
                               'run_path':staticmethod(lambda path: {'SOURCE_BACKOFF':hold})})())
        with patch.dict(method.__globals__, environment):
            method(self.hint_file)
        self.assertEqual(reports[0]['outcome'], 'provider_cooldown')
        self.assertEqual(reports[0]['summaryAttempts'], 0)
        self.assertFalse((self.dist/'data/basketball-center-summary-attempts.json').exists())


if __name__ == '__main__':
    unittest.main()
