"""Offline regression checks for native basketball team history."""
from copy import deepcopy
import datetime as dt
from pathlib import Path
import runpy
import unittest

MODULE = runpy.run_path(str(Path(__file__).with_name('basketball-archive-form.py')))
NOW = dt.datetime.fromisoformat('2026-12-26T13:00:00+07:00')


def fixture(num, day, a, b, *, score=None, country='Japan', competition='Japan. B League One'):
    sid = f'{num:024x}'
    mid = MODULE['PREFIX'] + sid
    row = dict(id=mid, date=day, start=day + 'T14:00:00+07:00', provider='Betapilive',
               checkedAt=day + 'T16:00:00+07:00' if score else NOW.isoformat(),
               a=a, b=b, aId=a[0].lower()*24, bId=b[0].lower()*24,
               country=country, competition=competition, gender='', discipline='teams',
               source=MODULE['SOURCE']+'local-club-'+sid, aliasIds=[mid])
    row['aKey'], row['bKey'] = MODULE['native_keys'](row)
    if score:
        row.update(status='completed', statusDetail='finished', score=score, winner=1 if score[0]>score[1] else 2)
    else:
        row.update(status='scheduled', winner=None, score=[None, None])
    return row


class ArchiveForm(unittest.TestCase):
    def setUp(self):
        self.row = fixture(1, '2026-12-26', 'Alpha', 'Bravo')
        self.past = fixture(2, '2026-12-25', 'Charlie', 'Alpha', score=[70, 80])
        self.doc = dict(sport='basketball', date=self.row['date'], matches=[self.row])
        self.history = dict(sport='basketball', matches=[deepcopy(self.row), self.past],
                            lookup={m['id']:m['id'] for m in (self.row, self.past)})
        self.form = dict(matches={})

    def extend(self):
        return MODULE['extend'](self.doc, self.history, self.form, NOW)

    def rejected(self):
        before = deepcopy(self.form)
        self.assertEqual(self.extend(), 0)
        self.assertEqual(self.form, before)

    def add(self, row):
        self.history['matches'].append(row)
        self.history['lookup'][row['id']] = row['id']

    def test_native_team_order_and_evidence(self):
        self.past['bKey'] = 'AiScore|basketball|||1234'
        self.add(fixture(3, '2026-12-24', 'Alpha', 'Delta', score=[84, 90]))
        self.add(fixture(4, '2026-12-24', 'Charlie', 'Bravo', score=[100, 81]))
        before = deepcopy((self.doc, self.history))
        self.assertEqual(self.extend(), 2)
        entry = self.form['matches'][self.row['id']]
        self.assertEqual(entry['records'], [[1, 0, 1], [0, 0, 1]])
        self.assertEqual(entry['keys'], MODULE['native_keys'](self.row))
        self.assertEqual(entry['hourlyFormEvidence']['a']['observations'][-1],
                         [self.past['id'], self.past['checkedAt']])
        self.assertEqual((self.doc, self.history), before)
        self.rejected()

    def test_protects_existing_rank_and_other_side(self):
        base = dict(ids=[self.row['aId'], self.row['bId']], start=self.row['start'],
                    keys=MODULE['native_keys'](self.row), previous=[{'rank': 3}, None],
                    records=[[0, 0, 0], [7, 0, 4]], hourlyFormEvidence={'b': {'basis': 'old'}})
        self.form['matches'][self.row['id']] = base
        for patch in [dict(start='other'), dict(ids=base['ids'][::-1]), dict(keys=base['keys'][::-1]),
                      dict(records=[[2, 0, 0], None]), dict(cutoffDate='2026-12-22')]:
            self.form['matches'][self.row['id']] = dict(base, **patch)
            self.rejected()
        self.form['matches'][self.row['id']] = base
        before = deepcopy(base)
        self.assertEqual(self.extend(), 1)
        result = self.form['matches'][self.row['id']]
        self.assertEqual(base, before)
        self.assertEqual(result['records'], [[1, 0, 0], [7, 0, 4]])
        self.assertEqual(result['previous'], before['previous'])
        self.assertEqual(result['hourlyFormEvidence']['b'], before['hourlyFormEvidence']['b'])

    def test_invalid_or_ambiguous_finishes(self):
        for patch in [dict(winner=True), dict(winner=1), dict(status='live'), dict(statusDetail='walkover'),
                      dict(score=['0', '74']), dict(score=[80, 80]), dict(score=[False, 9]),
                      dict(score=['?', '1']), dict(sourceFinalScoreMissing=True), dict(periodScoreConflict=True),
                      dict(checkedAt=self.past['start']), dict(checkedAt='2026-12-26T14:00:01+07:00'),
                      dict(checkedAt='2026-12-26T08:00:00'), dict(date='2026-12-21'),
                      dict(start='2026-12-25T17:01:00Z', date='2026-12-26', checkedAt=NOW.isoformat()),
                      dict(aliasIds=[self.row['id']]), dict(sourceConflicts=True),
                      dict(alsoReportedBy=[dict(mappingConflict=True)])]:
            with self.subTest(patch=patch):
                self.history['matches'][1] = dict(self.past, **patch)
                self.rejected()
        self.history['matches'][1] = self.past
        self.add(deepcopy(self.past))
        self.rejected()
        self.history['matches'].pop()
        self.add(fixture(3, '2026-12-25', 'Alpha', 'Charlie', score=[80, 70]))
        self.rejected()

    def test_no_sport_or_level_leakage(self):
        for patch in [dict(provider='Scores24'), dict(sport='football'), dict(source='https://example.com'),
                      dict(gender='women'), dict(genderConflict=True), dict(ageGroup='U21'),
                      dict(competition='Japan. B League Premier'), dict(discipline='3x3'),
                      dict(b='Alpha II'), dict(a='Charlie U23'), dict(bId='d'*24),
                      dict(bKey='AiScore|football|||abcd'), dict(country='Germany')]:
            with self.subTest(patch=patch):
                self.history['matches'][1] = dict(self.past, **patch)
                self.rejected()
        self.history['matches'][1] = self.past
        for patch in [dict(sport='football'), dict(date='2026-12-25'), dict(matches=[self.row, self.row])]:
            original = self.doc
            self.doc = dict(original, **patch)
            self.rejected()
            self.doc = original
        self.history['matches'][0]['a'] = 'Different'
        self.rejected()

    def test_competition_and_sex_evidence(self):
        for r in (self.row, self.history['matches'][0]):
            r.update(competition='Japan. Premier Division. Women', gender='women',
                     a='Alpha (Women)', b='Bravo (Women)')
            r['aKey'], r['bKey'] = MODULE['native_keys'](r)
        self.past.update(competition='Japan. WJBL', b='Alpha (Women)')
        self.rejected()  # Both names must be explicitly tagged on the old WJBL row.
        self.past['a'] = 'Charlie (Women)'
        self.assertEqual(self.extend(), 1)

    def test_closed_cutoff_and_reviewed_club_pair(self):
        for r in (self.row, self.history['matches'][0]):
            r.update(country='Germany', competition='Germany. BBL', start='2026-12-26T11:00:00+07:00')
        self.past.update(country='Europe', competition='EuroCup', checkedAt=self.row['start'])
        self.rejected()
        self.past.update(checkedAt='2026-12-26T10:59:59+07:00')
        self.assertEqual(self.extend(), 1)


if __name__ == '__main__':
    unittest.main()
