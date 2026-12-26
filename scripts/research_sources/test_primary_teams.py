"""Offline fixtures for the module 01 public results reader."""
import gzip
import json
import tempfile
import unittest
from pathlib import Path

if __package__:
    from .primary_teams import collect, _detail
else:
    from primary_teams import collect, _detail

DAY = '2024-01-02'
MATCH = dict(id='x', aId='a1', bId='b1', a='Alpha', b='Beta', aKey='alpha', bKey='beta',
             date=DAY, start='2024-01-01T18:30:00Z', checkedAt='2024-01-01T21:00:00Z',
             provider='feed', competition='Cup', score=['2', '1'], winner=1,
             periodScores=[[1,1],[0,1]], status='completed', gender='women')
PENDING = dict(MATCH, status='live', checkedAt='2024-01-01T19:00:00Z', score=['1','0'])
DAILY = {k:v for k,v in MATCH.items() if k not in ('aKey','bKey')}


class PrimaryTeams(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dist = Path(folder.name)
        self.archive = self.dist/'sports-detail/football/history.json.gz'
        self.archive.parent.mkdir(parents=True)

    def history(self, *rows, sport='football', reversed_ids=()):
        doc = dict(sport=sport, matches=rows, generatedAt='2024-01-01T19:30:00Z',
                   reversedAliases=reversed_ids)
        self.archive.write_bytes(gzip.compress(json.dumps(doc).encode()))

    def daily(self, *rows, count=None, checked='2024-01-01T21:00:00Z'):
        base = self.dist/'sports-daily'
        (base/'football').mkdir(parents=True, exist_ok=True)
        entry = dict(matches=len(rows) if count is None else count, checkedAt=checked)
        (base/'index.json').write_text(json.dumps({'sports': {'football': {'dates': {DAY:entry}}}}))
        doc = dict(date=DAY, sport='football', matches=rows)
        (base/'football'/f'{DAY}.json.gz').write_bytes(gzip.compress(json.dumps(doc).encode()))

    def read(self):
        return collect(self.dist, 'football', DAY, DAY)

    def test_closed_bangkok_day_and_schema(self):
        self.history(MATCH,dict(MATCH, date='2024-01-01'))
        rows, audit = self.read()
        self.assertEqual(rows, [[DAY,'01:30','Alpha','Beta',2,1,'Cup','feed','x','women','teams','1-0 1-1','alpha','beta']])
        self.assertEqual(audit,dict(read=1,missing=[],invalid=[],checkedAt=MATCH['checkedAt']))
        self.history(dict(MATCH, score=[0,0],winner='draw'))
        self.assertEqual(self.read()[0][0][11], '')

    def test_rejected_rows_remain_in_denominator(self):
        bad = [dict(statusDetail='awardED'),dict(statusDetail='penalties'),dict(statusDetail='forfeit'),
               dict(sourceConflicts=['score']), dict(periodScoreConflict=True),dict(provider=''),
               dict(aKey='beta'),dict(start='2024-01-01T18:30'),dict(start='2024-01-01T13:00:00Z'),
               dict(checkedAt='2024-01-01T17:00:00Z'),dict(checkedAt='2099-01-02T10:00:00Z'),
               dict(score=[-1,0]),dict(score=[True,0]),dict(winner=True),dict(winner=2)]
        self.history(*(dict(MATCH, **change) for change in bad))
        rows, audit = self.read()
        self.assertEqual(rows,[])
        self.assertEqual(audit['read'],len(bad))

    def test_ambiguous_pairs_and_duplicate_ids_are_rejected_as_a_group(self):
        self.history(MATCH, dict(MATCH, id='y', start='2024-01-02T01:30:00+07:00', aKey='beta', bKey='alpha'))
        self.assertEqual(self.read()[0],[])
        self.history(MATCH,dict(MATCH,aKey='c', bKey='d'))
        self.assertEqual(self.read()[0],[])

    def test_exact_daily_recovery_preserves_source_identity(self):
        self.history(PENDING)
        self.daily(DAILY,dict(DAILY,id='unbound'))
        rows, audit = self.read()
        self.assertEqual((len(rows), audit['read']), (1,1))
        self.assertEqual(rows[0][-2:], ['alpha','beta'])
        self.assertEqual(rows[0][4:6],[2,1])
        self.assertEqual(audit['checkedAt'],DAILY['checkedAt'])
        self.history(MATCH)
        self.daily(dict(DAILY,score=[4,0]))
        self.assertEqual(self.read()[0][0][4:6],[2,1])

    def test_daily_duplicate_or_changed_evidence(self):
        self.history(PENDING)
        self.daily(DAILY,DAILY)
        self.assertEqual(self.read()[0],[])
        for change in [dict(aId='b1',bId='a1'),dict(id='other'),dict(b='Other'),dict(provider='different'),
                       dict(kickoffConfirmed=False),dict(halfScoreConflict=True),dict(supplemental=True),
                       dict(start='2024-01-01T18:31:00Z'),dict(checkedAt=PENDING['checkedAt'])]:
            self.daily(dict(DAILY, **change))
            self.assertEqual(self.read()[0],[],change)
        self.daily(DAILY,checked='2024-01-01T18:00:00Z')
        self.assertEqual(self.read()[0],[])

    def test_alias_score_direction_and_late_cancellation(self):
        self.history(dict(PENDING,aliasIds=['x','alt']),reversed_ids=['alt'])
        self.daily(DAILY,dict(DAILY,id='alt',score=[1,2]))
        self.assertEqual(len(self.read()[0]),1)
        for alias in [dict(DAILY,id='alt'),dict(DAILY,id='alt',status='cancelled')]:
            self.daily(DAILY,alias)
            self.assertEqual(self.read()[0],[])

    def test_invalid_files_do_not_erase_good_history(self):
        self.assertEqual(self.read()[1]['missing'],[DAY])
        self.archive.write_bytes(b'bad')
        self.assertEqual(self.read()[1]['invalid'],[DAY])
        self.history(MATCH,sport='basketball')
        self.assertEqual(self.read()[1]['invalid'],[DAY])
        self.history(MATCH,dict(PENDING,id='other'))
        self.daily(DAILY,count=4)
        rows, audit = self.read()
        self.assertEqual(len(rows),1)
        self.assertEqual(audit['invalid'],[DAY])
        with self.assertRaises(ValueError):
            collect(self.dist, '../football', DAY, DAY)

    def test_period_consistency(self):
        self.assertEqual(_detail('basketball',[[20,20,20,20,8],[19,22,20,19,7]],[88,87],'teams'),
                         '20-19 20-22 20-20 20-19 8-7')
        self.assertEqual(_detail('basketball',[[20,21,20,20,7],[19,22,20,19,7]],[88,87],'teams'),'')
        self.assertEqual(_detail('volleyball',[[25,23,25,21,15],[23,25,13,25,9]],[3,2],'teams'),
                         '25-23 23-25 25-13 21-25 15-9')
        self.assertEqual(_detail('volleyball',[[25,25,25],[23,24,23]],[3,0],'teams'),'')
        self.assertEqual(_detail('badminton',[[21,30],[15,29]],[2,0],'singles'),'21-15 30-29')
        self.assertEqual(_detail('badminton',[[21,29],[15,28]],[2,0],'doubles'),'')
        self.assertEqual(_detail('badminton',[[21,21],[15,18]],[2,0],'teams'),'')


if __name__ == '__main__':
    unittest.main()
