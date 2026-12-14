"""Integration checks with in-memory SQLite only."""
import sqlite3
import unittest
from volleyball_system_v6 import initialize,verify
from volleyball_web_center_v3 import render

class SystemTest(unittest.TestCase):
    def setUp(self):
        self.c=sqlite3.connect(":memory:")
        self.addCleanup(self.c.close)

    def test_initialize_and_repeat(self):
        self.assertFalse(verify(self.c)["ready"])
        first=initialize(self.c,indexes=True)
        self.assertTrue(first["ready"])
        self.c.execute("INSERT INTO vb2_competitions VALUES(1,'Test League','Italy','W','indoor','1')")
        self.c.commit()
        second=initialize(self.c,indexes=True)
        self.assertEqual(first,second)
        self.assertEqual(self.c.execute("SELECT name FROM vb2_competitions WHERE id=1").fetchone()[0],"Test League")
        self.c.execute("PRAGMA query_only=ON")
        self.assertTrue(verify(self.c)["ready"])

    def test_empty_routes(self):
        initialize(self.c)
        self.c.execute("PRAGMA query_only=ON")
        for route,params,title in [
            ("/",{},"Rallybook"),
            ("/daily",{},"Daily Matches"),
            ("/daily",{"upcoming":"1"},"Upcoming Matches"),
            ("/leagues",{},"Priority A"),
            ("/season-center",{},"Season Center"),
            ("/h2h",{},"H2H Center"),
            ("/coverage",{},"Priority A Coverage"),
            ("/browse",{"entity":"teams"},"Rallybook"),
            ("/browse",{"entity":"people"},"Rallybook"),
            ("/browse",{"entity":"ranking-center"},"Ranking"),
        ]:
            with self.subTest(route=route,params=params):
                self.assertIn(title,render(self.c,route,params))
        self.assertIsNone(render(self.c,"/missing",{}))

if __name__=="__main__":unittest.main()
