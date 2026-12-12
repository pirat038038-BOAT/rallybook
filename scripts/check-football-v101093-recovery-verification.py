"""Tests for common-cohort, recovery and freshness counters."""
from copy import deepcopy
import datetime as dt
from pathlib import Path
import runpy
import unittest

ROOT = Path(__file__).resolve().parents[1]
M = runpy.run_path(str(ROOT / 'scripts/football-v101093-recovery-verification.py'))
F = runpy.run_path(str(ROOT / 'scripts/check-football-v101091-auto-recovery.py'))
NOW, row, board = (F[k] for k in ('NOW', 'row', 'board'))


class VerificationTests(unittest.TestCase):
    def test_stored_gains_and_losses_are_not_attributed_to_recovery(self):
        report = M['verified_cells'](board(row(score=[1, 0])), board(row(winner=1)), NOW)
        self.assertEqual(report['counts']['comparedFixtures'], 1)
        self.assertEqual(report['verifiedRecoveredCells'], 0)
        self.assertEqual(report['lostByColumn'], {'score': 1})
        self.assertEqual(report['newlyAvailableByColumn'], {'winner': 1})

    def test_independent_readback_requires_the_exact_applied_value_and_proof(self):
        before = board(row(score=[1, 0], winner=1))
        empty = board(row())
        plan, _ = M['R']['recover'](before, empty, NOW)
        self.assertEqual(M['verified_cells'](before, empty, NOW, plan)['verifiedRecoveredCells'], 0)
        applied = plan['espn-football-1'][1]
        self.assertEqual(M['verified_cells'](before, board(applied), NOW, plan)['verifiedRecoveredCells'], 2)
        changed = deepcopy(applied)
        changed['score'] = [2, 0]
        report = M['verified_cells'](before, board(changed), NOW, plan)
        self.assertEqual(report['verifiedRecoveredCells'], 0)
        self.assertEqual(report['structuralIssues']['recovered_value_mismatch'], 1)

    def test_duplicate_changed_team_and_impossible_statistics(self):
        base = row()
        dup = M['verified_cells'](board(base, base), board(base), NOW)
        self.assertEqual(dup['counts']['duplicateMatchIds'], 1)
        self.assertIsNone(dup['storedCoveragePct']['after'])
        wrong = M['verified_cells'](board(base), board(row(bId='11')), NOW)
        self.assertEqual(wrong['structuralIssues']['orderedTeamsChanged'], 1)
        bad = F['table'](played=15)
        wrong_stats = M['verified_cells'](board(base), board(row(standings=[bad, None])), NOW)
        self.assertEqual(wrong_stats['structuralIssues']['standing_arithmetic_or_value_overallA'], 1)
        self.assertEqual(wrong_stats['verifiedRecoveredCells'], 0)

    def test_retained_price_still_counts_as_stored_but_never_as_fresh(self):
        at = (NOW-dt.timedelta(minutes=20)).isoformat()
        prices = [1.9, 2.8]
        info = dict(draw=3.1, stage='prematch', period='match', checkedAt=at)
        old = row(status='scheduled')
        new = row(status='scheduled', prices=prices, priceInfo=info)
        fresh = M['verified_cells'](board(old), board(new), NOW)
        self.assertEqual(fresh['oddsFreshness']['priceA']['fresh'], 1)
        new['priceInfo']['retainedPrematch'] = True
        saved = M['verified_cells'](board(old), board(new), NOW)
        self.assertEqual(saved['oddsFreshness']['priceA']['fresh'], 0)
        self.assertEqual(saved['newlyAvailableCells'], 3)


if __name__ == '__main__':
    unittest.main()
