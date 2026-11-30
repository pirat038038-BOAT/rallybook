import unittest
from datetime import datetime,timezone
from volleyball_odds import merge_quotes,latest_pairs

NOW=datetime(2026,12,1,12,tzinfo=timezone.utc)
FIX=[{"id":"m"}]
def q(side="A",**kw):
    return dict(dict(match_id="m",market="match_winner",side=side,bookmaker="Book",observed_at="2026-12-01T11:30:00Z",decimal=1.9,phase="prematch"),**kw)

class OddsHistoryTests(unittest.TestCase):
    def test_pairs(self):
        rows=merge_quotes([], [q(),q("B")],FIX,NOW)
        self.assertEqual(latest_pairs(rows,NOW)[0]["prices"],{"A":1.9,"B":1.9})
    def test_phase_isolation(self):
        rows=merge_quotes([], [q(),q("B",phase="live")],FIX,NOW)
        self.assertEqual(latest_pairs(rows,NOW),[])
    def test_line_isolation(self):
        rows=merge_quotes([], [q(market="set_handicap",line=-1.5),q("B",market="set_handicap",line=-2.5)],FIX,NOW)
        self.assertEqual(latest_pairs(rows,NOW),[])
    def test_period_isolation(self):
        rows=merge_quotes([], [q(market="set_winner",period="set1"),q("B",market="set_winner",period="set2")],FIX,NOW)
        self.assertEqual(latest_pairs(rows,NOW),[])
    def test_retention(self):
        rows=merge_quotes([q(observed_at="2026-10-01T00:00:00Z"),q(observed_at="2026-11-30T00:00:00Z")],[q(),q(decimal=2.0)],FIX,NOW)
        self.assertEqual(len(rows),2)
        self.assertEqual(rows[-1]["decimal"],2.0)
        self.assertEqual(latest_pairs(rows,NOW),[])
    def test_invalid(self):
        self.assertEqual(merge_quotes([], [q(decimal=float("inf")),q(observed_at="bad"),q(observed_at="2026-12-02T00:00:00Z"),q(match_id="other")],FIX,NOW),[])
    def test_total_line_normalization(self):
        rows=merge_quotes([], [q("over",market="total_points",line="180.50"),q("under",market="total_points",line=180.5)],FIX,NOW)
        self.assertEqual(latest_pairs(rows,NOW)[0]["line"],"180.5")
