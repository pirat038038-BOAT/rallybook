import copy
import pathlib
import runpy
import unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
G=runpy.run_path(str(ROOT/'scripts/check-football-v101071-api-quota-gate.py'))
A=runpy.run_path(str(ROOT/'scripts/football-v101072-archive-first-gate.py'))
class ArchiveFirst(G['Gate']):
    def archive(self):
        g=G['G']['Goals']();g.setUp()
        return dict(sport='football',date=self.day,records=g.pair())
    def test_archive_can_fill_last_gap(self):
        archive=self.archive()
        self.row.pop('goalsTotalQuote')
        old=copy.deepcopy((self.board,archive))
        result=A['decide'](self.board,archive,self.day,self.now)
        self.assertTrue(result['skip'],result)
        self.assertEqual(result['reason'],'all_daily_markets_recoverable_from_retained_archive')
        self.assertEqual(result['beforeMissing']['totals'],1)
        self.assertEqual(result['afterMissing']['totals'],0)
        self.assertEqual((self.board,archive),old)
    def test_no_skip_on_incomplete_pair_or_board(self):
        archive=self.archive()
        self.row.pop('goalsTotalQuote')
        partial={**archive,'records':archive['records'][:1]}
        self.assertFalse(A['decide'](self.board,partial,self.day,self.now)['skip'])
        self.assertFalse(A['decide'](self.board,None,self.day,self.now)['skip'])
        self.assertFalse(A['decide'](self.board,{**archive,'date':'2026-12-09'},self.day,self.now)['skip'])
        self.board['connectionStatus']='partial'
        result=A['decide'](self.board,archive,self.day,self.now)
        self.assertFalse(result['skip'])
        self.assertEqual(result['archivePreview'],'blocked_by_board_quality')
    def test_skip_only_when_all_gaps_resolved(self):
        self.row.pop('goalsTotalQuote')
        self.row.pop('priceInfo')
        result=A['decide'](self.board,self.archive(),self.day,self.now)
        self.assertFalse(result['skip'])
        self.assertEqual(result['afterMissing']['1x2'],1)
        self.assertEqual(result['potentialRecoveredCells']['totals'],1)
if __name__=='__main__':unittest.main()
