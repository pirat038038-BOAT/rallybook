import unittest
from datetime import datetime, timezone
from volleyball_quality import diagnostics

NOW = datetime(2026, 12, 1, 12, tzinfo=timezone.utc)

def fixture(i, **kw):
    return dict(dict(id=i, source='x', home_id='A', away_id='B', status='scheduled',
                     start_at='2026-12-01T18:00:00Z', league_id='L'), **kw)

def quote(i, **kw):
    return dict(dict(match_id=i, market='match_winner', phase='prematch',
                     observed_at='2026-12-01T11:30:00Z'), **kw)

class QualityTests(unittest.TestCase):
    def test_reasons(self):
        fs = [fixture('missing'), fixture('phase', status='live'), fixture('stale'), fixture('partial')]
        qs = [quote('phase'), quote('stale', observed_at='2026-12-01T10:00:00Z'), quote('partial')]
        r = diagnostics(fs, qs, [], NOW)
        self.assertEqual({i['match_id']:i['reason'] for i in r['issues']},
                         {'missing':'no_quotes','phase':'wrong_phase','stale':'stale_quotes','partial':'no_complete_pair'})
    def test_coverage_threshold(self):
        fs = [fixture(str(i)) for i in range(5)]
        r = diagnostics(fs, [], [{'match_id':str(i)} for i in range(4)], NOW)
        self.assertEqual(r['breakdown'][0]['coverage_pct'], 80)
        self.assertTrue(r['breakdown'][0]['target_met'])
        self.assertEqual(len(r['issues']), 1)
    def test_scope_and_duplicates(self):
        fs = [fixture('a'), fixture('a'), fixture('b', source='y'), fixture('c', status='finished')]
        r = diagnostics(fs, [], [], NOW)
        self.assertEqual(len(r['breakdown']), 2)
        self.assertEqual(sum(b['eligible'] for b in r['breakdown']), 2)
        self.assertTrue(all(b['date']=='2026-12-02' for b in r['breakdown']))
    def test_no_eligible(self):
        self.assertEqual(diagnostics([fixture('a',status='finished')], [], [], NOW),
                         {'breakdown': [], 'issues': []})
