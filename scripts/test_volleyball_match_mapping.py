import unittest
from volleyball_match_mapping import map_prices

class MappingTests(unittest.TestCase):
    fixtures=[{"id":"a:1"},{"id":"a:2"}]
    def test_direct_and_unknown(self):
        rows,counts=map_prices([{"match_id":"a:1"},{"match_id":"b:3"}],self.fixtures)
        self.assertEqual(rows,[{"match_id":"a:1"}])
        self.assertEqual(counts["unmapped"],1)
    def test_reverse_match(self):
        rows,counts=map_prices([dict(match_id="b:1",side="A",market="match_winner",decimal=1.9)],self.fixtures,[dict(external_match_id="b:1",match_id="a:1",reverse_sides=True)])
        self.assertEqual((rows[0]["match_id"],rows[0]["side"],counts["mapped"]),("a:1","B",1))
    def test_reverse_handicap(self):
        rows,_=map_prices([dict(match_id="b:1",side="B",market="set_handicap",line="-1.5")],self.fixtures,[dict(external_match_id="b:1",match_id="a:1",reverse_sides=True)])
        self.assertEqual((rows[0]["side"],rows[0]["line"]),("A","1.5"))
    def test_reverse_total(self):
        rows,_=map_prices([dict(match_id="b:1",side="over",market="total_points",line="180.5")],self.fixtures,[dict(external_match_id="b:1",match_id="a:1",reverse_sides=True)])
        self.assertEqual((rows[0]["side"],rows[0]["line"]),("over","180.5"))
    def test_conflict(self):
        with self.assertRaises(ValueError):
            map_prices([],self.fixtures,[dict(external_match_id="b:1",match_id=t) for t in ("a:1","a:2")])
    def test_canonical_shadow(self):
        with self.assertRaises(ValueError):
            map_prices([],self.fixtures,[dict(external_match_id="a:1",match_id="a:2")])
    def test_unknown_target(self):
        with self.assertRaises(ValueError):
            map_prices([],self.fixtures,[dict(external_match_id="b:1",match_id="missing")])
