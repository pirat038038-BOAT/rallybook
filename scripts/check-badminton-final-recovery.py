"""Offline native final projection, conflict retention and publication checks."""
import datetime as dt
import gzip
import json
from pathlib import Path
import runpy
import unittest

ROOT = Path(__file__).resolve().parent
R = runpy.run_path(str(ROOT / 'badminton-final-recovery.py'))
H = runpy.run_path(str(ROOT / 'refresh-sports-histories.py'))
C = H['C']
DAY = '2026-12-10'
AT = '2026-12-11T12:10:00+07:00'
NOW = dt.datetime.fromisoformat('2026-12-26T12:00:00+07:00')
SLUG = '10-12-2026-a-b'
PATH = R['PREFIX']+DAY+'.json.gz'


def encode(doc):
    return gzip.compress(json.dumps(doc).encode())


def page(*matches):
    key = dict(_id='matchesShow', path=dict(sportSlug='badminton', matchSlug=SLUG))
    queries = [dict(queryKey=[key], state=dict(data=dict(data=m))) for m in matches]
    return ('window.__REACT_QUERY_STATE__=JSON.parse(' + json.dumps(json.dumps(dict(queries=queries))) + ')').encode()


class Finals(unittest.TestCase):
    def setUp(self):
        league = dict(sportSlug='badminton', name='Test Open, MD', slug='test-open-md')
        self.raw = dict(id='123', slug=SLUG, sportSlug='badminton', type='doubles',
                        matchDate=DAY+'T01:40:00Z', status=dict(name='ended', code='100'),
                        uniqueTournament=league, uniqueTournamentName=league['name'],
                        teams=[dict(id='51', name='One / Two'), dict(id='52', name='Three / Four')],
                        isLive=False, isFinished=True, winner=1, resultScore='2:0',
                        resultScores=[dict(type='1', value='21:15'), dict(type='2', value='22:20'),
                                      dict(type='Sets', value='2:0')])
        self.event = R['detail'](self.raw, AT, C['S']['normalize'])
        self.row = dict(self.event, start=DAY+'T01:30:00Z', time='08:30', status='scheduled',
                        statusDetail='not_started', checkedAt='2026-12-09T12:00:00Z',
                        score=[None, None], winner=None, periodScores=[[], []], prices=[1.2, 3.4])
        del self.row['historySource']

    def test_native_result(self):
        row = self.row
        events = H['scores24'](page(self.raw), 'badminton', SLUG, AT, row)
        self.assertEqual(events, [self.event])
        result = R['verified'](row, events[0], NOW)
        self.assertEqual(result['start'], row['start'])
        self.assertEqual(result['resultEvidence']['observedStart'], self.raw['matchDate'])
        self.assertEqual(result['prices'], row['prices'])
        self.assertEqual(result['resultEvidence']['previousCheckedAt'], row['checkedAt'])
        self.assertEqual(result['checkedAt'], AT)
        self.assertEqual(result['score'], ['2', '0'])
        self.assertFalse(R['pending'](result, DAY, NOW))
        self.assertFalse(H['scores24'](page(self.raw, self.raw), 'badminton', SLUG, AT, row))

    def test_reversed_sides_and_partners(self):
        raw = dict(self.raw, teams=[dict(id='52', name='Four / Three'), dict(id='51', name='Two / One')])
        event = R['detail'](raw, AT, C['S']['normalize'])
        result = R['verified'](self.row, event, NOW)
        self.assertEqual(result['winner'], 2)
        self.assertEqual(result['periodScores'], [['15', '20'], ['21', '22']])
        self.assertEqual(result['score'], ['0', '2'])

    def test_fail_closed(self):
        for patch in (dict(a='One / Another'), dict(bId='99'), dict(id='scores24-badminton-124'),
                      dict(date='2026-12-11'), dict(start=DAY+'T02:30:01Z'), dict(start=DAY+'T02:05:00'),
                      dict(competition='Other, MD'), dict(discipline='singles'), dict(gender='women'),
                      dict(sourceConflicts=['disputed']), dict(periodScores=[[21], [18]]),
                      dict(winner=True), dict(score=['2', '1']), dict(checkedAt=DAY+'T01:29:00Z'),
                      dict(checkedAt='2026-12-27T00:00:00Z')):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                R['verified'](self.row, dict(self.event, **patch), NOW)
        for patch in (dict(round='Quarterfinal'), dict(status='completed'), dict(winner=2),
                      dict(status='live', score=['1', '1']), dict(source='https://example.invalid')):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                R['verified'](dict(self.row, **patch), self.event, NOW)
        for patch in (dict(isLive=True), dict(isFinished=False), dict(status=dict(name='walkover', code='91')),
                      dict(resultScores=self.raw['resultScores']+[dict(type='3', value='21:0')])):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                R['detail'](dict(self.raw, **patch), AT, C['S']['normalize'])

    def test_explicit_walkover(self):
        raw = dict(self.raw, status=dict(code='91', name='walkover'), winner=2,
                   resultScores=[], resultScore=None, teams=self.raw['teams'][::-1])
        parse = lambda m: R['detail'](m, AT, C['S']['normalize'])
        event = parse(raw)
        update = R['verified'](self.row, event, NOW)
        self.assertEqual((update['status'], update['statusDetail'], update['winner']), ('completed', 'walkover', 1))
        self.assertEqual(update['score'], [None, None])
        self.assertEqual(update['periodScores'], [[], []])
        self.assertEqual(update['resultEvidence']['sourceWinner'], 2)
        self.assertEqual(update['resultEvidence']['basis'], 'native_explicit_walkover')
        self.assertFalse(R['VALID'](update))
        self.assertFalse(R['pending'](update, DAY, NOW))
        prior = dict(self.row, status='unconfirmed', statusDetail='walkover')
        self.assertEqual(R['verified'](prior, event, NOW)['winner'], 1)
        with self.assertRaises(ValueError):
            R['verified'](prior, self.event, NOW)
        self.assertFalse(R['pending'](dict(prior, statusDetail='retired'), DAY, NOW))
        for patch in (dict(winner=True), dict(winner=0), dict(winner=None), dict(isLive=True),
                      dict(status=dict(code='92', name='retired')), dict(status=dict(code='91', name='ended')),
                      dict(resultScore='2:0'), dict(resultScores=[dict(type='1', value='21:0')])):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                parse(dict(raw, **patch))
        for patch in (dict(status='live'), dict(score=['0', '0']), dict(start=DAY+'T02:55:00Z', time='09:55')):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                R['verified'](dict(self.row, **patch), event, NOW)
        with self.assertRaises(ValueError):
            R['detail'](raw, AT, C['S']['normalize'], history_source=self.row['source'])

    def test_team_history_reuses_page_without_second_request(self):
        other = dict(self.raw, id='456', slug='10-12-2026-a-c', matchDate=DAY+'T04:00:00Z',
                     teams=[self.raw['teams'][0], dict(id='53', name='Five / Six')])
        candidate = R['detail'](other, AT, C['S']['normalize'])
        next_row = dict(self.row, **{k:candidate[k] for k in ('sourceContexts','source','id','b','bId','start','time')})
        def replay(events, team='home', main=None):
            calls = []
            def fetch(url, ttl):
                calls.append(url)
                if url != self.row['source']:
                    raise TimeoutError()
                return page(main or self.raw), AT
            def queries(body):
                key = dict(_id='matchesTeamMatches', path=dict(sportSlug='badminton', matchSlug=SLUG),
                           query=dict(teamType=team, status='finished'))
                result = dict(edges=[dict(node=m) for m in events])
                return C['queries'](body)+[dict(queryKey=[key], state=dict(data=dict(data=result)))]
            docs = {PATH:encode(dict(sport='badminton', date=DAY, matches=[self.row,next_row])),
                    R['HISTORY']:encode(dict(matches=dict(badminton={})))}
            def read(path):
                if path not in docs:
                    raise FileNotFoundError(path)
                return docs[path]
            assets = R['refresh'](read, NOW, dict(C, fetch=fetch, queries=queries), clock=lambda:NOW)
            self.assertLessEqual(len(calls), 2)
            rows = json.loads(gzip.decompress(assets.get(PATH,docs[PATH])))['matches']
            return rows, calls
        rows, calls = replay([other,other])
        self.assertEqual(len(calls), 1)
        self.assertEqual([r['winner'] for r in rows], [1,1])
        self.assertEqual(rows[1]['resultEvidence']['historySource'], self.row['source'])
        self.assertEqual(rows[1]['source'], next_row['source'])
        conflict = dict(other, resultScores=[dict(type='1',value='21:18'), *other['resultScores'][1:]])
        self.assertEqual(replay([other,conflict])[0][1], next_row)
        self.assertEqual(replay([other],team='away')[0][1], next_row)
        self.assertEqual(replay([other],main=dict(self.raw,id='789'))[0][1], next_row)
        self.assertEqual(replay([dict(other,matchDate=DAY+'T05:20:00Z')])[0][1], next_row)

    def test_older_archive_does_not_expand_request_window(self):
        now = NOW + dt.timedelta(days=26)
        docs = {PATH:encode(dict(sport='badminton', date=DAY, matches=[self.row])),
                R['HISTORY']:encode(dict(matches=dict(badminton={})))}
        def read(path):
            if path not in docs:
                raise FileNotFoundError(path)
            return docs[path]
        def replay():
            return R['refresh'](read, now, dict(C, fetch=self.fail), clock=lambda:now)
        self.assertNotIn(PATH,replay())
        docs[R['HISTORY']] = encode(dict(matches=dict(badminton={self.row['id']:self.event})))
        self.assertIn(PATH,replay())

    def test_december_archive(self):
        # Later hourly checks can fill more rows. Every accepted final must
        # remain tied to its native match, observation time and complete games.
        stored = json.loads(gzip.decompress((ROOT.parent / PATH).read_bytes()))
        self.assertEqual(stored['date'], DAY)
        recovered = [row for row in stored['matches']
                     if (row.get('resultEvidence') or {}).get('basis') == 'native_match_and_complete_games']
        self.assertGreaterEqual(len(recovered), 42)
        for row in recovered:
            evidence = row['resultEvidence']
            self.assertTrue(R['VALID'](row))
            self.assertEqual(evidence['sourceMatchId'], row['id'])
            self.assertEqual(evidence['source'], row['source'])
            self.assertEqual(evidence['checkedAt'], row['checkedAt'])
            ids = [row['aId'], row['bId']]
            self.assertEqual(evidence['sourceTeamIds'], ids[::-1] if evidence['reversed'] else ids)
            self.assertLess(R['instant'](evidence['previousCheckedAt']), R['instant'](row['checkedAt']))
            self.assertLessEqual(abs(R['instant'](row['start']) - R['instant'](evidence['observedStart'])),
                                 R['MAX_SHIFT'])

    def test_retention_and_replay(self):
        fixture = dict(sport='badminton', date=DAY, matches=[self.row])
        saved = {PATH: encode(fixture), R['HISTORY']: encode(dict(matches=dict(badminton={})))}
        def read(path):
            if path not in saved:
                raise FileNotFoundError(path)
            return saved[path]
        def refresh(fetch):
            return R['refresh'](read, NOW, dict(C, fetch=fetch), clock=lambda: NOW)
        def failed(*args):
            raise TimeoutError()
        retained = refresh(failed)
        self.assertEqual(set(retained), {R['STATE']})
        self.assertEqual(json.loads(retained[R['STATE']])['counts']['failed'], 1)
        self.assertNotIn(PATH, refresh(lambda *args: (page(), AT)))
        self.assertNotIn(PATH, refresh(lambda *args: (page(self.raw, self.raw), AT)))
        results = refresh(lambda *args: (page(self.raw), AT))
        self.assertEqual(json.loads(gzip.decompress(results[PATH]))['matches'][0]['winner'], 1)
        saved[R['HISTORY']] = encode(dict(matches=dict(badminton={self.row['id']:self.event})))
        from_history = refresh(self.fail)
        self.assertEqual(from_history[PATH], results[PATH])
        saved[PATH] = results[PATH]
        self.assertEqual(refresh(self.fail), {})
        saved[PATH] = encode(dict(fixture, matches=[self.row]*2))
        self.assertEqual(refresh(self.fail), {})
        saved[PATH] = encode(fixture)
        saved[R['STATE']] = retained[R['STATE']]
        self.assertEqual(refresh(self.fail), {})


if __name__ == '__main__':
    unittest.main()
