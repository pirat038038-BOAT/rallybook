"""Offline checks of observed NCAA form and the monthly scoreboard fallback."""
from copy import deepcopy
import datetime as dt
from pathlib import Path
import runpy
import unittest
from unittest.mock import patch

P = runpy.run_path(str(Path(__file__).with_name('basketball-espn-form.py')))
NOW = dt.datetime.fromisoformat('2025-12-26T10:00:00+07:00')
SLUG = 'womens-college-basketball'
FEED = 'basketball/' + SLUG
KEY = 'ESPN|' + FEED + '|2026'
LEAGUE = "NCAA Women's Basketball"
UID = 's:40~l:54'


def fixture(num, start, *, final=False):
    mid = 'espn-basketball-' + num
    at = dt.datetime.fromisoformat(start)
    ids, names = (['2', '3'], ['Beta', 'Gamma']) if final else (['1', '2'], ['Alpha', 'Beta'])
    source = f'https://www.espn.com/{SLUG}/game/_/gameId/{num}/game'
    ctx = dict(provider='ESPN', feed=FEED, leagueSlug=SLUG, leagueName=LEAGUE, seasonYear=2026,
               source=source, teamIds=ids, tableKey=KEY)
    row = dict(provider='ESPN', id=mid, sourceContexts=[ctx], source=source, aliasIds=[mid],
               date=str(at.astimezone(P['TZ']).date()), start=start, gender='women', competition=LEAGUE,
               checkedAt=(at + dt.timedelta(hours=2) if final else NOW).isoformat(),
               a=names[0], b=names[1], aId=ids[0], bId=ids[1], status='scheduled',
               standings=[dict(wins=3, losses=1), None], score=[None, None], winner=None)
    row['aKey'], row['bKey'] = ['ESPN|basketball|women||'+team for team in ids]
    if final:
        row.update(status='completed', statusDetail='Final', score=['80', '82'], winner=2)
    return row


def board():
    game = fixture('3', '2025-12-15T20:00Z', final=True)
    status = dict(type=dict(name='STATUS_FINAL', completed=True, state='post'))
    people = []
    for i, k in enumerate('ab'):
        team = dict(id=game[k+'Id'], uid=UID+'~t:'+game[k+'Id'], displayName=game[k])
        people.append(dict(team=team, id=team['id'], uid=team['uid'], homeAway=['home','away'][i],
                           score=['74','61'][i], winner=i == 0))
    comp = dict(id='3', uid=UID+'~e:3~c:3', date=game['start'], competitors=people[::-1],
                timeValid=True, status=status)
    event = dict(id='3', uid=UID+'~e:3', date=game['start'], links=[dict(href=game['source'])],
                 season=dict(year=2026, type=2, slug='regular-season'), competitions=[comp], status=status)
    return dict(leagues=[dict(id='54', uid=UID, slug=SLUG, name=LEAGUE)], groups=['51'], events=[event])


class Form(unittest.TestCase):
    def setUp(self):
        self.game = fixture('1', '2026-01-01T21:00Z')
        self.past = fixture('2', '2025-11-30T21:00Z', final=True)
        self.doc = dict(sport='basketball', date=self.game['date'], matches=[self.game])
        self.history = dict(sport='basketball', lookup={}, matches=[])
        self.add(deepcopy(self.game))
        self.add(self.past)
        self.form = dict(matches={})

    def add(self, row):
        self.history['matches'].append(row)
        self.history['lookup'][row['id']] = row['id']

    def extend(self, extra=None):
        return P['extend'](self.doc, self.history, self.form, NOW, extra)

    def collect(self):
        calls = []

        def fetch(url):
            calls.append(url)
            if 'dates=202511' in url:
                raise TimeoutError
            self.assertIn('dates=202512&limit=1000&groups=51', url)
            return board()

        result = P['refresh']([self.game, self.game], NOW, fetch)
        self.assertEqual(len(calls), 2)
        self.assertEqual(len(result), 1)
        return result

    def test_mixed_sources_unique_ids_and_retention(self):
        self.past['aKey'] = 'external-graph-node'
        before = deepcopy((self.doc, self.history))
        extra = self.collect()
        self.assertEqual(self.extend(extra), 1)
        entry = self.form['matches'][self.game['id']]
        self.assertEqual(entry['records'], [None, [1, 0, 1]])
        proof = entry['hourlyFormEvidence']['b']
        self.assertEqual([m['winner'] for m in proof['finals']], [2, 1])
        self.assertEqual(proof['finals'][-1]['teamIds'], ['2', '3'])
        self.assertEqual(proof['finals'][-1]['score'], [74, 61])
        self.assertIn('groups=51', proof['finals'][-1]['boardSource'])
        saved = deepcopy(self.form)
        self.assertEqual(self.extend(extra), 0)
        self.assertEqual(self.extend(), 0)
        self.assertEqual(self.form, saved)
        self.assertEqual((self.doc, self.history), before)

    def test_rejects_wrong_scope_invalid_time_and_wrong_scores(self):
        def reject(document):
            self.assertEqual(P['refresh']([self.game], NOW, lambda _: document), [])
        reject(dict(board(), groups=['50']))
        reject(dict(board(), events=board()['events']*2))
        for edit in (dict(uid='s:40~l:41~e:3'), dict(status={'type': {'name': 'STATUS_CANCELED'}}),
                     dict(date='2026-01-02T00:00Z'), dict(links=[])):
            doc = board()
            doc['events'][0].update(edit)
            reject(doc)
        for edit in (dict(score='74'), dict(score='0'), dict(winner=True), dict(id='8'), dict(homeAway='home')):
            doc = board()
            doc['events'][0]['competitions'][0]['competitors'][0].update(edit)
            reject(doc)
        doc = board()
        doc['events'][0]['season']['year'] = 2025
        reject(doc)
        doc = board()
        doc['events'][0]['competitions'][0]['timeValid'] = False
        reject(doc)

    def test_skip_available_statistics_or_wrong_binding(self):
        mid = self.game['id']
        entry = dict(start=self.game['start'], ids=['1','2'], keys=[self.game['aKey'], self.game['bKey']],
                     previous=[{'rank':4}, None], records=[[4,0,2], None])
        for edit in (dict(ids=['2','1']), dict(start='other'), dict(records=[None, [1,0,2]]),
                     dict(cutoffDate='2025-11-01'), dict(keys=['other','wrong'])):
            self.form['matches'][mid] = dict(entry, **edit)
            self.assertEqual(self.extend(), 0)
        self.form['matches'][mid] = entry
        self.game['standings'][1] = dict(wins=5, losses=2)
        self.assertEqual(P['refresh']([self.game], NOW, self.fail), [])
        self.assertEqual(self.extend(), 0)
        self.game['standings'][1] = None
        self.assertEqual(self.extend(), 1)
        saved = self.form['matches'][mid]
        self.assertEqual(saved['previous'], entry['previous'])
        self.assertEqual(saved['records'], [[4,0,2], [0,0,1]])

    def test_bad_archive_and_same_day_excluded(self):
        for change in (dict(sourceConflicts=True), dict(a='Different'), dict(winner=1), dict(aId='99'),
                       dict(periodScoreConflict=True), dict(aliasIds=['another']), dict(checkedAt=self.past['start']),
                       dict(gender='men'), dict(supplemental=True), dict(kickoffConfirmed=False),
                       dict(checkedAt='2026-01-02T00:00Z'), dict(alsoReportedBy=[{'mappingConflict': True}])):
            self.history['matches'][1] = dict(self.past, **change)
            self.assertEqual(self.extend(), 0)
        self.history['matches'][1] = self.past
        self.add(fixture('4', '2025-11-30T22:00Z', final=True))
        self.assertEqual(self.extend(), 0)
        self.history['matches'][2] = self.past
        self.assertEqual(self.extend(), 0)

    def test_extra_cannot_replace_conflicting_history(self):
        extra = self.collect()
        old = fixture('3', '2025-12-15T20:00Z', final=True)
        self.add(old)
        self.assertEqual(self.extend(extra), 1)
        self.assertEqual(self.form['matches'][self.game['id']]['records'][1], [0,0,1])
        self.form = dict(matches={})
        old.update(status='scheduled', winner=None, score=[None,None])
        self.assertEqual(self.extend(extra), 1)
        self.assertEqual(self.form['matches'][self.game['id']]['records'][1], [1,0,1])

    def test_no_future_leak_and_request_budget(self):
        self.game.update(start='2025-12-26T00:00Z', date='2025-12-26')
        self.doc['date'] = self.game['date']
        self.history['matches'][0] = deepcopy(self.game)
        self.past['checkedAt'] = self.game['start']
        self.assertEqual(self.extend(self.collect()), 0)
        with patch.dict(P['refresh'].__globals__, MAX_SECONDS=0):
            self.assertEqual(P['refresh']([self.game], NOW, self.fail), [])
        outside = fixture('7', '2026-01-02T21:00Z')
        self.assertEqual(P['refresh']([outside], NOW, self.fail), [])


if __name__ == '__main__':
    unittest.main()
